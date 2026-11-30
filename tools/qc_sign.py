#!/usr/bin/env python3
"""QC GATE (Aleko 23 Nov: "why am I having to repeat myself"). Nothing gets queued (trial or main) unless REEL BOSS has
looked at it frame by frame against autopilot/QC_CHECKLIST.md and signed THIS exact file (sha1). Re-rendering = new sha1 =
needs a new sign-off.
  python3 tools/qc_sign.py sheet <video>          -> writes a contact sheet (hook 0.3/1.2/2.2s + every ~2.5s) and prints its path
  python3 tools/qc_sign.py sign <video> "<note>"  -> records the sign-off (only after reading the sheet)
  python3 tools/qc_sign.py check <video>          -> exit 0 if signed
"""
import hashlib, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "autopilot" / "qc_signed.json"


def sha(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def signed(p):
    try: return sha(p) in json.load(open(REG))
    except Exception: return False


if __name__ == "__main__":
    cmd, vid = sys.argv[1], Path(sys.argv[2]).expanduser()
    if cmd == "check": sys.exit(0 if signed(vid) else 1)
    if cmd == "sheet":
        du = float(subprocess.run(["ffprobe", "-v", "0", "-show_entries", "format=duration", "-of", "csv=p=0", str(vid)], capture_output=True, text=True).stdout or 0)
        ts = [0.3, 1.2, 2.2] + [round(x, 2) for x in [2.8 + i * 2.5 for i in range(40)] if x < du - 0.3] + [max(0, du - 0.5)]
        _n = vid.parent.name if vid.stem in ("preview", "post") else vid.stem
        d = Path("/tmp") / ("qc_" + _n); d.mkdir(exist_ok=True)
        for i, t in enumerate(ts):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "0", "-y", "-ss", str(t), "-i", str(vid), "-frames:v", "1", "-vf", "scale=160:-2", str(d / f"{i:03d}.png")])
        out = d / "sheet.png"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "0", "-y", "-pattern_type", "glob", "-i", str(d / "0*.png"), "-vf", f"tile={min(len(ts),10)}x{(len(ts)+9)//10}", str(out)])
        print(out)
    if cmd == "sign":
        reg = json.load(open(REG)) if REG.exists() else {}
        reg[sha(vid)] = {"file": str(vid), "note": sys.argv[3] if len(sys.argv) > 3 else "", "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
        json.dump(reg, open(REG, "w"), indent=1); print("signed", vid.name)
