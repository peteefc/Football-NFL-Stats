"""Adds goal stats to every league and builds the stand-alone A-League section.
Runs after the best-bets steps, so the A-League never appears in best bets or the treble."""
import io, json, time, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd, requests

UA = {"User-Agent": "Mozilla/5.0"}
TODAY = dt.date.today()
LON = ZoneInfo("Europe/London")
DIVS = {"E0": "Premier League", "E1": "Championship", "E2": "League One", "E3": "League Two"}
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/aus.1"
OUT = Path("data")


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


def avg(l):
    return round(sum(l) / len(l), 2) if l else None


def share(pairs, test):
    return round(sum(1 for a, b in pairs if test(a, b)) / len(pairs), 2) if pairs else None


def goal_block(gf_h, ga_h, gf_a, ga_a):
    def side(gf, ga):
        pairs = list(zip(gf, ga))
        return {"for": avg(gf), "against": avg(ga), "total": avg([a + b for a, b in pairs]),
                "over25": share(pairs, lambda a, b: a + b > 2.5), "btts": share(pairs, lambda a, b: a > 0 and b > 0)}
    h, a = side(gf_h, ga_h), side(gf_a, ga_a)
    return {k: {"home": h[k], "away": a[k]} for k in h}


def goal_proj(h, a):
    try:
        hg = (h["for"]["home"] + a["against"]["away"]) / 2
        ag = (a["for"]["away"] + h["against"]["home"]) / 2
        return {"home": round(hg, 1), "away": round(ag, 1), "total": round(hg + ag, 1)}
    except TypeError:
        return None


# ------------------------------------------------ goals for the four English leagues
def fd_goals():
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    G = {}
    for d in DIVS:
        df = get(f"https://www.football-data.co.uk/mmz4281/{code}/{d}.csv").dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
        G[d] = {}
        for t in set(df.HomeTeam) | set(df.AwayTeam):
            h, a = df[df.HomeTeam == t], df[df.AwayTeam == t]
            G[d][t] = goal_block(h.FTHG.tolist(), h.FTAG.tolist(), a.FTAG.tolist(), a.FTHG.tolist())
    return G


def patch(games, G):
    for g in games:
        t = G.get(g.get("div"))
        if not t:
            continue
        h, a = t.get(g["home_name"]), t.get(g["away_name"])
        if h and g.get("home") is not None:
            g["home"]["goals"] = h
        if a and g.get("away") is not None:
            g["away"]["goals"] = a
        p = goal_proj(h, a) if (h and a) else None
        if p and g.get("proj") is not None:
            g["proj"]["goals"] = p


# ---------------------------------------------------------------- A-League
def espn(path, **params):
    time.sleep(0.15)
    r = requests.get(ESPN + path, params=params, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def to_int(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def stat_map(box, team_id):
    for t in box.get("teams", []):
        if str(t.get("team", {}).get("id")) == str(team_id):
            return {s.get("name"): s.get("displayValue") for s in t.get("statistics", [])}
    return {}


def fetch_match(e):
    comp = e["competitions"][0]["competitors"]
    home = next(c for c in comp if c["homeAway"] == "home")
    away = next(c for c in comp if c["homeAway"] == "away")
    m = {"id": e["id"], "date": e["date"], "home": home["team"]["displayName"], "away": away["team"]["displayName"],
         "hg": to_int(home.get("score")), "ag": to_int(away.get("score"))}
    try:
        box = espn("/summary", event=e["id"]).get("boxscore", {})
        hs, as_ = stat_map(box, home["team"]["id"]), stat_map(box, away["team"]["id"])
        m["hc"], m["ac"] = to_int(hs.get("wonCorners")), to_int(as_.get("wonCorners"))
        hy, ay = to_int(hs.get("yellowCards")), to_int(as_.get("yellowCards"))
        hr, ar = to_int(hs.get("redCards")) or 0, to_int(as_.get("redCards")) or 0
        m["hk"], m["ak"] = (hy + hr if hy is not None else None), (ay + ar if ay is not None else None)
    except Exception as ex:
        print("  match stats failed for", e["id"], ":", ex)
    return m


def team_rows(matches):
    T = {}
    for m in matches.values():
        if m.get("hg") is None or m.get("ag") is None:
            continue
        T.setdefault(m["home"], {"h": [], "a": []})["h"].append((m["hg"], m["ag"], m.get("hc"), m.get("ac"), m.get("hk"), m.get("ak")))
        T.setdefault(m["away"], {"h": [], "a": []})["a"].append((m["ag"], m["hg"], m.get("ac"), m.get("hc"), m.get("ak"), m.get("hk")))
    return T


def block(rows_h, rows_a):
    def side(rows):
        cr = [r for r in rows if r[2] is not None and r[3] is not None]
        kr = [r for r in rows if r[4] is not None and r[5] is not None]
        return {"cf": avg([r[2] for r in cr]), "ca": avg([r[3] for r in cr]), "ct": avg([r[2] + r[3] for r in cr]),
                "kf": avg([r[4] for r in kr]), "kt": avg([r[4] + r[5] for r in kr])}
    h, a = side(rows_h), side(rows_a)
    pair = lambda k: {"home": h[k], "away": a[k]}
    return {"games": {"home": len(rows_h), "away": len(rows_a)}, "corners_for": pair("cf"), "corners_against": pair("ca"),
            "corners_total": pair("ct"), "cards_for": pair("kf"), "cards_total": pair("kt"),
            "goals": goal_block([r[0] for r in rows_h], [r[1] for r in rows_h], [r[0] for r in rows_a], [r[1] for r in rows_a])}


def proj(h, a):
    out = {}
    try:
        hc = (h["corners_for"]["home"] + a["corners_against"]["away"]) / 2
        ac = (a["corners_for"]["away"] + h["corners_against"]["home"]) / 2
        out.update({"home": round(hc, 1), "away": round(ac, 1), "total": round(hc + ac, 1)})
        out["cards"] = round(h["cards_for"]["home"] + a["cards_for"]["away"], 1)
    except TypeError:
        pass
    g = goal_proj(h["goals"], a["goals"])
    if g:
        out["goals"] = g
    return out or None


def aleague():
    cf = OUT / "aleague_matches.json"
    cache = json.loads(cf.read_text()) if cf.exists() else {"scanned_to": None, "matches": {}}
    y = TODAY.year if TODAY.month >= 7 else TODAY.year - 1
    d = dt.date(y, 10, 1)
    if cache["scanned_to"]:
        d = max(d, dt.date.fromisoformat(cache["scanned_to"]) - dt.timedelta(days=2))
    upcoming, scanned, found = {}, 0, 0
    while d <= TODAY + dt.timedelta(days=7):
        try:
            events = espn("/scoreboard", dates=f"{d:%Y%m%d}").get("events", [])
            scanned += 1
        except Exception as ex:
            print("A-League scoreboard failed for", d, ":", ex)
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
    print("A-League: days scanned", scanned, "| events seen", found, "| matches stored", len(cache["matches"]), "| upcoming", len(upcoming))
    T = team_rows(cache["matches"])
    games = []
    for e in upcoming.values():
        comp = e["competitions"][0]["competitors"]
        hn = next(c for c in comp if c["homeAway"] == "home")["team"]["displayName"]
        an = next(c for c in comp if c["homeAway"] == "away")["team"]["displayName"]
        when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(LON)
        h = block(T[hn]["h"], T[hn]["a"]) if hn in T else None
        a = block(T[an]["h"], T[an]["a"]) if an in T else None
        games.append({"div": "AUS", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "league": "A-League",
                      "home_name": hn, "away_name": an, "home": h, "away": a, "proj": proj(h, a) if (h and a) else None})
    return games


def main():
    print("extras version 1")
    sf, pf = OUT / "soccer.json", OUT / "picks.json"
    soccer = json.loads(sf.read_text()) if sf.exists() else None
    picks = json.loads(pf.read_text()) if pf.exists() else None
    try:
        G = fd_goals()
        if soccer:
            patch(soccer["games"], G)
        if picks and "football" in picks:
            patch(picks["football"].get("extra_games", []), G)
        print("goal stats added")
    except Exception as e:
        print("goal stats failed:", e)
    if soccer:
        try:
            new = aleague()
            soccer["games"] = [g for g in soccer["games"] if g.get("div") != "AUS"] + new
            soccer["games"].sort(key=lambda g: (g["date"], g.get("time") or "99"))
        except Exception as e:
            print("A-League failed:", e)
        sf.write_text(json.dumps(soccer))
    if picks:
        pf.write_text(json.dumps(picks))


main()
