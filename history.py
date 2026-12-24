"""Tracks each treble shown on Best bets and settles it once results are in. Writes data/history.json."""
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


def build(singles, keyf, ok):
    legs, used = [], set()
    for s in singles:
        k = keyf(s)
        if k in used or not ok(s):
            continue
        used.add(k)
        legs.append(s)
        if len(legs) == 3:
            break
    if len(legs) < 2:
        return None
    c = 1.0
    for s in legs:
        c *= s["rate"]
    return {"legs": legs, "combined": round(c, 2)}


def fb_kick(l):
    return dt.datetime.fromisoformat(f"{l['date']}T{l.get('time') or '15:00'}").replace(tzinfo=LON)


def nfl_games():
    g = get("https://github.com/nflverse/nfldata/raw/master/data/games.csv", "utf-8")
    g = g[(g.season == SEASON) & (g.game_type == "REG")]
    out = {}
    for _, r in g.iterrows():
        t = str(r.gametime) if pd.notna(r.gametime) else "13:00"
        out[(int(r.week), frozenset((r.away_team, r.home_team)))] = {
            "kick": dt.datetime.fromisoformat(f"{r.gameday}T{t}").replace(tzinfo=NY), "done": bool(pd.notna(r.away_score))}
    return out


def track(entries, cand, kick, extra=None):
    """Keep one open treble up to date until its first kick-off, then lock it and start a new one."""
    for e in entries:
        if not e["locked"] and any(kick(l) <= NOW for l in e["legs"]):
            e["locked"] = True
    open_ = [e for e in entries if not e["locked"]]
    if open_:
        if cand:
            open_[-1]["legs"], open_[-1]["combined"] = cand["legs"], cand["combined"]
    elif cand:
        entries.append({"id": NOW.strftime("%Y%m%d%H%M"), "created": NOW.isoformat(timespec="minutes"),
                        "locked": False, "status": "open", "legs": cand["legs"], "combined": cand["combined"], **(extra or {})})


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


def main():
    print("history version 2")
    pf, hf = OUT / "picks.json", OUT / "history.json"
    if not pf.exists():
        print("no picks.json yet")
        return
    picks = json.loads(pf.read_text())
    hist = json.loads(hf.read_text()) if hf.exists() else {}
    hist.setdefault("football", [])
    hist.setdefault("nfl", [])

    if "football" in picks:
        F = picks["football"]
        ok = lambda s: fb_kick(s) > NOW
        future = [s for s in F["singles"] if ok(s)]
        # Group upcoming fixtures into rounds (a gap of a day with no games starts a new round)
        games = list(F.get("extra_games", []))
        sf = OUT / "soccer.json"
        if sf.exists():
            games += json.loads(sf.read_text())["games"]
        dates = sorted({g["date"] for g in games if fb_kick(g) > NOW})
        clusters, prev = [], None
        for d in dates:
            d0 = dt.date.fromisoformat(d)
            if prev is None or (d0 - prev).days > 1:
                clusters.append([])
            clusters[-1].append(d)
            prev = d0
        chosen, acca = [], None
        for c in clusters:
            inside = [s for s in future if s["date"] in c]
            cand = build(inside, lambda s: s["match"], ok)
            if cand:
                chosen, acca = inside, cand
                break
            if inside and not chosen:
                chosen = inside
        F["singles"] = (chosen or future)[:10]
        F["acca"] = acca
        print("football round used:", (min(x["date"] for x in chosen) + " to " + max(x["date"] for x in chosen)) if chosen else "none")
        track(hist["football"], F["acca"], fb_kick)
        try:
            settle_football(hist["football"])
        except Exception as e:
            print("football settle failed:", e)

    if "nfl" in picks:
        try:
            G = nfl_games()
            N = picks["nfl"]
            far = {"kick": NOW + dt.timedelta(days=30)}
            kick = lambda l: G.get((l["week"], frozenset((l["team"], l["opp"]))), far)["kick"]
            for s in N["singles"]:
                s["week"] = N["week"]
            ok = lambda s: kick(s) > NOW
            N["singles"] = [s for s in N["singles"] if ok(s)]
            N["acca"] = build(N["singles"], lambda s: frozenset((s["team"], s["opp"])), ok)
            track(hist["nfl"], N["acca"], kick, {"season": SEASON})
            settle_nfl(hist["nfl"], G)
        except Exception as e:
            print("nfl history failed:", e)

    for k in ("football", "nfl"):
        for e in hist[k]:
            e["status"] = status(e)
        hist[k] = hist[k][-60:]
        print(k, "trebles tracked:", len(hist[k]), "| won:", sum(e["status"] == "won" for e in hist[k]),
              "| lost:", sum(e["status"] == "lost" for e in hist[k]))
    hist["updated"] = NOW.strftime("%Y-%m-%d %H:%M UTC")
    hf.write_text(json.dumps(hist))
    pf.write_text(json.dumps(picks))


main()
