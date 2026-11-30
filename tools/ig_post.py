#!/usr/bin/env python3
"""Post approved trial reels to @alekokourtidis through the Instagram API.

  python3 tools/ig_post.py status          # show queue
  python3 tools/ig_post.py next [--dry]    # post the next 'approved' item (what the scheduler runs)

Queue = posts/queue.json, a list of
  {"file": "out/r013_morning_sun__v2/preview.mp4", "caption": "...", "status": "approved", "trial": true}
Only status == "approved" is ever posted. After posting: status "posted", media_id, posted_at.
Music must already be baked into the file (API can't add IG library audio). Trials are MANUAL
graduation (Aleko shares winners himself, or never). Token comes from the same Supabase row the
ig_daily cron refreshes, so it never expires.
"""
import json, os, sys, time, urllib.request, urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "posts" / "queue.json"
LOG = ROOT / "posts" / "ig_post.log"
IG_ID = "17841473874340681"  # @alekokourtidis (aleko-content app, Instagram Login)
API = "https://graph.instagram.com/v23.0"


def log(msg):
    line = f"{datetime.now():%Y-%m-%dT%H:%M:%S}  {msg}"
    print(line); open(LOG, "a").write(line + "\n")


def token():
    env = {}
    for l in open(os.path.expanduser("~/insight-console/.env.local")):
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); env[k.strip()] = v.strip()
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    req = urllib.request.Request(env["SUPABASE_URL"] + "/rest/v1/ig_config?key=eq.access_token&select=value",
                                 headers={"apikey": key, "Authorization": "Bearer " + key})
    return json.load(urllib.request.urlopen(req))[0]["value"]


def supa():
    env = {}
    for l in open(os.path.expanduser("~/insight-console/.env.local")):
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); env[k.strip()] = v.strip()
    return env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"]


BUCKET = "ig-uploads"  # temporary public hosting: IG Login API only takes video_url. File deleted after publish.


def host(path):
    """Shrink to <45MB (IG recompresses anyway), upload to a public bucket, return (url, object_name)."""
    import subprocess
    small = path.with_name(path.stem + "_upload.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-c:v", "libx264", "-crf", "19", "-preset", "slow",
                    "-maxrate", "10M", "-bufsize", "20M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(small)], check=True)
    U, key = supa(); h = {"apikey": key, "Authorization": "Bearer " + key}
    try:
        urllib.request.urlopen(urllib.request.Request(U + "/storage/v1/bucket", method="POST",
            data=json.dumps({"id": BUCKET, "name": BUCKET, "public": True}).encode(), headers=dict(h, **{"Content-Type": "application/json"})))
    except urllib.error.HTTPError:
        pass  # already exists
    name = f"{int(time.time())}_{path.parent.name}.mp4"
    urllib.request.urlopen(urllib.request.Request(f"{U}/storage/v1/object/{BUCKET}/{name}", method="POST",
        data=small.read_bytes(), headers=dict(h, **{"Content-Type": "video/mp4", "x-upsert": "true"})), timeout=600)
    small.unlink()
    return f"{U}/storage/v1/object/public/{BUCKET}/{name}", name


def unhost(name):
    U, key = supa()
    urllib.request.urlopen(urllib.request.Request(f"{U}/storage/v1/object/{BUCKET}/{name}", method="DELETE",
        headers={"apikey": key, "Authorization": "Bearer " + key}))


def call(method, url, data=None, headers=None, body=None):
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        return json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API error {e.code}: {e.read().decode()[:500]}")


def post(item, tok, dry=False):
    path = ROOT / item["file"]
    if not path.exists():
        raise SystemExit(f"missing file {path}")
    params = {"media_type": "REELS", "caption": item.get("caption", ""),
              "share_to_feed": "true", "access_token": tok}
    if item.get("trial", True):
        params["trial_params"] = json.dumps({"graduation_strategy": "MANUAL"})
    if dry:
        log(f"DRY would post {item['file']} trial={item.get('trial', True)}"); return None
    url, obj = host(path)
    params["video_url"] = url
    c = call("POST", f"{API}/{IG_ID}/media", params)
    cid = c["id"]
    for _ in range(60):  # wait for IG to process (up to ~10 min)
        st = call("GET", f"{API}/{cid}?fields=status_code,status&access_token={tok}")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise SystemExit(f"container failed: {st}")
        time.sleep(10)
    else:
        raise SystemExit("container never finished processing")
    pub = call("POST", f"{API}/{IG_ID}/media_publish", {"creation_id": cid, "access_token": tok})
    try:
        unhost(obj)
    except Exception as e:
        log(f"could not delete hosted file {obj}: {e}")
    return pub["id"]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    q = json.load(open(QUEUE)) if QUEUE.exists() else []
    if cmd == "status":
        for i in q:
            print(f"{i['status']:9} {i['file']}  {i.get('posted_at', '')}")
        return
    if cmd == "next":
        dry = "--dry" in sys.argv
        item = next((i for i in q if i["status"] == "approved"), None)
        if not item:
            log("queue empty, nothing approved"); return
        tok = None if dry else token()
        mid = post(item, tok, dry)
        if mid:
            item.update(status="posted", media_id=mid, posted_at=f"{datetime.now():%Y-%m-%d %H:%M}")
            json.dump(q, open(QUEUE, "w"), indent=1)
            log(f"POSTED {item['file']} -> {mid}")
            if item.get("comment"):  # API can comment but cannot pin; pin it in the app
                time.sleep(5)
                try:
                    c = call("POST", f"{API}/{mid}/comments", {"message": item["comment"], "access_token": tok})
                    item["comment_id"] = c.get("id"); log(f"COMMENTED {c}")
                except SystemExit as e:
                    log(f"comment failed: {e}")
                json.dump(q, open(QUEUE, "w"), indent=1)


if __name__ == "__main__":
    main()
