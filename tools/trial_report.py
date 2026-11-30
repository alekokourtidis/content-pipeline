#!/usr/bin/env python3
"""How are the trials doing + which ones are outliers worth doubling down on.
  python3 tools/trial_report.py          # table + writes posts/outliers.json
Outlier (trial reels only reach non-followers, so views = how hard IG pushed it):
  views at least 2.5x the median of our trials (needs 5+ trials, else 3,000+ views), OR
  saves+shares per 1k views at least 2x the median (people valued it), OR
  average watch time at least 1.5x the median share of the reel watched.
Judged only after 36 hours, when IG has mostly finished testing it.
20 Nov upgrade (Aleko: "monitor my page ... if something suddenly starts doing well you make a variant"):
  FAST START: 4h+ old and already 2x the median views -> flag early (don't wait 36h)
  FOLLOWS (posts/follows_per_reel.json, read daily from IG insights; his app numbers win): 5+ follows, or 2+ per 1k views with 1k+ views
  SHARES: shares per 1k views at least 2x the median (best predictor of follows on his account, rho +0.35)
  Watch time alone no longer flags (weakest predictor). Main-feed posts count too (variants go to trials).
"""
import json, statistics, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from queue_upload import rest, ROOT

rows = rest("GET", "ig_post_queue?select=id,variant,family,posted_at,permalink,metrics&status=eq.posted&order=posted_at")
now = datetime.now(timezone.utc)
done = []
for r in rows:
    m = r.get("metrics") or {}
    if not m: continue
    age = (now - datetime.fromisoformat(__import__("re").sub(r"\.(\d+)",lambda m:"."+m.group(1).ljust(6,"0")[:6],r["posted_at"]))).total_seconds() / 3600
    spec = ROOT / "specs" / f"{r['variant']}.json"
    dur = (sum(s.get("dur",3) for s in json.load(open(spec)).get("slides",[])) if spec.exists() else 0) or 30
    r.update(age=age, views=m.get("views", 0), val=1000 * (m.get("saved", 0) + m.get("shares", 0)) / max(m.get("views", 1), 1),
             watch=(m.get("ig_reels_avg_watch_time", 0) / 1000) / dur)
    done.append(r)
try: FOL = json.load(open(ROOT / "posts" / "follows_per_reel.json"))
except Exception: FOL = {}
for r in done:
    m = r.get("metrics") or {}; r["sh1k"] = 1000 * m.get("shares", 0) / max(r["views"], 1)
    f = FOL.get(r["variant"], {}); r["follows"] = f.get("follows"); r["f1k"] = f.get("f_per_1k")
mature = [r for r in done if r["age"] >= 36]
med = lambda k: statistics.median([r[k] for r in mature]) if len(mature) >= 5 else None
mv, mval, mw, msh = med("views"), med("val"), med("watch"), med("sh1k")
out = []
print(f"{'variant':34} {'age':>5} {'views':>7} {'sv+sh/1k':>8} {'watch%':>6}  flag")
for r in done:
    why = []
    if r["age"] >= 4 and r["age"] < 36 and mv and r["views"] >= 2 * mv: why.append("fast start")
    if r["age"] >= 36:
        if (mv and r["views"] >= 2.5 * mv) or (not mv and r["views"] >= 3000): why.append("views")
        if mval and r["val"] >= 2 * mval and r["views"] >= 500: why.append("saves+shares")
    if (r["follows"] or 0) >= 5 or ((r["f1k"] or 0) >= 2 and r["views"] >= 1000): why.append(f"follows ({r['follows']})")
    if msh and r["age"] >= 12 and r["sh1k"] >= 2 * msh and r["views"] >= 1000: why.append("shares")
    print(f"{r['variant']:34} {r['age']:5.0f}h {r['views']:7} {r['val']:8.1f} {r['watch']:6.0%}  {'OUTLIER: ' + ', '.join(why) if why else ''}")
    if why: out.append({"variant": r["variant"], "family": r["family"], "why": why, "views": r["views"], "follows": r["follows"], "age_h": round(r["age"]), "permalink": r["permalink"]})
# Aleko 20 Nov: "total follower number per reel is more important than per 1000 ... but balance them" + "if i tell you i really like a reel you should prioritize that"
LIKED = {l.split()[0] for l in open(ROOT / "posts" / "aleko_liked.txt") if l.strip() and not l.startswith("#")} if (ROOT / "posts" / "aleko_liked.txt").exists() else set()
for r in done:
    if r["family"] in LIKED or r["variant"].split("__")[0] in LIKED:
        if not any(o["variant"] == r["variant"] for o in out):
            out.append({"variant": r["variant"], "family": r["family"], "why": [], "views": r["views"], "follows": r["follows"], "age_h": round(r["age"]), "permalink": r["permalink"]})
        next(o for o in out if o["variant"] == r["variant"])["why"].append("Aleko liked it")
for o in out:
    f = o["follows"] or 0; rate = 1000 * f / max(o["views"], 1)
    o["score"] = round(f * (1 + min(rate, 4) / 4) + (8 if "Aleko liked it" in o["why"] else 0) + o["views"] / 5000, 1)  # total follows first, rate as a booster
out.sort(key=lambda o: -o["score"])
json.dump({"generated": now.isoformat(), "median_views": mv, "outliers": out}, open(ROOT / "posts" / "outliers.json", "w"), indent=1)
print(f"\n{len(out)} outlier(s); baseline median views: {mv or 'not enough trials yet (need 5 mature)'}")
