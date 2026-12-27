"""Adds a Lucky 15 (four selections from four races, 15 bets) to today's racing picks and settles it.
Runs after racing.py and reuses its scoring code."""
import json, datetime as dt

src = open("racing.py").read().rsplit("\nmain()", 1)[0]
ns = {}
exec(compile(src, "racing.py", "exec"), ns)
api, score_race, pick, settle = ns["api"], ns["score_race"], ns["pick"], ns["settle"]
LON, NOW, OUT, USER, PASSWORD = ns["LON"], ns["NOW"], ns["OUT"], ns["USER"], ns["PASSWORD"]


def l15_points(picks):
    """Profit or loss in points at starting price: 15 points staked, 1 point on each of the 15 bets."""
    if any(p["outcome"] in (None, "unknown") for p in picks):
        return None
    prod = 1.0
    for p in picks:
        if p["outcome"] == "won":
            sp = (p.get("result") or {}).get("sp_dec") or 0
            if not sp:
                return None
            prod *= 1 + sp
        elif p["outcome"] == "void":
            prod *= 2
    return round(prod - 1 - 15, 2)


def main():
    print("lucky 15 version 1")
    if not USER or not PASSWORD:
        print("no racing credentials set")
        return
    hf = OUT / "racing_history.json"
    if not hf.exists():
        print("no racing history yet")
        return
    hist = json.loads(hf.read_text())
    today = NOW.date().isoformat()
    day = next((d for d in hist["days"] if d["date"] == today), None)
    if day is None:
        print("no picks for today yet")
        return
    if "l15" not in day:  # made once, then never changed
        try:
            cards = api("/v1/racecards/free", day="today")["racecards"]
            best = {}
            for r in cards:
                if r.get("region") not in ("GB", "IRE") or r.get("date") != today or not r.get("off_dt") or r.get("is_abandoned"):
                    continue
                if len(r["runners"]) < 5:
                    continue
                r["off_dt"] = dt.datetime.fromisoformat(r["off_dt"]).astimezone(LON).isoformat(timespec="minutes")
                if dt.datetime.fromisoformat(r["off_dt"]) <= NOW:
                    continue
                o, hcap, npl = score_race(r)
                x = max(o, key=lambda z: z["p_win"])
                best[r["race_id"]] = (x["p_win"], r, x, hcap, npl)
            top = sorted(best.values(), key=lambda t: -t[0])[:4]
            if len(top) == 4:
                day["l15"] = sorted((pick(r, x, h, n) for _, r, x, h, n in top), key=lambda p: p["off"])
                print("lucky 15 made:", [p["horse"] for p in day["l15"]])
            else:
                print("fewer than four races left for a lucky 15:", len(top))
        except Exception as e:
            print("lucky 15 racecards failed:", e)
    if any(p["outcome"] is None for p in day.get("l15", [])):
        results = {}
        for path in ("/v1/results/today/free", "/v1/results/today"):
            try:
                j = api(path)
                results = {x["race_id"]: x for x in j.get("results", [])}
                print("results from", path, ":", len(results), "races")
                break
            except Exception as e:
                print("results failed:", e)
        for p in day["l15"]:
            settle(p, results, "nap")
    for d in hist["days"]:
        legs = d.get("l15")
        if not legs:
            continue
        if d["date"] < today:
            for p in legs:
                if p["outcome"] is None:
                    p["outcome"] = "unknown"
        d["l15_points"] = l15_points(legs)
    hf.write_text(json.dumps(hist))
    rf = OUT / "racing.json"
    if rf.exists():
        r = json.loads(rf.read_text())
        r["l15"], r["l15_points"] = day.get("l15"), day.get("l15_points")
        rf.write_text(json.dumps(r))


main()
