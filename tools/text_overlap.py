#!/usr/bin/env python3
"""Aleko 18 Nov: "say the exact same idea but change some words so the text isnt an identical copy" + "move the clips around more".
Checks a variant against EVERY sibling spec in its family (original, posted, other variants):
  - text: each on-screen line (titles, bullets, list labels, sub) must have difflib ratio < 0.75 vs every sibling line
          ("Follow for more..." CTA lines and study citations are exempt)
  - clips: no body slide may use the same clip at (about) the same start as the same slide index in a sibling
  python3 tools/text_overlap.py r019_swiss_no_cavities__v2 [...]     -> prints offending lines, exit 1 if any
  python3 tools/text_overlap.py --pending                            -> checks every approved queued variant"""
import json, glob, sys, difflib, subprocess, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
LIM = 0.75

def fams():
    f = collections.defaultdict(dict)
    for p in glob.glob(str(ROOT / "specs" / "r0*.json")):
        try: s = json.load(open(p))
        except Exception: continue
        if isinstance(s, dict) and "slides" in s and "hooks" not in s["id"]: f[s["id"].split("__")[0]][s["id"]] = s
    return f

def lines(s):
    out = []
    for sl in s["slides"]:
        for t in [sl.get("title")] + list(sl.get("bullets") or []):
            if t and not t.lower().startswith("follow") and "follow for" not in t.lower(): out.append(t)
    return out

def check(v, F):
    fam = v.split("__")[0]; bad = []
    if v not in F[fam]: return []  # list reels built by stock_list (r021) have no slides spec
    me = F[fam][v]
    sib = {k: o for k, o in F[fam].items() if k != v}
    for t in lines(me):
        for k, o in sib.items():
            for u in lines(o):
                r = difflib.SequenceMatcher(None, t.lower(), u.lower()).ratio()
                if r >= LIM: bad.append(f"TEXT {r:.2f} vs {k}: {t!r}  ~  {u!r}"); break
            else: continue
            break
    for i, sl in enumerate(me["slides"][1:-1], 1):
        for k, o in sib.items():
            if i < len(o["slides"]) and (o["slides"][i].get("clip") or o["slides"][i].get("frame") or o["slides"][i].get("photo")) == (sl.get("clip") or sl.get("frame") or sl.get("photo")) and abs(o["slides"][i].get("start", 0) - sl.get("start", 0)) < 1.0:
                bad.append(f"CLIP slide {i} {sl.get('clip')}@{sl.get('start')} same as {k}"); break
    return bad

if __name__ == "__main__":
    F = fams(); vs = sys.argv[1:]
    if vs == ["--pending"]:
        st = subprocess.run(["python3", str(ROOT / "tools/queue_upload.py"), "--status"], capture_output=True, text=True).stdout
        vs = [l.split()[6] for l in st.splitlines() if " approved " in l and "__" in l.split()[6]]
    n = 0
    for v in vs:
        b = check(v, F)
        if b: n += 1; print(f"== {v}: {len(b)} problems"); [print("   ", x) for x in b[:40]]
    print(f"{n}/{len(vs)} variants need work"); sys.exit(1 if n else 0)
