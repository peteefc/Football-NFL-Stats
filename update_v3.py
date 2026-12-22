"""Builds data/soccer.json and data/nfl.json (team stats, projections, best bets, player stats)."""
import io, os, json, difflib, datetime as dt
from pathlib import Path
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
TODAY = dt.date.today()
DIVS = {"E0": "Premier League", "E1": "Championship", "E2": "League One", "E3": "League Two"}
KEY = os.environ.get("API_FOOTBALL_KEY", "").strip()
OUT = Path("data")
OUT.mkdir(exist_ok=True)


def get(url, enc="latin-1"):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    try:
        text = r.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = r.content.decode(enc)
    if text.lstrip().lower().startswith("<"):
        raise ValueError("Got a web page instead of a CSV from " + url + ": " + text[:150])
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def m(s):
    return round(float(s.mean()), 2) if len(s) else None


# ---------------------------------------------------------------- soccer teams
def team_stats(df, t):
    h, a = df[df.HomeTeam == t], df[df.AwayTeam == t]
    return {
        "games": {"home": len(h), "away": len(a)},
        "corners_for": {"home": m(h.HC), "away": m(a.AC)},
        "corners_against": {"home": m(h.AC), "away": m(a.HC)},
        "corners_total": {"home": m(h.HC + h.AC), "away": m(a.HC + a.AC)},
        "cards_for": {"home": m(h.HCards), "away": m(a.ACards)},
        "cards_total": {"home": m(h.HCards + h.ACards), "away": m(a.HCards + a.ACards)},
    }


def proj(h, a):
    try:
        hc = (h["corners_for"]["home"] + a["corners_against"]["away"]) / 2
        ac = (a["corners_for"]["away"] + h["corners_against"]["home"]) / 2
        k = h["cards_for"]["home"] + a["cards_for"]["away"]
        return {"home": round(hc, 1), "away": round(ac, 1), "total": round(hc + ac, 1), "cards": round(k, 1)}
    except TypeError:
        return None


# ------------------------------------------------- Premier League player stats
ALIAS = {"man united": "manchester united", "man city": "manchester city", "nottm forest": "nottingham forest",
         "spurs": "tottenham", "wolves": "wolverhampton wanderers", "brighton": "brighton hove albion",
         "leeds": "leeds united", "newcastle": "newcastle united", "west ham": "west ham united",
         "sheffield utd": "sheffield united", "west brom": "west bromwich albion"}


def norm(n):
    n = "".join(ch if ch.isalnum() else " " for ch in str(n).lower().replace("'", ""))
    return " ".join(n.split())


def match_team(name, cands):
    n = ALIAS.get(norm(name), norm(name))
    normed = {norm(k): k for k in cands}
    if n in normed:
        return cands[normed[n]]
    hit = [k for k in normed if n in k or k in n]
    if hit:
        return cands[normed[hit[0]]]
    c = difflib.get_close_matches(n, list(normed), n=1, cutoff=0.6)
    return cands[normed[c[0]]] if c else None


def api(path, **params):
    r = requests.get("https://v3.football.api-sports.io" + path, headers={"x-apisports-key": KEY},
                     params=params, timeout=60)
    r.raise_for_status()
    j = r.json()
    if j.get("errors"):
        raise ValueError(str(j["errors"]))
    return j["response"]


def pl_players(pl_games, season):
    teams = {t["team"]["name"]: t["team"]["id"] for t in api("/teams", league=39, season=season)}
    need = {}
    for g in pl_games:
        for nm in (g["home_name"], g["away_name"]):
            tid = match_team(nm, teams)
            if tid is not None:
                need[nm] = tid
    team_fx = {}
    for tid in set(need.values()):
        fx = api("/fixtures", team=tid, league=39, season=season, last=5)
        team_fx[tid] = [f["fixture"]["id"] for f in sorted(fx, key=lambda f: f["fixture"]["timestamp"])]
    stats = {fid: api("/fixtures/players", fixture=fid) for fid in {f for v in team_fx.values() for f in v}}
    out = {}
    for nm, tid in need.items():
        rows = {}
        for fid in team_fx[tid]:
            for side in stats[fid]:
                if side["team"]["id"] != tid:
                    continue
                for p in side["players"]:
                    s = p["statistics"][0]
                    if not (s["games"].get("minutes") or 0):
                        continue
                    r = rows.setdefault(p["player"]["name"], {"fouls": [], "won": [], "shots": []})
                    r["fouls"].append(int(s["fouls"].get("committed") or 0))
                    r["won"].append(int(s["fouls"].get("drawn") or 0))
                    r["shots"].append(int(s["shots"].get("total") or 0))
        lst = []
        for name, r in rows.items():
            if len(r["fouls"]) < 2:
                continue
            avg = lambda k: round(sum(r[k]) / len(r[k]), 1)
            lst.append({"name": name, "apps": len(r["fouls"]), **r,
                        "avg_f": avg("fouls"), "avg_w": avg("won"), "avg_s": avg("shots")})
        out[nm] = sorted(lst, key=lambda x: -(x["avg_f"] + x["avg_w"] + x["avg_s"]))[:10]
    return out


# ---------------------------------------------------------------------- soccer
def soccer():
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    teams, lg = {}, {}
    for d in DIVS:
        df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv")
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "HC", "AC"]).copy()
        for c in ["HY", "AY", "HR", "AR"]:
            df[c] = df[c].fillna(0)
        df["HCards"] = df.HY + df.HR
        df["ACards"] = df.AY + df.AR
        tc, tk = df.HC + df.AC, df.HCards + df.ACards
        lg[d] = {"corners": (float(tc.mean()), float(tc.std())), "cards": (float(tk.mean()), float(tk.std()))}
        teams[d] = {t: team_stats(df, t) for t in set(df.HomeTeam) | set(df.AwayTeam)}

    fx = get("https://www.football-data.co.uk/fixtures.csv")
    low = {c.lower(): c for c in fx.columns}
    if not all(n in low for n in ["div", "date", "hometeam", "awayteam"]):
        raise ValueError(f"fixtures.csv columns: {list(fx.columns)[:15]}")
    fx = fx.rename(columns={low["div"]: "Div", low["date"]: "Date", low["hometeam"]: "HomeTeam", low["awayteam"]: "AwayTeam"})
    if "time" in low:
        fx = fx.rename(columns={low["time"]: "Time"})
    else:
        fx["Time"] = ""
    fx = fx[fx.Div.isin(DIVS)].copy()
    fx["D"] = pd.to_datetime(fx.Date, dayfirst=True, errors="coerce").dt.date
    fx = fx[(fx.D >= TODAY) & (fx.D <= TODAY + dt.timedelta(days=7))].sort_values(["D", "Time"])

    games = []
    for _, r in fx.iterrows():
        h, a = teams[r.Div].get(r.HomeTeam), teams[r.Div].get(r.AwayTeam)
        games.append({"div": r.Div, "date": r.D.isoformat(), "time": str(r.Time) if pd.notna(r.Time) else "",
                      "league": DIVS[r.Div], "home_name": r.HomeTeam, "away_name": r.AwayTeam,
                      "home": h, "away": a, "proj": proj(h, a) if h and a else None})

    # Best bets: how far each projection sits from the league's typical match total
    bets = {"corners": [], "cards": [], "players": {"fouls": [], "won": [], "shots": []}}
    for g in games:
        if not g["proj"] or g["home"]["games"]["home"] < 4 or g["away"]["games"]["away"] < 4:
            continue
        for key in ("corners", "cards"):
            val = g["proj"]["total" if key == "corners" else "cards"]
            mean, sd = lg[g["div"]][key]
            if not sd:
                continue
            z = (val - mean) / sd
            bets[key].append({"date": g["date"], "league": g["league"], "match": f"{g['home_name']} v {g['away_name']}",
                              "proj": val, "avg": round(mean, 1), "lean": "Over" if z > 0 else "Under",
                              "score": round(abs(z), 2)})
    for key in ("corners", "cards"):
        bets[key] = sorted(bets[key], key=lambda b: -b["score"])[:8]

    players, note = {}, None
    pl_games = [g for g in games if g["div"] == "E0"]
    if not KEY:
        note = "Player fouls and shots need an API-Football key. See the setup notes."
    elif pl_games:
        try:
            players = pl_players(pl_games, y)
        except Exception as e:
            note = "Player stats could not be loaded: " + str(e)[:120]
            print("players failed:", e)
    for g in pl_games:
        for nm, opp in ((g["home_name"], g["away_name"]), (g["away_name"], g["home_name"])):
            for p in players.get(nm, []):
                row = {"name": p["name"], "team": nm, "match": f"{g['home_name']} v {g['away_name']}", "last5": None}
                for k, lst, av in (("fouls", "fouls", "avg_f"), ("won", "won", "avg_w"), ("shots", "shots", "avg_s")):
                    bets["players"][k].append({**row, "last5": p[lst], "avg": p[av]})
    for k in bets["players"]:
        bets["players"][k] = sorted(bets["players"][k], key=lambda b: -b["avg"])[:6]
    return {"games": games, "bets": bets, "players": players, "players_note": note}


# ------------------------------------------------------------------------- NFL
def nfl():
    s = TODAY.year if TODAY.month >= 6 else TODAY.year - 1
    g = get("https://github.com/nflverse/nfldata/raw/master/data/games.csv", "utf-8")
    g = g[(g.season == s) & (g.game_type == "REG")]
    p = get(f"https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{s}.csv", "utf-8")
    p = p[p.season_type == "REG"].copy()
    cols = ["passing_yards", "rushing_yards", "receiving_yards", "attempts"]
    p[cols] = p[cols].fillna(0)

    conc, lgavg = {}, {}
    for k, c in [("pass", "passing_yards"), ("rush", "rushing_yards"), ("rec", "receiving_yards")]:
        w = p.groupby(["opponent_team", "week"])[c].sum().reset_index().sort_values("week")
        per = w.groupby("opponent_team").tail(5).groupby("opponent_team")[c].mean()
        conc[k] = per.round(1).to_dict()
        lgavg[k] = float(per.mean())

    def top(team, opp, col, k, pos, n):
        d = p[(p.team == team) & p.position.isin(pos)]
        latest = p[p.team == team].week.max()
        rows = []
        for name, x in d.groupby("player_display_name"):
            x = x.sort_values("week")
            if x.week.max() < latest - 1:
                continue
            v = [int(i) for i in x[col].tolist()[-5:]]
            avg = sum(v) / len(v)
            if avg <= 0:
                continue
            factor = conc[k].get(opp, lgavg[k]) / lgavg[k]
            rows.append({"name": name, "pos": x.position.iloc[-1], "last5": v,
                         "avg": round(avg, 1), "likely": round(avg * factor)})
        return sorted(rows, key=lambda r: -r["avg"])[:n]

    pend = g[g.away_score.isna()]
    wk = int(pend.week.min()) if len(pend) else int(g.week.max())
    games = []
    cand = []
    for _, r in g[g.week == wk].iterrows():
        gm = {"day": r.gameday, "time": r.gametime if pd.notna(r.gametime) else ""}
        for t, o, side in [(r.away_team, r.home_team, "away"), (r.home_team, r.away_team, "home")]:
            gm[side] = {"team": t, "opp": o, "opp_allows": {k: conc[k].get(o) for k in conc},
                        "qb": top(t, o, "passing_yards", "pass", ["QB"], 1),
                        "rush": top(t, o, "rushing_yards", "rush", ["RB", "QB", "FB", "WR"], 3),
                        "rec": top(t, o, "receiving_yards", "rec", ["WR", "TE", "RB"], 6)}
            for key, label, floor in (("qb", "pass", 150), ("rush", "rush", 35), ("rec", "rec", 30)):
                for pl in gm[side][key]:
                    if pl["avg"] >= floor:
                        cand.append({"market": label, "name": pl["name"], "team": t, "opp": o, "last5": pl["last5"],
                                     "avg": pl["avg"], "likely": pl["likely"], "ratio": round(pl["likely"] / pl["avg"], 3)})
        games.append(gm)
    bets = {k: sorted([c for c in cand if c["market"] == k and c["ratio"] >= 1.03], key=lambda c: -c["ratio"])[:5]
            for k in ("pass", "rush", "rec")}
    bets["under"] = sorted([c for c in cand if c["ratio"] <= 0.95], key=lambda c: c["ratio"])[:5]
    return {"season": s, "week": wk, "league_avg": {k: round(v, 1) for k, v in lgavg.items()},
            "games": games, "bets": bets}


print("script version 3")
for name, fn in [("soccer", soccer), ("nfl", nfl)]:
    try:
        data = fn()
        data["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        (OUT / f"{name}.json").write_text(json.dumps(data))
        print(name, "ok")
    except Exception as e:
        print(name, "failed:", e)
