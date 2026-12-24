"""Adds League One and League Two fixtures (ESPN public scoreboard) to data/soccer.json."""
import io, json, difflib, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
TODAY = dt.date.today()
LEAGUES = {"E2": ("eng.3", "League One"), "E3": ("eng.4", "League Two")}
FILE = Path("data/soccer.json")


def get(url):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    try:
        text = r.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = r.content.decode("latin-1")
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def m(s):
    return round(float(s.mean()), 2) if len(s) else None


def team_stats(df, t):
    h, a = df[df.HomeTeam == t], df[df.AwayTeam == t]
    return {"games": {"home": len(h), "away": len(a)},
            "corners_for": {"home": m(h.HC), "away": m(a.AC)},
            "corners_against": {"home": m(h.AC), "away": m(a.HC)},
            "corners_total": {"home": m(h.HC + h.AC), "away": m(a.HC + a.AC)},
            "cards_for": {"home": m(h.HCards), "away": m(a.ACards)},
            "cards_total": {"home": m(h.HCards + h.ACards), "away": m(a.HCards + a.ACards)}}


def proj(h, a):
    try:
        hc = (h["corners_for"]["home"] + a["corners_against"]["away"]) / 2
        ac = (a["corners_for"]["away"] + h["corners_against"]["home"]) / 2
        k = h["cards_for"]["home"] + a["cards_for"]["away"]
        return {"home": round(hc, 1), "away": round(ac, 1), "total": round(hc + ac, 1), "cards": round(k, 1)}
    except TypeError:
        return None


def norm(n):
    n = "".join(ch if ch.isalnum() else " " for ch in str(n).lower().replace("'", ""))
    n = " ".join(n.split())
    for suf in (" fc", " afc"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    return n


def match_team(name, names):
    n = norm(name)
    normed = {norm(k): k for k in names}
    if n in normed:
        return normed[n]
    hit = [k for k in normed if n in k or k in n]
    if hit:
        return normed[hit[0]]
    c = difflib.get_close_matches(n, list(normed), n=1, cutoff=0.6)
    return normed[c[0]] if c else None


def main():
    print("lower leagues version 2")
    data = json.loads(FILE.read_text())
    games = data["games"]
    seen = {(g["home_name"], g["away_name"], g["date"]) for g in games}
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    added = 0
    for d, (slug, label) in LEAGUES.items():
        try:
            df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv")
            df = df.dropna(subset=["HomeTeam", "AwayTeam", "HC", "AC"]).copy()
            for c in ["HY", "AY", "HR", "AR"]:
                df[c] = df[c].fillna(0)
            df["HCards"], df["ACards"] = df.HY + df.HR, df.AY + df.AR
            names = set(df.HomeTeam) | set(df.AwayTeam)
            events = []
            for i in range(8):
                day = TODAY + dt.timedelta(days=i)
                u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day:%Y%m%d}"
                r = requests.get(u, headers=UA, timeout=30)
                if i == 0:
                    print("  ESPN reply:", r.status_code, r.text[:160].replace("\n", " "))
                events += r.json().get("events", [])
            print(label, ":", len(events), "events from ESPN")
            for e in events:
                comp = e["competitions"][0]["competitors"]
                home = next(c for c in comp if c["homeAway"] == "home")["team"]["displayName"]
                away = next(c for c in comp if c["homeAway"] == "away")["team"]["displayName"]
                when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/London"))
                hn, an = match_team(home, names), match_team(away, names)
                if not hn or not an:
                    print("  could not match", home, "v", away)
                    continue
                key = (hn, an, when.date().isoformat())
                if key in seen:
                    continue
                seen.add(key)
                hs, as_ = team_stats(df, hn), team_stats(df, an)
                games.append({"div": d, "date": key[2], "time": when.strftime("%H:%M"), "league": label,
                              "home_name": hn, "away_name": an, "home": hs, "away": as_, "proj": proj(hs, as_)})
                added += 1
        except Exception as ex:
            print(label, "failed:", ex)
    games.sort(key=lambda g: (g["date"], g["time"] or "99"))
    FILE.write_text(json.dumps(data))
    print("lower league fixtures added:", added)


main()
