"""Adds the National League as a stand-alone section (never used for best bets).
Runs after extras.py and reuses its ESPN helpers."""
import json, datetime as dt

src = open("extras.py").read().rsplit("\nmain()", 1)[0]
ns = {}
exec(compile(src, "extras.py", "exec"), ns)
ns["ESPN"] = "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.5"
espn, fetch_match, team_rows, block, proj = ns["espn"], ns["fetch_match"], ns["team_rows"], ns["block"], ns["proj"]
TODAY, LON, OUT = ns["TODAY"], ns["LON"], ns["OUT"]


def national():
    cf = OUT / "nationalleague_matches.json"
    cache = json.loads(cf.read_text()) if cf.exists() else {"scanned_to": None, "matches": {}}
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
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
    print("National League: days scanned", scanned, "| events seen", found, "| matches stored", len(ms),
          "| with corners", sum(1 for m in ms if m.get("hc") is not None), "| with cards", sum(1 for m in ms if m.get("hk") is not None),
          "| upcoming", len(upcoming))
    T = team_rows(cache["matches"])
    games = []
    for e in upcoming.values():
        comp = e["competitions"][0]["competitors"]
        hn = next(c for c in comp if c["homeAway"] == "home")["team"]["displayName"]
        an = next(c for c in comp if c["homeAway"] == "away")["team"]["displayName"]
        when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(LON)
        h = block(T[hn]["h"], T[hn]["a"]) if hn in T else None
        a = block(T[an]["h"], T[an]["a"]) if an in T else None
        games.append({"div": "NL", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "league": "National League",
                      "home_name": hn, "away_name": an, "home": h, "away": a, "proj": proj(h, a) if (h and a) else None})
    return games


def main():
    print("national league version 1")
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
        print("National League fixtures:", len(new))
    except Exception as e:
        print("National League failed:", e)


main()
