"""Fetches free football data and writes data/soccer.json and data/nfl.json."""
import io, json, datetime as dt
from pathlib import Path
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
TODAY = dt.date.today()
DIVS = {"E0": "Premier League", "E1": "Championship", "E2": "League One", "E3": "League Two"}
OUT = Path("data")
OUT.mkdir(exist_ok=True)


def get(url, enc="latin-1"):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    try:
        text = r.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = r.content.decode("latin-1")
    if text.lstrip().lower().startswith("<"):
        raise ValueError("Got a web page instead of a CSV from " + url + ": " + text[:150])
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def m(s):
    return round(float(s.mean()), 2) if len(s) else None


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
        return {"home": round(hc, 1), "away": round(ac, 1), "total": round(hc + ac, 1)}
    except TypeError:
        return None


def soccer():
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    teams = {}
    for d in DIVS:
        df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv")
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "HC", "AC"]).copy()
        for c in ["HY", "AY", "HR", "AR"]:
            df[c] = df[c].fillna(0)
        df["HCards"] = df.HY + df.HR
        df["ACards"] = df.AY + df.AR
        teams[d] = {t: team_stats(df, t) for t in set(df.HomeTeam) | set(df.AwayTeam)}
    fx = get("https://www.football-data.co.uk/fixtures.csv")
    low = {c.lower(): c for c in fx.columns}
    if not all(n in low for n in ["div", "date", "hometeam", "awayteam"]):
        raise ValueError(f"fixtures.csv columns: {list(fx.columns)[:15]} first rows: {fx.head(2).to_dict('records')}")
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
        games.append({
            "date": r.D.isoformat(), "time": str(r.Time) if pd.notna(r.Time) else "",
            "league": DIVS[r.Div], "home_name": r.HomeTeam, "away_name": r.AwayTeam,
            "home": h, "away": a, "proj": proj(h, a) if h and a else None,
        })
    return {"games": games}


def nfl():
    s = TODAY.year if TODAY.month >= 6 else TODAY.year - 1
    g = get("https://github.com/nflverse/nfldata/raw/master/data/games.csv", "utf-8")
    g = g[(g.season == s) & (g.game_type == "REG")]
    url = f"https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{s}.csv"
    p = get(url, "utf-8")
    p = p[p.season_type == "REG"].copy()
    cols = ["passing_yards", "rushing_yards", "receiving_yards", "attempts"]
    p[cols] = p[cols].fillna(0)

    # Yards each defence allowed per game over its last 5 games, and the league average
    conc, lg = {}, {}
    for k, c in [("pass", "passing_yards"), ("rush", "rushing_yards"), ("rec", "receiving_yards")]:
        w = p.groupby(["opponent_team", "week"])[c].sum().reset_index().sort_values("week")
        per = w.groupby("opponent_team").tail(5).groupby("opponent_team")[c].mean()
        conc[k] = per.round(1).to_dict()
        lg[k] = float(per.mean())

    def top(team, opp, col, k, pos, n):
        d = p[(p.team == team) & p.position.isin(pos)]
        latest = p[p.team == team].week.max()
        rows = []
        for name, x in d.groupby("player_display_name"):
            x = x.sort_values("week")
            if x.week.max() < latest - 1:  # skip players who haven't played recently
                continue
            v = [int(i) for i in x[col].tolist()[-5:]]
            avg = sum(v) / len(v)
            if avg <= 0:
                continue
            factor = conc[k].get(opp, lg[k]) / lg[k]
            rows.append({"name": name, "pos": x.position.iloc[-1], "last5": v,
                         "avg": round(avg, 1), "likely": round(avg * factor)})
        return sorted(rows, key=lambda r: -r["avg"])[:n]

    pend = g[g.away_score.isna()]
    wk = int(pend.week.min()) if len(pend) else int(g.week.max())
    games = []
    for _, r in g[g.week == wk].iterrows():
        gm = {"day": r.gameday, "time": r.gametime if pd.notna(r.gametime) else ""}
        for t, o, side in [(r.away_team, r.home_team, "away"), (r.home_team, r.away_team, "home")]:
            gm[side] = {
                "team": t, "opp": o,
                "opp_allows": {k: conc[k].get(o) for k in conc},
                "qb": top(t, o, "passing_yards", "pass", ["QB"], 1),
                "rush": top(t, o, "rushing_yards", "rush", ["RB", "QB", "FB", "WR"], 3),
                "rec": top(t, o, "receiving_yards", "rec", ["WR", "TE", "RB"], 6),
            }
        games.append(gm)
    return {"season": s, "week": wk, "league_avg": {k: round(v, 1) for k, v in lg.items()}, "games": games}


print("script version 2")
for name, fn in [("soccer", soccer), ("nfl", nfl)]:
    try:
        data = fn()
        data["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        (OUT / f"{name}.json").write_text(json.dumps(data))
        print(name, "ok")
    except Exception as e:
        print(name, "failed:", e)
