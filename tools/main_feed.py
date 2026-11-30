#!/usr/bin/env python3
"""Main-feed posts (followers see these, NOT trials) through the cloud poster (ig_post_queue, trial=false).
Aleko 18 Nov: talking reels go to the MAIN feed at 3pm New York, one a day. Only queue what he approved.
  python3 tools/main_feed.py add <file.mp4> <name> <YYYY-MM-DD HH:MM | now> [--hold]
      caption/comment come from posts/main_captions.json[name]
  python3 tools/main_feed.py approve <name>      # flip a held post to approved
  python3 tools/main_feed.py status
"""
import json, os, subprocess, sys, urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).parent))
from ig_post import supa, BUCKET

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York")
U, KEY = supa(); H = {"apikey": KEY, "Authorization": "Bearer " + KEY}


def rest(method, path, body=None):
    req = urllib.request.Request(f"{U}/rest/v1/{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=dict(H, **{"Content-Type": "application/json", "Prefer": "return=representation"}))
    return json.load(urllib.request.urlopen(req))


def upload(src, name):
    small = Path("/tmp") / f"main_{name}_{os.getpid()}_upload.mp4"
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout)
    kb = int(min(7000, 40e6 * 8 / dur / 1000 - 200))  # stay under the bucket's 50MB limit
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-b:v", f"{kb}k", "-preset", "veryfast",
                    "-maxrate", f"{int(kb*1.3)}k", "-bufsize", f"{kb*2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(small)], check=True)
    assert small.stat().st_size < 48e6, f"upload too big: {small.stat().st_size/1e6:.0f}MB"
    obj = f"main_{name}_{datetime.now():%Y%m%d%H%M%S}.mp4"
    urllib.request.urlopen(urllib.request.Request(f"{U}/storage/v1/object/{BUCKET}/{obj}", method="POST", data=small.read_bytes(),
                                                  headers=dict(H, **{"Content-Type": "video/mp4", "x-upsert": "true"})), timeout=600)
    small.unlink()
    return obj


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "status":
        for r in rest("GET", "ig_post_queue?trial=eq.false&select=id,slot_at,variant,status,permalink,error&order=slot_at"):
            t = datetime.fromisoformat(r["slot_at"]).astimezone(TZ)
            print(f"{r['id']:4} {t:%a %b %d %I:%M%p}  {r['status']:10} {r['variant']}  {r['permalink'] or ''} {r['error'] or ''}")
    elif cmd == "approve":
        print(rest("PATCH", f"ig_post_queue?trial=eq.false&variant=eq.main_{sys.argv[2]}&status=eq.held", {"status": "approved"}))
    elif cmd == "add":
        src, name, when = sys.argv[2], sys.argv[3], sys.argv[4]
        import qc_sign  # Aleko 23 Nov: hard QC gate
        if not qc_sign.signed(Path(src).expanduser()): sys.exit("REFUSED: no QC sign-off for this exact file (tools/qc_sign.py)")
        # Aleko 24 Nov HARD: "push the trial to main" = tap share-to-profile on the TRIAL in the Instagram app. NEVER re-upload a
        # posted trial as a new main video. Only with his explicit words "post it as a new video" pass --new-upload-ok.
        _fam = name.split("__")[0].replace("COPY_", "")
        _tr = rest("GET", f"ig_post_queue?trial=eq.true&status=eq.posted&family=eq.{_fam}&select=permalink")
        if _tr and "--new-upload-ok" not in sys.argv:
            sys.exit(f"REFUSED: {_fam} already posted as a trial ({_tr[0]['permalink']}). To push it to main, Aleko taps share-to-profile on that trial in the app. Tell him that; don't upload a new copy.")
        cap = json.load(open(ROOT / "posts" / "main_captions.json"))[name]
        slot = datetime.now(TZ) - timedelta(minutes=1) if when == "now" else datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        # Aleko 20 Nov: at least 4h between main-page posts (he said 3-4h; 4h is the safe floor)
        MIN_GAP = timedelta(hours=4)
        for o in rest("GET", "ig_post_queue?trial=eq.false&status=in.(approved,held,posted,posting)&select=slot_at,variant"):
            if abs(datetime.fromisoformat(o["slot_at"]).astimezone(TZ) - slot) < MIN_GAP and "--force-gap" not in sys.argv:
                raise SystemExit(f"REFUSED: {o['variant']} is within 4h of {slot:%a %I:%M%p}. Main posts need 4h+ gap.")
        obj = upload(src, name)
        r = rest("POST", "ig_post_queue", {"slot_at": slot.isoformat(), "storage_path": obj, "family": "main_" + name, "variant": "main_" + name,
                                           "caption": cap["caption"], "comment": cap.get("comment"), "trial": False,
                                           "status": "held" if "--hold" in sys.argv else "approved"})
        print(f"queued MAIN {name} for {slot:%a %b %d %I:%M%p} id {r[0]['id']} status {r[0]['status']}")
