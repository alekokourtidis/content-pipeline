"""Suggest the steadiest, sharpest window of a clip (skips camera-setup / reach / whip-pan frames).
usage: python3 tools/autotrim.py IMG_1234.MOV [window_seconds]"""
import sys, subprocess, numpy as np, os
sys.path.insert(0, os.path.dirname(__file__))
from render import clip_path
name = sys.argv[1]; L = float(sys.argv[2]) if len(sys.argv) > 2 else 2.5
p, c = clip_path(name); FPS = 6; w, h = 72, 128
raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(p), "-vf", f"fps={FPS},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
lap = np.array([np.var(f[1:-1, 1:-1] * 4 - f[:-2, 1:-1] - f[2:, 1:-1] - f[1:-1, :-2] - f[1:-1, 2:]) for f in fr])
diff = np.r_[0, np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))]
sharp = lap / (np.median(lap) + 1e-6); shake = diff / (np.median(diff) + 1e-6)
bad = (sharp < 0.55) | (shake > 2.5)          # blurry or whip/jolt
n = int(L * FPS); best = None
for i in range(0, max(1, len(fr) - n + 1)):
    seg = slice(i, i + n); score = sharp[seg].mean() - 0.5 * shake[seg].mean() - 3 * bad[seg].mean()
    if best is None or score > best[0]: best = (score, i)
print(f"{name}: {len(fr)/FPS:.1f}s  bad frames at: {[round(i/FPS,1) for i in np.where(bad)[0]]}")
print(f"suggest start={best[1]/FPS:.2f} dur={L}")
