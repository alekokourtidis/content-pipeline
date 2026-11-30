#!/usr/bin/env python3
"""Guard against Instagram seeing two of our reels as near-duplicates.
fingerprint = one 64-bit perceptual hash per second of video (+ which song).
  python3 tools/similarity.py A.mp4 B.mp4       # how alike two videos are (0..1)
Used by queue_upload.py: a reel is blocked if it looks >= MAX_SIM like anything posted/queued
in the last WINDOW_DAYS, or reuses the song of either of the last 2 queued posts.
"""
import json, subprocess, sys
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "posts" / "fingerprints.json"
MAX_SIM = 0.45; WINDOW_DAYS = 10


def fingerprint(mp4):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(mp4), "-vf", "fps=1,scale=9:8,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 8, 9).astype(int)
    bits = (a[:, :, 1:] > a[:, :, :-1]).reshape(len(a), 64)
    return [int("".join("1" if b else "0" for b in row), 2) for row in bits]


def sim(fa, fb, tol=10):
    """share of seconds in the shorter video that have a near-identical second anywhere in the other"""
    if not fa or not fb: return 0.0
    if len(fa) > len(fb): fa, fb = fb, fa
    B = np.array(fb, dtype=np.uint64)
    hits = 0
    for h in fa:
        x = np.bitwise_xor(B, np.uint64(h))
        d = np.array([bin(int(v)).count("1") for v in x])
        hits += d.min() <= tol
    return hits / len(fa)


def load(): return json.load(open(DB)) if DB.exists() else []


if __name__ == "__main__":
    a, b = fingerprint(sys.argv[1]), fingerprint(sys.argv[2])
    print(f"{sim(a, b):.2f}")
