#!/usr/bin/env python3
"""TikTok posting via Upload-Post (Aleko 26 Nov: "lets get tiktok posting today too").
Plan (decided 25 Nov): Upload-Post paid API, PERSONAL TikTok account, 5 posts/day, baked-in songs kept,
backlog = reels that already posted on IG, best one per family first (by IG views), never two of a family per day.
IG/YouTube posting is untouched; this is add-on only.

  python3 tools/tiktok_post.py plan [N]        # dry run: show the next N picks + slot times (default 10)
  python3 tools/tiktok_post.py schedule [N]    # upload + schedule the next N (needs key, Aleko's go)
  python3 tools/tiktok_post.py status          # check scheduled jobs

Key: ~/.uploadpost_key (one line, never committed / never in memory). Profile user: ~/.uploadpost_user (default "aleko").
Log: posts/tiktok_log.jsonl (one line per scheduled post; anything there is never re-posted).
"""
import json, sys, re, urllib.request, subprocess, uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from calendar_page import sql  # noqa: E402

TZ = ZoneInfo("America/New_York")
SLOTS = [9, 12, 15, 18, 21]          # 5/day, ET
PER_DAY = 5
LOG = ROOT / "posts" / "tiktok_log.jsonl"
API = "https://api.upload-post.com/api"
KEYF, USERF = Path.home() / ".uploadpost_key", Path.home() / ".uploadpost_user"


def fam(v):
    v = re.sub(r"^main_", "", v)
    v = re.sub(r"^(AI_|MINE_|COPY_|PREP_|YOU_|TRIAL_)+", "", v).split("__")[0]
    return re.sub(r"^r\d+_", "", v)  # main_pharma_cant_patent == r903_pharma_cant_patent


def done():
    if not LOG.exists(): return set(), []
    rows = [json.loads(l) for l in open(LOG) if l.strip()]
    return {r["variant"] for r in rows}, rows


def local_file(variant):
    v = variant.removeprefix("main_")
    p = ROOT / "out" / v / "preview.mp4"
    if p.exists(): return p
    mp = Path.home() / "Downloads" / "Main page"
    for d in ("3 Posted", "7 Already posted (trial)", "2 Approved", "1 To approve", "5 Hold (post 2+ weeks later)"):
        for q in (mp / d).glob(f"*{v}.mp4"): return q
    for q in (Path.home() / "Downloads" / "Reels - review Nov 18").rglob(f"*{v}.mp4"): return q
    return None


def candidates():
    posted, _ = done()
    rows = sql("select variant,family,trial,caption,metrics from ig_post_queue where status='posted' and posted_at is not null")
    best = {}
    for r in rows:
        if r["variant"] in posted or not local_file(r["variant"]): continue  # best variant that we still have a file for
        views = (r.get("metrics") or {}).get("views") or 0
        f = fam(r["variant"])
        if f not in best or views > best[f]["views"]:
            best[f] = {**r, "views": views, "fam": f}
    # families already on TikTok go to the back
    _, log = done(); used = {fam(x["variant"]) for x in log}
    out = sorted(best.values(), key=lambda r: (r["fam"] in used, -r["views"]))
    return [r for r in out if local_file(r["variant"])]


def next_slots(n):
    _, log = done()
    taken = {x["slot"] for x in log}
    t0 = datetime.now(TZ) + timedelta(minutes=30); d = t0.date(); out = []
    while len(out) < n:
        for h in SLOTS:
            t = datetime(d.year, d.month, d.day, h, tzinfo=TZ)
            if t > t0 and t.isoformat() not in taken and len(out) < n: out.append(t)
        d += timedelta(days=1)
    return out


def plan(n):
    picks, day_fams = [], {}
    cands = candidates()
    for t in next_slots(n * 3):
        if len(picks) >= n: break
        for c in cands:
            if c in [p[1] for p in picks]: continue
            if c["fam"] in day_fams.get(t.date(), set()): continue
            picks.append((t, c)); day_fams.setdefault(t.date(), set()).add(c["fam"]); break
    return picks


def caption(c):
    cap = (c.get("caption") or "").strip()
    return cap[:2150]


def upload(t, c):
    key = KEYF.read_text().strip(); user = USERF.read_text().strip() if USERF.exists() else "aleko"
    f = local_file(c["variant"])
    cmd = ["curl", "-sS", "-X", "POST", f"{API}/upload", "-H", f"Authorization: Apikey {key}",
           "-H", f"Idempotency-Key: tt-{c['variant']}",
           "--form-string", f"user={user}", "--form-string", "platform[]=tiktok",
           "-F", f"video=@{f}", "--form-string", f"tiktok_title={caption(c)}",
           "--form-string", f"scheduled_date={t.astimezone(ZoneInfo('UTC')).strftime('%Y-%m-%dT%H:%M:%SZ')}",
           "--form-string", "privacy_level=PUBLIC_TO_EVERYONE"]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    try: j = json.loads(res.stdout)
    except Exception: j = {"raw": res.stdout[:500], "err": res.stderr[:300]}
    return j


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    if cmd == "plan":
        for t, c in plan(n):
            print(f"{t:%a %b %d %I:%M%p}  {c['views']:>7} views  {c['variant']}")
    elif cmd == "schedule":
        if not KEYF.exists(): sys.exit("no ~/.uploadpost_key yet")
        for t, c in plan(n):
            j = upload(t, c)
            ok = bool(j.get("job_id") or j.get("success"))
            print(("OK  " if ok else "ERR ") + f"{t:%a %d %H:%M} {c['variant']} {json.dumps(j)[:200]}")
            if ok:
                with open(LOG, "a") as fh:
                    fh.write(json.dumps({"variant": c["variant"], "slot": t.isoformat(), "job_id": j.get("job_id"),
                                         "request_id": j.get("request_id"), "at": datetime.now(TZ).isoformat()}) + "\n")
            else:
                break
    elif cmd == "status":
        key = KEYF.read_text().strip(); _, log = done()
        for x in log[-20:]:
            q = f"job_id={x['job_id']}" if x.get("job_id") else f"request_id={x.get('request_id')}"
            r = urllib.request.Request(f"{API}/uploadposts/status?{q}", headers={"Authorization": f"Apikey {key}"})
            try: s = json.load(urllib.request.urlopen(r, timeout=30)).get("status")
            except Exception as e: s = f"error {e}"
            print(x["slot"][:16], x["variant"], s)


if __name__ == "__main__":
    main()
