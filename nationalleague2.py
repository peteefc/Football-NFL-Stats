"""Adds the National League as a stand-alone section (never used for best bets).
Fixtures and goals come from ESPN. Corners and cards come from football-data.co.uk when it has them.
Runs after extras.py and reuses its helpers."""
import json, difflib, datetime as dt
import pandas as pd

src = open("extras.py").read().rsplit("\nmain()", 1)[0]
ns = {}
exec(compile(src, "extras.py", "exec"), ns)
ns["ESPN"] = "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.5"
get, espn, fetch_match, team_rows, block, proj = ns["get"], ns["espn"], ns["fetch_match"], ns["team_rows"], ns["block"], ns["proj"]
TODAY, LON, OUT = ns["TODAY"], ns["LON"], ns["OUT"]
NOTE = "Corner and card figures are not available for this league, so only goals are shown."


def norm(n):
    n = "".join(ch if ch.isalnum() else " " for ch in str(n).lower().replace("'", ""))
    n = " ".join(n.split())
    for suf in (" fc", " afc"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    return n


def match_name(name, names):
    n = norm(name)
    normed = {norm(k): k for k in names}
    if n in normed:
        return normed[n]
    hit = [k for k in normed if n in k or k in n]
    if hit:
        return normed[hit[0]]
    c = difflib.get_close_matches(n, list(normed), n=1, cutoff=0.6)
    return normed[c[0]] if c else None


def fd_rows(code):
    df = get(f"https://www.football-data.co.uk/mmz4281/{code}/EC.csv")
    cols = [c for c in ("FTHG", "FTAG", "HC", "AC", "HY", "AY", "HR", "AR") if c in df.columns]
    print("football-data National League:", len(df), "rows | columns present:", cols)
    if not {"FTHG", "FTAG", "HC", "AC"} <= set(df.columns):
        return None
    df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
    with_c = int(df.HC.notna().sum())
    print("football-data National League: matches with corners", with_c, "of", len(df))
    if not len(df) or with_c < 0.5 * len(df):
        return None
    has_cards = {"HY", "AY"} <= set(df.columns)
    T = {}
    for r in df.itertuples():
        hc = int(r.HC) if pd.notna(r.HC) else None
        ac = int(r.AC) if pd.notna(r.AC) else None
        hk = ak = None
        if has_cards:
            hk = int(r.HY + (r.HR if "HR" in df.columns and pd.notna(r.HR) else 0))
            ak = int(r.AY + (r.AR if "AR" in df.columns and pd.notna(r.AR) else 0))
        T.setdefault(r.HomeTeam, {"h": [], "a": []})["h"].append((int(r.FTHG), int(r.FTAG), hc, ac, hk, ak))
        T.setdefault(r.AwayTeam, {"h": [], "a": []})["a"].append((int(r.FTAG), int(r.FTHG), ac, hc, ak, hk))
    return T


def national():
    cf = OUT / "nationalleague_matches.json"
    cache = json.loads(cf.read_text()) if cf.exists() else {"scanned_to": None, "matches": {}}
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    d = dt.date(y, 8, 1)
    if cache["scanned_to"]:
        d = max(d, dt.date.fromisoformat(cache["scanned_to"]) - dt.timedelta(days=2))
    upcoming, scanned, found = {}, 0, 0
    while d <= TODAY + dt.timedelta(days=7):
        try:
            events = espn("/scoreboard", dates=f"{d:%Y%m%d}").get("events", [])
            scanned += 1
        except Exception as ex:
            print("National League scoreboard failed for", d, ":", ex)
            events = []
        for e in events:
            found += 1
            t = e["status"]["type"]
            if t.get("completed"):
                if e["id"] not in cache["matches"]:
                    cache["matches"][e["id"]] = fetch_match(e)
            elif t.get("state") == "pre" and d >= TODAY:
                upcoming[e["id"]] = e
        d += dt.timedelta(days=1)
    cache["scanned_to"] = TODAY.isoformat()
    cf.write_text(json.dumps(cache))
    ms = list(cache["matches"].values())
    print("National League (ESPN): days scanned", scanned, "| events seen", found, "| matches stored", len(ms),
          "| with corners", sum(1 for m in ms if m.get("hc") is not None), "| upcoming", len(upcoming))
    T = None
    try:
        T = fd_rows(code)
    except Exception as ex:
        print("football-data National League failed:", ex)
    from_fd = T is not None
    if not from_fd:
        T = team_rows(cache["matches"])
    print("National League stats source:", "football-data.co.uk" if from_fd else "ESPN")
    games = []
    for e in upcoming.values():
        comp = e["competitions"][0]["competitors"]
        hn = next(c for c in comp if c["homeAway"] == "home")["team"]["displayName"]
        an = next(c for c in comp if c["homeAway"] == "away")["team"]["displayName"]
        kh, ka = (match_name(hn, T), match_name(an, T)) if from_fd else (hn, an)
        when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(LON)
        h = block(T[kh]["h"], T[kh]["a"]) if kh in T else None
        a = block(T[ka]["h"], T[ka]["a"]) if ka in T else None
        p = proj(h, a) if (h and a) else None
        g = {"div": "NL", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "league": "National League",
             "home_name": hn, "away_name": an, "home": h, "away": a, "proj": p}
        enough = bool(h and a) and all(sum(1 for r in T[k]["h"] + T[k]["a"] if r[2] is not None) >= 6 for k in (kh, ka))
        if not enough:
            g["note"] = NOTE
            g["proj"] = {"goals": p["goals"]} if p and "goals" in p else None
        games.append(g)
    print("National League fixtures with corner stats:", sum(1 for g in games if "note" not in g), "of", len(games))
    return games


def main():
    print("national league version 2")
    sf = OUT / "soccer.json"
    if not sf.exists():
        print("no soccer.json yet")
        return
    soccer = json.loads(sf.read_text())
    try:
        new = national()
        soccer["games"] = [g for g in soccer["games"] if g.get("div") != "NL"] + new
        soccer["games"].sort(key=lambda g: (g["date"], g.get("time") or "99"))
        sf.write_text(json.dumps(soccer))
    except Exception as e:
        print("National League failed:", e)


main()
