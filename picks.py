"""Suggested bets (with past hit rates) and extra fixtures. Writes data/picks.json."""
import io, json, difflib, datetime as dt
from pathlib import Path
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
TODAY = dt.date.today()
DIVS = {"E0": "Premier League", "E1": "Championship", "E2": "League One", "E3": "League Two"}
TSDB = {"E0": 4328, "E1": 4329, "E2": 4396, "E3": 4397}
OUT = Path("data")
OUT.mkdir(exist_ok=True)
ALIAS = {"man united": "manchester united", "man city": "manchester city", "nottm forest": "nottingham forest",
         "spurs": "tottenham", "wolves": "wolverhampton wanderers", "brighton": "brighton hove albion",
         "leeds": "leeds united", "newcastle": "newcastle united", "west ham": "west ham united"}


def get(url, enc="latin-1"):
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    try:
        text = r.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = r.content.decode(enc)
    if text.lstrip().lower().startswith("<"):
        raise ValueError("Got a web page instead of a CSV from " + url)
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    return df


def avg(l):
    return round(sum(l) / len(l), 2) if l else None


def norm(n):
    n = "".join(ch if ch.isalnum() else " " for ch in str(n).lower().replace("'", ""))
    n = " ".join(n.split())
    for suf in (" fc", " afc"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    return ALIAS.get(n, n)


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


# ---------------------------------------------------------------- football
def season_data():
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    T = {}
    for d in DIVS:
        df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv")
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "HC", "AC"]).copy()
        for c in ["HY", "AY", "HR", "AR"]:
            df[c] = df[c].fillna(0)
        df["TC"], df["TK"] = df.HC + df.AC, df.HY + df.AY + df.HR + df.AR
        T[d] = {}
        for t in set(df.HomeTeam) | set(df.AwayTeam):
            h, a = df[df.HomeTeam == t], df[df.AwayTeam == t]
            T[d][t] = {"h": {"tc": h.TC.tolist(), "tk": h.TK.tolist(), "cf": h.HC.tolist(), "ca": h.AC.tolist(), "kf": (h.HY + h.HR).tolist()},
                       "a": {"tc": a.TC.tolist(), "tk": a.TK.tolist(), "cf": a.AC.tolist(), "ca": a.HC.tolist(), "kf": (a.AY + a.AR).tolist()}}
    return T


def stats(t):
    h, a = t["h"], t["a"]
    return {"games": {"home": len(h["tc"]), "away": len(a["tc"])},
            "corners_for": {"home": avg(h["cf"]), "away": avg(a["cf"])},
            "corners_against": {"home": avg(h["ca"]), "away": avg(a["ca"])},
            "corners_total": {"home": avg(h["tc"]), "away": avg(a["tc"])},
            "cards_for": {"home": avg(h["kf"]), "away": avg(a["kf"])},
            "cards_total": {"home": avg(h["tk"]), "away": avg(a["tk"])}}


def proj(h, a):
    try:
        hc = (h["corners_for"]["home"] + a["corners_against"]["away"]) / 2
        ac = (a["corners_for"]["away"] + h["corners_against"]["home"]) / 2
        k = h["cards_for"]["home"] + a["cards_for"]["away"]
        return {"home": round(hc, 1), "away": round(ac, 1), "total": round(hc + ac, 1), "cards": round(k, 1)}
    except TypeError:
        return None      

def extra_fixtures(existing, T):
    seen = {(g["home_name"], g["away_name"], g["date"]) for g in existing}
    new = []
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    for d, f in (("E0", "en.1"), ("E1", "en.2")):
        try:
            u = f"https://raw.githubusercontent.com/openfootball/football.json/master/{y}-{(y + 1) % 100:02d}/{f}.json"
            matches = requests.get(u, headers=UA, timeout=30).json()["matches"]
        except Exception as e:
            print("openfootball failed for", DIVS[d], ":", e)
            continue
        for m in matches:
            dd = m.get("date")
            if not dd or m.get("score") or not (TODAY <= dt.date.fromisoformat(dd) <= TODAY + dt.timedelta(days=7)):
                continue
            hn, an = match_team(m["team1"], T[d]), match_team(m["team2"], T[d])
            if not hn or not an or (hn, an, dd) in seen:
                continue
            seen.add((hn, an, dd))
            h, a = stats(T[d][hn]), stats(T[d][an])
            new.append({"div": d, "date": dd, "time": m.get("time") or "", "league": DIVS[d],
                        "home_name": hn, "away_name": an, "home": h, "away": a, "proj": proj(h, a)})
    for d, lid in TSDB.items():
        try:
            r = requests.get(f"https://www.thesportsdb.com/api/v1/json/3/eventsnextleague.php?id={lid}", headers=UA, timeout=30)
            events = r.json().get("events") or []
        except Exception as e:
            print("second fixtures source failed for", DIVS[d], ":", e)
            continue
        for e in events:
            dd = e.get("dateEvent")
            if not dd or not (TODAY <= dt.date.fromisoformat(dd) <= TODAY + dt.timedelta(days=7)):
                continue
            hn, an = match_team(e["strHomeTeam"], T[d]), match_team(e["strAwayTeam"], T[d])
            if not hn or not an or (hn, an, dd) in seen:
                continue
            seen.add((hn, an, dd))
            h, a = stats(T[d][hn]), stats(T[d][an])
            new.append({"div": d, "date": dd, "time": (e.get("strTime") or "")[:5], "league": DIVS[d],
                        "home_name": hn, "away_name": an, "home": h, "away": a, "proj": proj(h, a)})
    return new


def suggest(games, T):
    out = []
    for g in games:
        H, A = T[g["div"]].get(g["home_name"]), T[g["div"]].get(g["away_name"])
        if not H or not A:
            continue
        for key, label, win in (("tc", "corners", 3), ("tk", "cards", 2)):
            hl, al = H["h"][key], A["a"][key]
            if len(hl) < 6 or len(al) < 6:
                continue
            p = (sum(hl) / len(hl) + sum(al) / len(al)) / 2
            best = None
            for L in [x + 0.5 for x in range(1, 25)]:
                if abs(L - p) > win or L < (7 if key == "tc" else 3):
                    continue
                over = (sum(v > L for v in hl) / len(hl) + sum(v > L for v in al) / len(al)) / 2
                for direction, rate in (("Over", over),):
                    if rate >= 0.7 and (best is None or abs(L - p) < best[0]):
                        best = (abs(L - p), direction, L, rate)
            if best:
                out.append({"date": g["date"], "time": g["time"], "league": g["league"],
                            "match": f"{g['home_name']} v {g['away_name']}", "market": "Total " + label,
                            "dir": best[1], "line": best[2], "rate": round(best[3], 2), "proj": round(p, 1),
                            "sample": f"{len(hl)} home games, {len(al)} away games"})
    return sorted(out, key=lambda s: -s["rate"])


def acca(singles, keyf):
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
    c = 1.0
    for s in legs:
        c *= s["rate"]
    return {"legs": legs, "combined": round(c, 2)}


def football():
    T = season_data()
    f = OUT / "soccer.json"
    existing = json.loads(f.read_text())["games"] if f.exists() else []
    print("fixtures already known:", {DIVS[d]: sum(g["div"] == d for g in existing) for d in DIVS})
    extra = extra_fixtures(existing, T)
    print("extra fixtures added:", len(extra))
    singles = suggest(existing + extra, T)
    return {"extra_games": extra, "singles": singles[:10], "acca": acca(singles, lambda s: s["match"])}
