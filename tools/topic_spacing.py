#!/usr/bin/env python3
"""Lists queued trials where two different families of the SAME TOPIC post on the same day (Aleko 18 Nov: spacing),
and (--fix) swaps slot_at between pending rows until none are left, keeping every queue guard valid:
  same family never twice a day, no song equal to either of the 2 posts before it, no visual look-alike (>=45%) within 10 days,
  r040 original posts before its own variants.   --dry shows the plan only.
   python3 tools/topic_spacing.py [--fix [--dry]]"""
import sys, json, os, collections
from datetime import datetime
ARGS = sys.argv[1:]; sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(__file__))
import queue_upload as Q
SIM = Q.SIM
TOPICS = {"sun": ["r013", "r014", "r042", "r044", "r055", "r057"], "dairy": ["r017", "r047", "r048", "r049"],
          "barefoot": ["r050", "r053", "r054"], "honey": ["r002b", "r004", "r041"]}
T = {f: t for t, fs in TOPICS.items() for f in fs}
def topic(v): return T.get(v.split("_")[0])
def day(s): return datetime.fromisoformat(s).astimezone(Q.TZ).date().isoformat()
def load():
    rows = Q.rest("GET", "ig_post_queue?select=id,variant,slot_at,status&trial=eq.true&status=in.(approved,held,posted)&order=slot_at")
    for r in rows:
        try: r["song"] = os.path.basename(json.load(open(Q.ROOT / "specs" / f"{r['variant']}.json")).get("music") or "")
        except Exception: r["song"] = ""
        r["day"] = day(r["slot_at"]); r["fam"] = r["variant"].split("__")[0]
    return rows
def pairs(rows):
    by = collections.defaultdict(list)
    for r in rows:
        if r["status"] != "posted" and topic(r["variant"]): by[(r["day"], topic(r["variant"]))].append(r)
    return sorted((d, t, [r["variant"] for r in rs]) for (d, t), rs in by.items() if len({r["fam"] for r in rs}) > 1)
def cost(rows):
    """hard violations weigh 100, same-day same-topic pairs weigh 1 per extra row"""
    rs = sorted(rows, key=lambda r: r["slot_at"]); c = 0
    for i, r in enumerate(rs):
        if r["status"] == "posted": continue
        if r["song"] and any(rs[j]["song"] == r["song"] for j in (i - 1, i - 2) if j >= 0): c += 100
    seen = set()
    for r in rs:
        if r["status"] == "posted": continue
        k = (r["day"], r["fam"]); c += 100 if k in seen else 0; seen.add(k)
    o = next((r for r in rs if r["variant"] == "r040_hippocrates_fermented"), None)
    if o: c += 100 * sum(1 for r in rs if r["variant"].startswith("r040_hippocrates_fermented__") and r["status"] != "posted" and r["slot_at"] < o["slot_at"])
    by = collections.defaultdict(list)
    for r in rs:
        if r["status"] != "posted" and topic(r["variant"]): by[(r["day"], topic(r["variant"]))].append(r)
    for rr in by.values():
        c += max(0, len(rr) - 1) if len({x["fam"] for x in rr}) > 1 else 0
    return c
def swap(a, b):
    a["slot_at"], b["slot_at"] = b["slot_at"], a["slot_at"]; a["day"], b["day"] = day(a["slot_at"]), day(b["slot_at"])
_fp = {}
def sim_ok(r, rows):
    """no >=45% look-alike within 10 days of r's slot (checked lazily: fingerprints are slow)"""
    if r["variant"] not in _fp: _fp[r["variant"]] = next((d["fp"] for d in SIM.load() if d["variant"] == r["variant"]), None)
    me = datetime.fromisoformat(r["slot_at"])
    for o in rows:
        if o is r or abs((datetime.fromisoformat(o["slot_at"]) - me).total_seconds()) >= SIM.WINDOW_DAYS * 86400: continue
        if o["variant"] not in _fp: _fp[o["variant"]] = next((d["fp"] for d in SIM.load() if d["variant"] == o["variant"]), None)
        if _fp[r["variant"]] and _fp[o["variant"]] and SIM.sim(_fp[r["variant"]], _fp[o["variant"]]) >= SIM.MAX_SIM: return False
    return True
if __name__ == "__main__":
    rows = load(); P = pairs(rows)
    for p in P: print(*p)
    print(len(P), "same-day same-topic pairs")
    if "--fix" in ARGS:
        import fcntl
        if "--dry" not in ARGS: _L = open(Q.ROOT / "posts" / ".queue.lock", "w"); fcntl.flock(_L, fcntl.LOCK_EX); rows = load()
        orig = {r["id"]: r["slot_at"] for r in rows}
        _MANUAL = set(map(str, __import__("json").load(open(__import__("pathlib").Path(__file__).resolve().parents[1] / "posts" / "manual_slots.json")).keys())) if (__import__("pathlib").Path(__file__).resolve().parents[1] / "posts" / "manual_slots.json").exists() else set()  # Aleko 24 Nov: rows he moved by hand in the calendar (localhost:4850) are never reshuffled
        mov = [r for r in rows if r["status"] != "posted" and datetime.fromisoformat(r["slot_at"]) > datetime.now(Q.TZ) and str(r["id"]) not in _MANUAL]
        swaps = []; c = cost(rows); print("start cost", c)
        for it in range(80):
            best = []
            for i, a in enumerate(mov):
                for b in mov[i + 1:]:
                    if a["day"] == b["day"]: continue
                    swap(a, b); n = cost(rows); swap(a, b)
                    if n < c: best.append((n, abs((datetime.fromisoformat(a["slot_at"]) - datetime.fromisoformat(b["slot_at"])).total_seconds()), a, b))
            if not best: break
            best.sort(key=lambda x: (x[0], x[1]))
            for n, _, a, b in best[:25]:
                swap(a, b)
                if sim_ok(a, rows) and sim_ok(b, rows): swaps.append((a["variant"], b["variant"])); c = n; break
                swap(a, b)
            else: print("no sim-safe swap"); break
            if c == 0: break
        print(len(swaps), "swaps; final cost", c, "; pairs left", len(pairs(rows)))
        for s in swaps: print("  swap", *s)
        if "--dry" in ARGS: sys.exit()
        from pathlib import Path
        prop = Path.home() / "Downloads" / "Reels - review Nov 18" / "Trial reels"
        fpf = Q.ROOT / "posts" / "fingerprints.json"; fps = json.load(open(fpf)); pos = {x["variant"]: x for x in fps}; moved = 0
        for r in rows:
            if r["id"] in orig and orig[r["id"]] != r["slot_at"]:
                Q.rest("PATCH", f"ig_post_queue?id=eq.{r['id']}", {"slot_at": r["slot_at"]}); moved += 1
                s = datetime.fromisoformat(r["slot_at"]).astimezone(Q.TZ)
                if r["variant"] in pos: pos[r["variant"]]["slot"] = s.isoformat()
                for old in prop.glob(f"* {r['variant']}.mp4"): old.rename(prop / f"{s:%m-%d %H%M} {s:%a %-I%p} {r['variant']}.mp4")
        json.dump(fps, open(fpf, "w")); print("written; rows moved", moved)
