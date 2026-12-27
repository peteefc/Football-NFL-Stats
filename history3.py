"""Freezes each day's best bets and treble, tracks the treble and settles it from results.
Football and NFL picks are made once per day and never change, except that an NFL player who is
ruled out before kick-off is swapped for the next best pick. Writes data/history.json."""
import io, json, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
LON, NY = ZoneInfo("Europe/London"), ZoneInfo("America/New_York")
NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date()
DIVS = {"E0": "Premier League", "E1": "Championship", "E2": "League One", "E3": "League Two"}
LEAGUE_DIV = {v: k for k, v in DIVS.items()}
COL = {"passing yards": "passing_yards", "rushing yards": "rushing_yards", "receiving yards": "receiving_yards"}
SEASON = TODAY.year if TODAY.month >= 6 else TODAY.year - 1
OUT = Path("data")


def get(url, enc="latin-1"):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    try:
        text = r.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = r.content.decode(enc)
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def build(singles, keyf):
    legs, used = [], set()
    for s in singles:
        k = keyf(s)
        if k in used:
            continue
        used.add(k)
        legs.append(s)
        if len(legs) == 3:
            break
    if len(legs) < 2:
        return None
    return {"legs": legs, "combined": combined(legs)}


def combined(legs):
    c = 1.0
    for s in legs:
        if s.get("outcome") != "void":
            c *= s["rate"]
    return round(c, 2)


def fb_kick(l):
    return dt.datetime.fromisoformat(f"{l['date']}T{l.get('time') or '15:00'}").replace(tzinfo=LON)


def nfl_games():
    g = get("https://github.com/nflverse/nfldata/raw/master/data/games.csv", "utf-8")
    g = g[(g.season == SEASON) & (g.game_type == "REG")]
    out = {}
    for _, r in g.iterrows():
        t = str(r.gametime) if pd.notna(r.gametime) else "13:00"
        out[(int(r.week), frozenset((r.away_team, r.home_team)))] = {
            "kick": dt.datetime.fromisoformat(f"{r.gameday}T{t}").replace(tzinfo=NY),
            "date": str(r.gameday), "done": bool(pd.notna(r.away_score))}
    return out


def ruled_out(week):
    """Players listed Out or Doubtful on this week's injury report."""
    try:
        df = get(f"https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_{SEASON}.csv", "utf-8")
        df = df[(df.week == week) & df.report_status.isin(["Out", "Doubtful"])]
        return set(zip(df.team, df.full_name))
    except Exception as e:
        print("injury report not loaded:", e)
        return set()


def status(e):
    o = [l.get("outcome") for l in e["legs"]]
    if "lost" in o:
        return "lost"
    if any(x is None for x in o):
        return "open"
    return "won" if "won" in o else "void"


def settle_football(entries):
    pend = [l for e in entries for l in e["legs"] if l.get("outcome") is None and fb_kick(l) < NOW - dt.timedelta(hours=2)]
    if not pend:
        return
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    R = {}
    for d in DIVS:
        try:
            df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv")
            df["D"] = pd.to_datetime(df.Date, dayfirst=True, errors="coerce").dt.date
            for c in ["HY", "AY", "HR", "AR"]:
                df[c] = df[c].fillna(0)
            R[d] = df
        except Exception as e:
            print("results failed for", DIVS[d], ":", e)
    for l in pend:
        df = R.get(LEAGUE_DIV.get(l["league"]))
        if df is None:
            continue
        home, away = l["match"].split(" v ", 1)
        d0 = dt.date.fromisoformat(l["date"])
        m = df[(df.HomeTeam == home) & (df.AwayTeam == away) & (df.D >= d0 - dt.timedelta(days=1)) & (df.D <= d0 + dt.timedelta(days=1))]
        m = m.dropna(subset=["HC", "AC"])
        if len(m):
            r = m.iloc[0]
            v = float(r.HC + r.AC) if l["market"] == "Total corners" else float(r.HY + r.AY + r.HR + r.AR)
            l["result"], l["outcome"] = v, ("won" if v > l["line"] else "lost")
        elif d0 < TODAY - dt.timedelta(days=10):
            l["outcome"] = "void"


def settle_nfl(entries, G):
    pend = [l for e in entries for l in e["legs"] if l.get("outcome") is None
            and G.get((l["week"], frozenset((l["team"], l["opp"]))), {}).get("done")]
    if not pend:
        return
    p = get(f"https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{SEASON}.csv", "utf-8")
    p = p[p.season_type == "REG"]
    for l in pend:
        wk = p[(p.week == l["week"]) & (p.team == l["team"])]
        row = wk[wk.player_display_name == l["name"]]
        if len(row):
            v = float(row.iloc[0][COL[l["market"]]] or 0)
            l["result"], l["outcome"] = v, ("won" if v > l["line"] else "lost")
        elif len(wk):
            l["outcome"] = "void"


def swap(items, pool, out, kick, distinct=None):
    """Replace players who are ruled out before kick-off with the next best pick. Returns True if anything changed."""
    changed = False
    for i, it in enumerate(items):
        if kick(it) <= NOW or (it["team"], it["name"]) not in out or it.get("outcome") == "void":
            continue
        used = {(x["name"], x["market"]) for x in items}
        others = {distinct(x) for j, x in enumerate(items) if j != i} if distinct else set()
        repl = next((c for c in pool if (c["name"], c["market"]) not in used and (not distinct or distinct(c) not in others)), None)
        changed = True
        if repl:
            items[i] = {**repl, "replaced": f"{it['name']} ruled out"}
        else:
            it["outcome"], it["ruled_out"] = "void", True
    return changed


def football_day(F, hist, soccer_games):
    today = NOW.astimezone(LON).date().isoformat()
    fz = hist["frozen"]["football"]
    if today not in fz:
        cands = [s for s in F["singles"] if s["date"] == today and fb_kick(s) > NOW]
        if cands:
            acca = build(cands, lambda s: s["match"])
            fz[today] = {"created": NOW.isoformat(timespec="minutes"), "singles": cands[:8]}
            if acca:
                hist["football"].append({"id": NOW.strftime("%Y%m%d%H%M"), "date": today, "created": NOW.isoformat(timespec="minutes"),
                                         "locked": True, "status": "open", "legs": acca["legs"], "combined": acca["combined"]})
    day = fz.get(today)
    entry = next((e for e in hist["football"] if e.get("date") == today), None)
    F["singles"] = day["singles"] if day else []
    F["acca"] = {"legs": entry["legs"], "combined": entry["combined"]} if entry else None
    F["pick_date"] = today
    later = sorted({g["date"] for g in soccer_games if g["date"] > today})
    F["next_date"] = later[0] if later else None
    print("football picks for", today, ":", len(F["singles"]), "singles | treble:", "yes" if entry else "no")


def nfl_day(N, hist, G):
    today = NOW.astimezone(NY).date().isoformat()
    far = {"kick": NOW + dt.timedelta(days=30), "date": None}
    info = lambda l: G.get((l["week"], frozenset((l["team"], l["opp"]))), far)
    kick = lambda l: info(l)["kick"]
    for s in N["singles"]:
        s["week"] = N["week"]
    out = ruled_out(N["week"])
    pool = [s for s in N["singles"] if info(s)["date"] == today and kick(s) > NOW and (s["team"], s["name"]) not in out]
    game = lambda s: frozenset((s["team"], s["opp"]))
    fz = hist["frozen"]["nfl"]
    if today not in fz and pool:
        acca = build(pool, game)
        fz[today] = {"created": NOW.isoformat(timespec="minutes"), "singles": pool[:8]}
        if acca:
            hist["nfl"].append({"id": NOW.strftime("%Y%m%d%H%M"), "date": today, "created": NOW.isoformat(timespec="minutes"), "locked": True,
                                "status": "open", "legs": acca["legs"], "combined": acca["combined"], "season": SEASON})
    day = fz.get(today)
    entry = next((e for e in hist["nfl"] if e.get("date") == today), None)
    if day:
        swap(day["singles"], pool, out, kick)
        day["singles"] = [s for s in day["singles"] if not s.get("ruled_out")]
    if entry and swap(entry["legs"], pool, out, kick, distinct=game):
        entry["combined"] = combined(entry["legs"])
        print("nfl treble changed because a player was ruled out")
    N["singles"] = day["singles"] if day else []
    N["acca"] = {"legs": entry["legs"], "combined": entry["combined"]} if entry else None
    N["pick_date"] = today
    later = sorted({v["date"] for v in G.values() if v["date"] > today and not v["done"]})
    N["next_date"] = later[0] if later else None
    print("nfl picks for", today, ":", len(N["singles"]), "singles | treble:", "yes" if entry else "no")


def main():
    print("history version 3")
    pf, hf = OUT / "picks.json", OUT / "history.json"
    if not pf.exists():
        print("no picks.json yet")
        return
    picks = json.loads(pf.read_text())
    hist = json.loads(hf.read_text()) if hf.exists() else {}
    for k in ("football", "nfl"):
        hist.setdefault(k, [])
    hist.setdefault("frozen", {}).setdefault("football", {})
    hist["frozen"].setdefault("nfl", {})

    if "football" in picks:
        sf = OUT / "soccer.json"
        games = json.loads(sf.read_text())["games"] if sf.exists() else []
        football_day(picks["football"], hist, games + picks["football"].get("extra_games", []))
        try:
            settle_football(hist["football"])
        except Exception as e:
            print("football settle failed:", e)

    if "nfl" in picks:
        try:
            G = nfl_games()
            nfl_day(picks["nfl"], hist, G)
            settle_nfl(hist["nfl"], G)
        except Exception as e:
            print("nfl history failed:", e)

    for k in ("football", "nfl"):
        for e in hist[k]:
            e["status"] = status(e)
        hist[k] = hist[k][-60:]
        hist["frozen"][k] = dict(sorted(hist["frozen"][k].items())[-14:])
        print(k, "trebles tracked:", len(hist[k]), "| won:", sum(e["status"] == "won" for e in hist[k]),
              "| lost:", sum(e["status"] == "lost" for e in hist[k]))
    hist["updated"] = NOW.strftime("%Y-%m-%d %H:%M UTC")
    hf.write_text(json.dumps(hist))
    pf.write_text(json.dumps(picks))


main()
