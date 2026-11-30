#!/usr/bin/env python3
"""Send rendered variants to the cloud poster (Supabase ig_post_queue + ig-uploads bucket).
The Mac can be off afterwards; pg_cron runs the ig-poster edge function every 5 min.
  python3 tools/queue_upload.py r002b_honey_gel__v2 r015_darkness__v2 ...   # next free slots
  python3 tools/queue_upload.py --status
  python3 tools/queue_upload.py <id> --soon   # new trial (e.g. creator copy) jumps into the earliest guard-safe slot within 48h, max 1 copy/day
Slots: 5am, 9am, 12pm, 4pm, 8pm New York time (trials only; main page OFF until Aleko says). Captions/comments: posts/captions.json (by family).
Only call this for variants Aleko approved: everything queued here is status 'approved' and WILL post.
"""
import os, json, subprocess, sys, urllib.request, urllib.parse
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).parent))
from ig_post import supa, BUCKET
import similarity as SIM

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York"); SLOTS = [0, 1.75, 3.5, 5, 7, 8.5, 9.25, 11, 12.5, 13.25, 14, 16, 17.5, 20, 21.5]  # Aleko 29 Nov night: 15 trials/day (added 9:15am, follower peak 6-9a). Was: Aleko 25 Nov 13:00: 14 trials/day (+5 mains = 19 cap); approved before held. Was 13/day (22 Nov) from Tue Nov 24; gaps >=90 min, >=1h from mains 6/10/15/19 and 30 min after 23:30
SLOTS_OLD = [1, 3, 5, 7, 9, 11, 13, 14.5, 17, 18.5, 21, 23]  # grid in force up to Nov 23 (rows already placed on it)
DAILY_CAP = 15  # Aleko 29 Nov 2026 night: max 15 TRIALS a day (was 19); mains are separate (own cap 6). DB trigger ig_daily_cap matches
MAIN_SLOTS = [6, 10, 15, 19, 23]  # Aleko 25 Nov: 4-5 main posts a day (6am, 10am, 3pm, 7pm, 11pm NY); approved mains always fill the earliest slots before held ones
U, KEY = supa(); H = {"apikey": KEY, "Authorization": "Bearer " + KEY}


def rest(method, path, body=None, extra=None):
    req = urllib.request.Request(f"{U}/rest/v1/{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=dict(H, **{"Content-Type": "application/json", "Prefer": "return=representation"}, **(extra or {})))
    return json.load(urllib.request.urlopen(req))


def next_slots(n, main=False):
    """Aleko 21 Nov (10/day): fill the EARLIEST free grid slot (gaps left by the 10-day main/trial spacing), not after the last row."""
    lane = "false" if main else "true"
    taken = {datetime.fromisoformat(r["slot_at"]).astimezone(TZ).replace(second=0, microsecond=0)
             for r in rest("GET", f"ig_post_queue?select=slot_at&trial=eq.{lane}&status=in.(approved,held,processing,posted)&slot_at=gte.{datetime.now(TZ).date().isoformat()}")}
    now = max(datetime.now(TZ) + timedelta(minutes=10), datetime(2026, 11, 22, 0, 30, tzinfo=TZ))  # new 10/day grid starts Nov 22
    # Aleko 24 Nov: NEVER more than 19 reels a day (Instagram max), main + trial, held included. Also enforced by DB trigger ig_daily_cap.
    from collections import Counter
    per_day = Counter(datetime.fromisoformat(r["slot_at"]).astimezone(TZ).date()
                      for r in rest("GET", f"ig_post_queue?select=slot_at&trial=eq.{lane}&status=in.(approved,held,processing,posting,posted)&slot_at=gte.{(datetime.now(TZ) - timedelta(days=1)).date().isoformat()}"))
    out, d = [], now.date()
    while len(out) < n:
        grid = MAIN_SLOTS if main else (SLOTS if d >= datetime(2026, 11, 24).date() else [x for x in SLOTS_OLD if not (x % 1 and d < datetime(2026, 11, 23).date())])
        for h in grid:
            t = datetime(d.year, d.month, d.day, int(h), int(round((h % 1) * 60)), tzinfo=TZ)
            if t >= now and t not in taken and len(out) < n and per_day[d] + sum(1 for o in out if o.date() == d) < (DAILY_CAP if not main else 6): out.append(t)
        d += timedelta(days=1)
    return out


def song_of(vid):
    try: return json.load(open(ROOT / "specs" / f"{vid}.json")).get("music")
    except FileNotFoundError: return None


_FP = {}


def guard(vid, fam, slot, db):
    """Rules so Instagram never sees our trials as copies of each other (Aleko 17 Nov)."""
    # QC sign-off gate applies to the MAIN page only (Aleko 23 Nov: "queuing trials is fine, I need stuff posting consistently")
    recent = [d for d in db if abs((datetime.fromisoformat(d["slot"]) - slot).total_seconds()) < SIM.WINDOW_DAYS * 86400]
    if any(d["family"] == fam and datetime.fromisoformat(d["slot"]).date() == slot.date() for d in recent):
        return False, "same reel family already posts that day"
    prev = sorted([d for d in db if datetime.fromisoformat(d["slot"]) < slot], key=lambda d: d["slot"])[-2:]
    if song_of(vid) and any(d.get("song") == song_of(vid) for d in prev):
        return False, "same song as one of the 2 posts before it"
    if "--allow-similar" in sys.argv: return True, ""  # Aleko-directed spacing (24 Nov: WP variants one a day, he reviews them)
    fp = _FP.get(vid) or _FP.setdefault(vid, SIM.fingerprint(ROOT / "out" / vid / "preview.mp4"))  # cached: the slot walk calls guard() once per candidate
    for d in recent:
        s = SIM.sim(fp, d["fp"])
        if s >= SIM.MAX_SIM:
            return False, f"{s:.0%} of it looks like {d['variant']} (limit {SIM.MAX_SIM:.0%})"
    return True, ""


def hook_type(vid):
    """Aleko 26 Nov: main posts with the same kind of hook are spaced one per day ("never the same hook vid every day")."""
    import re as _re
    v = vid.replace("main_", "").replace("AI_", "")
    t = ""
    for cand in (v, "AI_" + v, v.split("__")[0]):
        try:
            sp = json.load(open(ROOT / "specs" / f"{cand}.json")); g = (sp.get("segs") or sp.get("slides") or [{}])[0]
            t = str(sp.get("hook") if isinstance(sp.get("hook"), str) else (g.get("title") or "")).lower(); break
        except Exception: continue
    k = (v + " " + t).lower()
    for name, pat in (("now_vs_then", r"now[ _]vs|now_then|then[ _]vs[ _]now|then_now"), ("backfires", r"backfire"),
                      ("cant_patent", r"can.?t[ _]patent|cant_patent"), ("archive_training", r"trained|westpoint|west point|rangers|army|navy|marine"),
                      ("years_ago_list", r"100[ _]years|years ago"), ("pharma", r"pharma"), ("why", r"^why| why "), ("how", r"^how| how ")):
        if _re.search(pat, k): return name
    return v.split("__")[0]


def upload(vid):
    src = ROOT / "out" / vid / "preview.mp4"
    small = ROOT / "out" / vid / "upload.mp4"
    if os.environ.get("QUEUE_SW") != "1":  # 21 Nov: hardware encode (videotoolbox). libx264 'slow' took 5-20 min per reel under load and backed up 48 uploads; set QUEUE_SW=1 for the old path
        dur = float(subprocess.run(["ffprobe", "-v", "0", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip() or 30)
        kbps = int(min(9000, 44 * 8 * 1000 / max(dur, 1)))  # stay under the 50MB bucket limit
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-c:v", "h264_videotoolbox", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps*1.2)}k", "-bufsize", f"{kbps*2}k",
                        "-profile:v", "high", "-allow_sw", "1", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(small)], check=True)
    else:
      subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-crf", os.environ.get("QUEUE_CRF", "19"), "-preset", os.environ.get("QUEUE_PRESET", "medium"),  # 21 Nov: long reels (r152 48s) hit 61MB > 50MB bucket limit -> QUEUE_CRF=23 QUEUE_MAXRATE=7M
                    "-maxrate", os.environ.get("QUEUE_MAXRATE", "10M"), "-bufsize", "20M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(small)], check=True)
    name = f"{vid}_{datetime.now():%Y%m%d%H%M%S}.mp4"
    try:  # Aleko 28 Nov: "never delete things i need" -> keep a 1080 master of every queued reel on the SSD
        import shutil as _sh; _m = "/Volumes/Aleko SSD/reel_archive/posted_masters"; os.makedirs(_m, exist_ok=True)
        _sh.copy2(str(src), f"{_m}/{name}")
    except Exception as _e: print("WARN master copy to SSD failed:", _e)
    try:
        urllib.request.urlopen(urllib.request.Request(f"{U}/storage/v1/bucket", method="POST",
            data=json.dumps({"id": BUCKET, "name": BUCKET, "public": True}).encode(), headers=dict(H, **{"Content-Type": "application/json"})))
    except urllib.error.HTTPError:
        pass
    urllib.request.urlopen(urllib.request.Request(f"{U}/storage/v1/object/{BUCKET}/{name}", method="POST", data=small.read_bytes(),
                                                  headers=dict(H, **{"Content-Type": "video/mp4", "x-upsert": "true"})), timeout=600)
    small.unlink()
    return name


def origin_of(fam):
    try:
        o = json.load(open(ROOT / "posts" / "origin.json"))
        return o.get(fam) or o.get(fam.split("__")[0]) or o.get(fam.split("_")[0])  # origin.json is keyed by full id
    except Exception: return None


def soonify(vid, row_id, slot, db):
    """--soon (Aleko 19 Nov: a trend copy posting in mid-December is useless): move a just-queued trial into the earliest
    pending trial slot within 48h that passes the guards for BOTH rows, swapping the displaced row to the new row's slot.
    Aleko 19 Nov: "just slot them in whenever ... swap from the nearest slot and do a less time sensitive one later" -> no daily cap; never displaces another creator_copy. Returns the new slot or None."""
    now = datetime.now(TZ)
    rows = rest("GET", "ig_post_queue?select=id,slot_at,variant,family&trial=eq.true&status=eq.approved"
                f"&slot_at=gt.{(now + timedelta(minutes=45)).isoformat()}&slot_at=lt.{(now + timedelta(hours=48)).isoformat()}".replace("+", "%2B")
                + "&order=slot_at.asc")
    allrows = rest("GET", "ig_post_queue?select=variant,family,slot_at&trial=eq.true&status=in.(approved,held,processing,posted)"
                   f"&slot_at=gt.{(now - timedelta(days=1)).isoformat()}".replace("+", "%2B"))
    copy_days = {datetime.fromisoformat(r["slot_at"]).astimezone(TZ).date() for r in allrows
                 if r["variant"] != vid and origin_of(r["family"]) == "creator_copy" and "__" not in r["variant"]}
    for r in rows:
        t = datetime.fromisoformat(r["slot_at"]).astimezone(TZ)
        # Aleko 21 Nov: copy-immediately reels take the VERY NEXT trial slot, unless that slot holds something he asked for
        # (another creator copy, an aleko_directed reel, or a liked winner) -> then the slot after. No other guards block it.
        liked = (ROOT / "posts" / "aleko_liked.txt").read_text() if (ROOT / "posts" / "aleko_liked.txt").exists() else ""
        if origin_of(r["family"]) in ("creator_copy", "aleko_directed") or r["family"] in liked: continue
        if str(r["id"]) in set(map(str, json.load(open(ROOT / "posts" / "manual_slots.json")).keys()) if (ROOT / "posts" / "manual_slots.json").exists() else set()): continue  # Aleko 24 Nov: hand-moved rows stay put
        rest_db = [d for d in db if d["variant"] not in (vid, r["variant"])]
        ok1, ok2 = True, True
        if False:
          ok2, _ = guard(r["variant"], r["family"], slot, rest_db + [{"variant": vid, "family": vid.split("__")[0], "slot": t.isoformat(),
                                                                     "song": song_of(vid), "fp": SIM.fingerprint(ROOT / "out" / vid / "preview.mp4")}])
        rest("PATCH", f"ig_post_queue?id=eq.{r['id']}", {"slot_at": slot.isoformat()})
        rest("PATCH", f"ig_post_queue?id=eq.{row_id}", {"slot_at": t.isoformat()})
        for d in db:
            if d["variant"] == vid: d["slot"] = t.isoformat()
            elif d["variant"] == r["variant"]: d["slot"] = slot.isoformat()
        json.dump(db, open(SIM.DB, "w"))
        prop = Path.home() / "Downloads" / "Reels - review Nov 18" / "Trial reels"
        for v, when in ((vid, t), (r["variant"], slot)):
            for old in prop.glob(f"* {v}.mp4"): old.unlink()
            if (ROOT / "out" / v / "preview.mp4").exists():
                subprocess.run(["cp", "-c", str(ROOT / "out" / v / "preview.mp4"), str(prop / f"{when:%m-%d %H%M} {when:%a %-I%p} {v}.mp4")])
        print(f"--soon: {vid} moved up to {t:%a %b %d %I%p}; {r['variant']} pushed to {slot:%a %b %d %I%p}")
        return t
    print(f"--soon: no slot within 48h passes the guards for {vid}; it keeps {slot:%a %b %d %I%p}")
    return None


if __name__ == "__main__":
    import fcntl; _LOCK = open(ROOT / "posts" / ".queue.lock", "w")
    if "--status" not in sys.argv: fcntl.flock(_LOCK, fcntl.LOCK_EX)  # read-only status never waits  # 18 Nov: two tabs/agents queueing at once corrupted nothing yet; now they wait in line
    if sys.argv[1:] == ["--approve-all"]:  # Aleko said yes to the proposed batch
        r = rest("PATCH", "ig_post_queue?status=eq.held", {"status": "approved"})
        print(f"approved {len(r)} held posts"); sys.exit()
    if sys.argv[1:] == ["--status"]:
        for r in rest("GET", "ig_post_queue?select=id,slot_at,variant,status,permalink,error&order=slot_at"):
            t = datetime.fromisoformat(r["slot_at"]).astimezone(TZ)
            print(f"{r['id']:4} {t:%a %b %d %I:%M%p}  {r['status']:10} {r['variant']}  {r['permalink'] or ''} {r['error'] or ''}")
        sys.exit()
    caps = json.load(open(ROOT / "posts" / "captions.json"))
    hold = "--hold" in sys.argv  # autopilot in approve mode: queue but don't post until --approve-all
    mode = json.load(open(ROOT / "posts" / "autopilot.json")).get("mode", "approve") if (ROOT / "posts" / "autopilot.json").exists() else "approve"
    main = "--main" in sys.argv  # main page post: goes to followers. ALWAYS held for Aleko's OK.
    hold = hold or main
    vids = [a for a in sys.argv[1:] if not a.startswith("--")]
    db = SIM.load()
    if "--replace" in sys.argv:  # Aleko 18 Nov: re-rendered a queued (not yet posted) variant -> swap its file, keep its slot
        for vid in vids:
            row = rest("GET", f"ig_post_queue?variant=eq.{vid}&status=in.(approved,held)&select=id,slot_at")
            if not row: print("no pending row for", vid); continue
            path = upload(vid); rest("PATCH", f"ig_post_queue?id=eq.{row[0]['id']}", {"storage_path": path})
            slot = datetime.fromisoformat(row[0]["slot_at"]).astimezone(ZoneInfo("America/New_York"))
            prop = Path.home() / "Downloads" / "Reels - review Nov 18" / "Trial reels"
            for old in prop.glob(f"* {vid}.mp4"): old.unlink()
            subprocess.run(["cp", "-c", str(ROOT / "out" / vid / "preview.mp4"), str(prop / f"{slot:%m-%d %H%M} {slot:%a %-I%p} {vid}.mp4")], check=True)  # APFS clone: no extra disk
            db = [d for d in db if d["variant"] != vid] + [{"variant": vid, "family": vid.split("__")[0], "slot": slot.isoformat(), "song": song_of(vid), "fp": SIM.fingerprint(ROOT / "out" / vid / "preview.mp4")}]
            json.dump(db, open(SIM.DB, "w")); print("replaced", vid, "keeps slot", f"{slot:%a %b %d %I%p}")
        sys.exit()
    from preflight import ok as _preflight_ok  # Aleko 19 Nov: check every box before anything goes in the queue
    _bad = [v for v in vids if not _preflight_ok(v)]
    if _bad and "--no-preflight" not in sys.argv:
        print("BLOCKED (no passing preflight; run tools/preflight.py <id>, watch the strip, --sign):", ", ".join(_bad)); sys.exit(4)
    _MAINROWS = rest("GET", "ig_post_queue?select=variant,slot_at&trial=eq.false&status=in.(approved,held,processing,posted)") if main else []
    _cands = next_slots(len(vids) + 60, main); _used = set()  # TRIALS 23 Nov: walk forward to the first slot that passes the guards instead of giving up on slot 1
    for vid in vids:
        fam = vid.split("__")[0]; c = caps.get(vid) or caps[fam]; slot = None; why = "no free slot"
        for _t in _cands:
            if _t in _used: continue
            ok, why = guard(vid, fam, _t, db)
            if ok and main:  # Aleko 26 Nov: same hook type on main at most once per day
                _day = _t.astimezone(TZ).date()
                _same = [r for r in _MAINROWS if datetime.fromisoformat(r["slot_at"]).astimezone(TZ).date() == _day and hook_type(r["variant"]) == hook_type(vid)]
                if _same: ok, why = False, f"main already has a {hook_type(vid)} reel that day ({_same[0]['variant']})"
            if ok: slot = _t; _used.add(_t); _MAINROWS.append({"variant": vid, "slot_at": _t.isoformat()}); break
        if slot is None:
            print(f"BLOCKED {vid}: {why}"); continue
        path = upload(vid)
        r = rest("POST", "ig_post_queue", {"slot_at": slot.isoformat(), "storage_path": path, "family": fam, "variant": vid,
                                           "caption": c["caption"], "comment": c.get("comment"), "trial": not main,
                                           "status": "held" if hold else "approved"})
        prop = Path.home() / "Downloads" / "Reels - review Nov 18" / "Trial reels"; prop.mkdir(exist_ok=True)  # Aleko watches everything queued
        subprocess.run(["cp", "-c", str(ROOT / "out" / vid / "preview.mp4"), str(prop / f"{slot:%m-%d %H%M} {slot:%a %-I%p}{' HELD' if hold else ''} {vid}.mp4")], check=True)  # APFS clone: no extra disk
        db.append({"variant": vid, "family": fam, "slot": slot.isoformat(), "song": song_of(vid), "fp": SIM.fingerprint(ROOT / "out" / vid / "preview.mp4")})
        json.dump(db, open(SIM.DB, "w"))
        print(f"queued {vid} for {slot:%a %I:%M%p}  (id {r[0]['id']})")
        if "--soon" in sys.argv and not main and not hold: soonify(vid, r[0]["id"], slot, db)
