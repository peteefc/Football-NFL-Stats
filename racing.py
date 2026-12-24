"""Horse racing selections from The Racing API free plan.
Writes data/racing.json (today's picks) and data/racing_history.json (every day's picks and results)."""
import os, re, json, time, zlib, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, requests

BASE = "https://api.theracingapi.com"
USER = os.environ.get("RACING_API_USER", "").strip()
PASSWORD = os.environ.get("RACING_API_PASSWORD", "").strip()
LON = ZoneInfo("Europe/London")
NOW = dt.datetime.now(LON)
OUT = Path("data")
OUT.mkdir(exist_ok=True)
FORM_PTS = {"1": 10, "2": 7, "3": 5, "4": 3, "5": 2, "6": 1}


def api(path, **params):
    time.sleep(1.1)  # free plan allows 1 request per second
    r = requests.get(BASE + path, auth=(USER, PASSWORD), params=params, timeout=60)
    if r.status_code != 200:
        raise ValueError(f"{path} returned {r.status_code}: {r.text[:120]}")
    return r.json()


def num(x):
    try:
        return float(str(x).strip())
    except ValueError:
        return None


def form_score(form):
    runs = [c for c in (form or "") if c.isalnum()][-5:]
    if not runs:
        return None
    w = list(range(1, len(runs) + 1))  # the last figure is the most recent run
    return sum(wi * FORM_PTS.get(c, 0) for wi, c in zip(w, runs)) / (sum(w) * 10)


def fresh(days):
    if days is None:
        return 0.5
    for limit, s in ((6, 0.35), (14, 0.7), (45, 1.0), (90, 0.7), (180, 0.4)):
        if days <= limit:
            return s
    return 0.2


def places_for(n, hcap):
    if n < 5:
        return 1
    if n < 8:
        return 2
    return 4 if (hcap and n >= 16) else 3


def ew_fraction(n, hcap):
    return "1/4" if (n < 8 or (hcap and n >= 12)) else "1/5"


def probs(scores, n_places, seed, k=3.5, sims=4000):
    rng = np.random.default_rng(seed)
    g = rng.gumbel(size=(sims, len(scores))) + k * np.array(scores)
    order = np.argsort(-g, axis=1)
    ranks = np.empty_like(order)
    ranks[np.arange(sims)[:, None], order] = np.arange(len(scores))[None, :]
    return (ranks == 0).mean(0), (ranks < n_places).mean(0)


def score_race(race):
    hcap = "handicap" in race["race_name"].lower()
    runs = race["runners"]
    ofrs = [num(r.get("ofr")) for r in runs]
    valid = [o for o in ofrs if o]
    lo, hi = (min(valid), max(valid)) if len(valid) >= 2 else (0, 0)
    eff = []
    for r in runs:
        claim = re.search(r"\((\d+)\)", r.get("jockey") or "")
        eff.append((num(r.get("lbs")) or 0) - (int(claim.group(1)) if claim else 0))
    wlo, whi = min(eff), max(eff)
    order = sorted([o for o in valid], reverse=True)
    out = []
    for r, ofr, ew in zip(runs, ofrs, eff):
        f = form_score(r.get("form"))
        rating = (ofr - lo) / (hi - lo) if (ofr and hi > lo) else 0.5
        weight = 1 - (ew - wlo) / (whi - wlo) if (hcap and whi > wlo and ew) else 0.5
        days = num(r.get("last_run"))
        score = 0.45 * (f if f is not None else 0.3) + 0.30 * rating + 0.10 * weight + 0.15 * fresh(days)
        why = [f"form {r['form']}" if r.get("form") else "no form figures (first run)"]
        if ofr:
            rank = order.index(ofr) + 1
            why.append("top rated" if rank == 1 else f"rated {int(ofr)} ({rank} of {len(valid)})")
        if ew:
            why.append(f"carries {int(ew) // 14}st {int(ew) % 14}lb")
        if days is not None:
            why.append(f"{int(days)} days since last run")
        out.append({"horse": r["horse"], "horse_id": r["horse_id"], "number": r.get("number"), "jockey": r.get("jockey"),
                    "trainer": r.get("trainer"), "form": r.get("form") or "", "ofr": ofr, "score": round(score, 3), "why": why})
    n = len(runs)
    npl = places_for(n, hcap)
    pw, pp = probs([o["score"] for o in out], npl, seed=zlib.crc32(race["race_id"].encode()))
    for o, a, b in zip(out, pw, pp):
        o["p_win"], o["p_place"] = round(float(a), 3), round(float(b), 3)
    return out, hcap, npl


def pick(race, o, hcap, npl):
    n = len(race["runners"])
    return {"race_id": race["race_id"], "course": race["course"], "off": race["off_dt"], "race_name": race["race_name"],
            "going": race.get("going"), "dist_f": race.get("distance_f"), "class": race.get("race_class"), "runners": n,
            "horse": o["horse"], "horse_id": o["horse_id"], "number": o["number"], "jockey": o["jockey"], "trainer": o["trainer"],
            "form": o["form"], "why": o["why"], "p_win": o["p_win"], "p_place": o["p_place"],
            "fair": round(1 / o["p_win"] - 1, 1) if o["p_win"] else None,
            "places": npl, "fraction": ew_fraction(n, hcap), "outcome": None, "result": None}


def choose(races):
    cand = []
    for race in races:
        o, hcap, npl = score_race(race)
        for x in o:
            cand.append((race, x, hcap, npl))
    if not cand:
        return None, None
    race, x, hcap, npl = max(cand, key=lambda c: c[1]["p_win"])
    nap = pick(race, x, hcap, npl)
    pool = [c for c in cand if c[0]["race_id"] != race["race_id"] and len(c[0]["runners"]) >= 8 and 0.05 <= c[1]["p_win"] <= 0.25]
    if not pool:
        pool = [c for c in cand if c[0]["race_id"] != race["race_id"] and len(c[0]["runners"]) >= 5 and c[1]["p_win"] <= 0.35]
    ew = None
    if pool:
        r2, x2, h2, n2 = max(pool, key=lambda c: c[1]["p_place"])
        ew = pick(r2, x2, h2, n2)
    return nap, ew


def settle(sel, results, kind):
    if sel is None or sel["outcome"] is not None:
        return
    res = results.get(sel["race_id"])
    if not res:
        return
    run = [x for x in res.get("runners", []) if x.get("horse_id") == sel["horse_id"]]
    if not run:
        if sel["horse"] in (res.get("non_runners") or ""):
            sel["outcome"] = "void"
        return
    pos = str(run[0].get("position", "")).strip()
    pos = int(pos) if pos.isdigit() else 0
    sp = num(run[0].get("sp_dec")) or 0
    sel["result"] = {"position": pos, "sp": run[0].get("sp"), "sp_dec": sp}
    if kind == "nap":
        sel["outcome"] = "won" if pos == 1 else "lost"
        sel["points"] = round(sp - 1, 2) if (pos == 1 and sp) else (-1 if pos != 1 else None)
    else:
        a, b = sel["fraction"].split("/")
        frac = int(a) / int(b)
        if pos == 1:
            sel["outcome"] = "won"
        elif 1 <= pos <= sel["places"]:
            sel["outcome"] = "placed"
        else:
            sel["outcome"] = "lost"
        if sp:
            win_ret = sp if pos == 1 else 0
            place_ret = (1 + (sp - 1) * frac) if 1 <= pos <= sel["places"] else 0
            sel["points"] = round(win_ret + place_ret - 2, 2)


def main():
    print("racing version 1")
    if not USER or not PASSWORD:
        print("no racing credentials set")
        (OUT / "racing.json").write_text(json.dumps({"updated": NOW.strftime("%Y-%m-%d %H:%M"), "note": "Racing data is not connected yet."}))
        return
    hf = OUT / "racing_history.json"
    hist = json.loads(hf.read_text()) if hf.exists() else {"days": []}
    today = NOW.date().isoformat()
    day = next((d for d in hist["days"] if d["date"] == today), None)

    summary, note = [], None
    try:
        cards = api("/v1/racecards/free", day="today")["racecards"]
        races = []
        for r in cards:
            if r.get("region") not in ("GB", "IRE") or r.get("date") != today or not r.get("off_dt") or r.get("is_abandoned"):
                continue
            if len(r["runners"]) < 5:
                continue
            r["off_dt"] = dt.datetime.fromisoformat(r["off_dt"]).astimezone(LON).isoformat(timespec="minutes")
            races.append(r)
        races.sort(key=lambda r: r["off_dt"])
        print("races today (GB and Ireland, 5+ runners):", len(races))
        for r in races:
            o, _, _ = score_race(r)
            top = sorted(o, key=lambda x: -x["p_win"])[:3]
            summary.append({"course": r["course"], "off": r["off_dt"], "name": r["race_name"], "going": r.get("going"), "runners": len(r["runners"]),
                            "top": [{"horse": x["horse"], "form": x["form"], "p_win": x["p_win"]} for x in top]})
        if day is None or not day["locked"]:
            future = [r for r in races if dt.datetime.fromisoformat(r["off_dt"]) > NOW]
            nap, ew = choose(future)
            if nap:
                if day is None:
                    day = {"date": today, "locked": False, "nap": None, "ew": None}
                    hist["days"].append(day)
                day["nap"], day["ew"] = nap, ew
        if day and not day["locked"]:
            firsts = [dt.datetime.fromisoformat(s["off"]) for s in (day["nap"], day["ew"]) if s]
            if firsts and min(firsts) <= NOW:
                day["locked"] = True
    except Exception as e:
        note = "Could not load today's racecards: " + str(e)[:140]
        print("racecards failed:", e)

    # Results (free plan only keeps today's results, so this runs several times each evening)
    pending = [d for d in hist["days"] if d["date"] == today and any(s and s["outcome"] is None for s in (d["nap"], d["ew"]))]
    if pending:
        results = {}
        for path in ("/v1/results/today/free", "/v1/results/today"):
            try:
                j = api(path)
                results = {x["race_id"]: x for x in j.get("results", [])}
                print("results from", path, ":", len(results), "races")
                break
            except Exception as e:
                print("results failed:", e)
        for d in pending:
            settle(d["nap"], results, "nap")
            settle(d["ew"], results, "ew")
    for d in hist["days"]:
        if d["date"] < today:
            d["locked"] = True
            for s in (d["nap"], d["ew"]):
                if s and s["outcome"] is None:
                    s["outcome"] = "unknown"
    hist["days"] = hist["days"][-90:]
    hist["updated"] = NOW.strftime("%Y-%m-%d %H:%M")
    hf.write_text(json.dumps(hist))
    day = next((d for d in hist["days"] if d["date"] == today), None)
    (OUT / "racing.json").write_text(json.dumps({"updated": NOW.strftime("%Y-%m-%d %H:%M"), "date": today, "note": note,
                                                 "nap": day["nap"] if day else None, "ew": day["ew"] if day else None,
                                                 "locked": bool(day and day["locked"]), "races": summary}))
    print("picks:", (day["nap"]["horse"] if day and day["nap"] else None), "|", (day["ew"]["horse"] if day and day["ew"] else None))


main()
