#!/usr/bin/env python3
"""clip_variety.py specs/<id>.json [...]  -> flags b-roll that looks too alike (Aleko 21 Nov, rules 100-101).
For every clip segment it grabs the middle frame, then compares each segment with the previous one
(colour histogram + coarse layout). Pairs scoring >= SIM are "too similar". Also counts the pull-up-bar
swing clips (IMG_6658/6753/6754), which Aleko wants used sparingly (max 1 per reel).
Exit 1 if anything fails. Used by hard_rules.enforce() when VARIETY=1 and by the batch fixers."""
import json, subprocess, sys, io
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
SIM = 0.70          # consecutive-pair limit
BAR = {"IMG_6658.mov", "IMG_6658.MOV", "IMG_6753.MOV", "IMG_6754.MOV"}


def frame(clip, t):
    import render as R
    p, _ = R.clip_path(clip)
    out = subprocess.run(["ffmpeg", "-v", "0", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1",
                          "-vf", "scale=72:128", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    return Image.open(io.BytesIO(out)).convert("RGB") if out else None


def sim(a, b):
    ha = np.asarray(a.convert("HSV")).reshape(-1, 3); hb = np.asarray(b.convert("HSV")).reshape(-1, 3)
    h1, _ = np.histogramdd(ha, bins=(12, 4, 4), range=((0, 256),) * 3)
    h2, _ = np.histogramdd(hb, bins=(12, 4, 4), range=((0, 256),) * 3)
    h1 = h1.ravel() / h1.sum(); h2 = h2.ravel() / h2.sum()
    hist = np.minimum(h1, h2).sum()                                  # 1 = identical colours
    g1 = np.asarray(a.convert("L").resize((9, 16)), float).ravel(); g2 = np.asarray(b.convert("L").resize((9, 16)), float).ravel()
    lay = np.corrcoef(g1, g2)[0, 1] if g1.std() and g2.std() else 0  # 1 = same layout
    return 0.6 * hist + 0.4 * max(lay, 0)


def check(spec_path, quiet=False):
    s = spec_path if isinstance(spec_path, dict) else json.load(open(spec_path)); segs = s.get("segs") or s.get("slides") or []
    vids = [(i, g) for i, g in enumerate(segs) if g.get("clip")]
    # Aleko 24 Nov ("just use one clip of me walking instead of a billion"): consecutive segs that CONTINUE the same clip
    # (next start = previous start + previous dur) are one continuous shot, not repeats. Compare shots, not text beats.
    _cont = lambda a, b: a.get("clip") == b.get("clip") and abs(float(b.get("start", 0) or 0) - float(a.get("start", 0) or 0) - float(a.get("dur", 0) or 0)) < 0.35
    vids = [(i, g) for k, (i, g) in enumerate(vids) if not (k and vids[k - 1][0] == i - 1 and _cont(vids[k - 1][1], g))]
    frames = [(i, g["clip"], frame(g["clip"], g.get("start", 0) + g.get("dur", 2) / 2)) for i, g in vids]
    bad = []
    for (i1, c1, f1), (i2, c2, f2) in zip(frames, frames[1:]):
        if f1 is None or f2 is None or i2 == len(segs) - 1 or not (c1.upper().startswith('IMG_') and c2.upper().startswith('IMG_')): continue   # outro is exempt (unique sun outro rule)
        v = sim(f1, f2)
        if v >= SIM: bad.append(f"seg {i1}->{i2} {c1} vs {c2} look alike ({v:.2f})")
    import re
    if "ground" in (s.get("topic", "") + s.get("id", "")).lower(): return [b for b in bad if "pull-up" in b]  # Aleko: grounding reels can repeat the lawn look
    num = lambda c: int(m.group(1)) if (m := re.match(r"IMG_(\d+)", c)) else None
    body = [(i, c) for i, c, _ in frames if i not in (0, len(segs) - 1)]
    for k, (i1, c1, _f) in enumerate(frames[:-1]):
        i2, c2 = frames[k + 1][0], frames[k + 1][1]
        if i2 == len(segs) - 1: continue
        a, b = num(c1), num(c2)
        if a and b and abs(a - b) <= 5: bad.append(f"seg {i1}->{i2} {c1} vs {c2} back-to-back shots from the same filming session")
    for x in range(len(body)):
        for y in range(x + 2, len(body)):
            a, b = num(body[x][1]), num(body[y][1])
            if a and b and abs(a - b) <= 1: bad.append(f"seg {body[x][0]} & {body[y][0]} {body[x][1]}/{body[y][1]} = same session twice")
    try:
        _C = {x["file"]: x for x in json.load(open(ROOT / "clips" / "clips.json"))}
        for _i, _c, _ in frames:
            if str(_C.get(_c, {}).get("folder", "")).startswith("_rej"): bad.append(f"seg {_i}: {_c} is BANNED/rejected (clips.json folder _rejected)")
    except Exception: pass
    bars = [c for _, c, _ in frames if c in BAR]
    if len(bars) > 1: bad.append(f"pull-up-bar swing used {len(bars)}x (max 1)")
    _topic = (json.dumps(s.get("topic", "")) + s.get("id", "") + " ".join(str(g.get("title", "")) for g in segs)).lower()
    if bars and not any(w in _topic for w in ("pull-up", "pullup", "pull up", "hang", "grip", "bar ", "strength", "lift")):
        bad.append(f"pull-up-bar swing clip ({bars[0]}) only allowed when the reel is about hanging/pull-ups/strength (Aleko 22 Nov)")
    if not quiet:
        print(s.get("id", spec_path), "OK" if not bad else "FAIL"); [print("  ", b) for b in bad]
    return bad


if __name__ == "__main__":
    fails = sum(bool(check(p)) for p in sys.argv[1:])
    sys.exit(1 if fails else 0)
