#!/usr/bin/env python3
"""Reel review website (Aleko 20 Nov): scroll the main-page candidates TikTok-style, tap Approve / Hold / Reject, add a note.
Run: python3 tools/review_app.py  ->  http://localhost:5077  (phone on same Wi-Fi: http://<mac-ip>:5077)
Approve -> moves the file to "2 Approved"; Reject -> "4 Rejected"; Hold -> "5 Hold (post 2+ weeks later)".
Every decision + note is appended to posts/review_decisions.jsonl so REEL BOSS can act on it (captions, fixes, scheduling)."""
import json, os, re, shutil, datetime as dt
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
MAIN = Path.home() / "Downloads" / "Main page"
SRC = MAIN / "1 To approve"
DEST = {"approve_main": MAIN / "2 Approved", "approve_trial": MAIN / "8 To trials (Aleko said trial)", "approve": MAIN / "2 Approved", "reject": MAIN / "4 Rejected", "hold": MAIN / "5 Hold (post 2+ weeks later)", "fix": MAIN / "6 Fixing (Claude working on it)"}  # Fix = hidden until REEL BOSS moves the fixed render back to 1 To approve
LOG = ROOT / "posts" / "review_decisions.jsonl"
CLIPREV = ROOT / "posts" / "clip_reviews.jsonl"  # Aleko 22 Nov: his verdicts on each clip trim
DRAFTS = ROOT / "posts" / "review_drafts.json"  # autosaved notes
import sys as _sys; _sys.path.insert(0, str(ROOT / "tools"))
import reel_origin as _RO  # Aleko 24 Nov: tag every reel COPY / YOUR IDEA / CLAUDE'S IDEA
POSTED_DIR = MAIN / "3 Posted"
_SWEEP = {"t": 0}
def sweep_posted():
    """Aleko 24 Nov: 'delete reels that have been posted, you should always do that'. Every 5 min, any file in
    1 To approve whose exact variant has status=posted in ig_post_queue moves to 3 Posted (off the review site)."""
    import time
    if time.time() - _SWEEP["t"] < 300: return
    _SWEEP["t"] = time.time()
    try:
        from queue_upload import rest
        posted = {re.sub(r"^main_", "", r["variant"]) for r in rest("GET", "ig_post_queue?select=variant&status=eq.posted")}
        posted |= {re.sub(r"^((AI|YOU|COPY|MINE|PREP|TRIAL)_)+", "", v) for v in posted}
    except Exception: return
    POSTED_DIR.mkdir(exist_ok=True)
    for f in os.listdir(SRC):
        if not f.endswith(".mp4"): continue
        rid = re.sub(r"^((AI|YOU|COPY|MINE|PREP|TRIAL)_)+", "", f[:-4])
        if rid in posted or f[:-4] in posted:
            try:
                shutil.move(str(SRC / f), str(POSTED_DIR / f))
                with open(LOG, "a") as lg: lg.write(json.dumps({"time": dt.datetime.now().isoformat(timespec="seconds"), "file": f, "id": rid, "action": "auto_posted_sweep", "section": "main"}) + "\n")
            except Exception: pass


def pending_trial_fixes():
    """trial ids whose latest decision is fix (hidden until the TRIALS tab logs action 'fixed')."""
    last = {}
    if LOG.exists():
        for ln in open(LOG):
            try: r = json.loads(ln)
            except Exception: continue
            if r.get("section") == "trial": last[r.get("id")] = r.get("action")
    return {k for k, v in last.items() if v == "fix"}
def reviewed_trials():
    last = {}
    if LOG.exists():
        for ln in open(LOG):
            try: r = json.loads(ln)
            except Exception: continue
            if r.get("section") == "trial" or r.get("action") == "fixed": last[r.get("id")] = r.get("action")
    return {k for k, v in last.items() if v not in ("fixed", "undo", None)}


FLOPS = [r"is it just me or is it crazy"]  # posts/HOOK_HISTORY.md flopped intros


def _intro_pending():
    """Aleko 25 Nov: flag the reels whose intro is being swapped (round 2). Done = logged with a new clip after line 90 of the log."""
    todo = set()
    for k in (0, 1):
        try: todo |= {t[0] for t in json.load(open(ROOT / "autopilot" / f"fresh_intro_todo_r2_{k}.json"))}
        except Exception: pass
    try: L = open(ROOT / "autopilot" / "fresh_intro_log.txt").read().splitlines()[90:]
    except Exception: L = []
    done = set()  # any round-2 line = handled (new intro, kept after trying, or skipped because another worker owns it)
    for l in L:
        for n in l.split(" | ")[0].split(","): done.add(n.strip())
    return todo - done


def info(fname):
    rid = re.sub(r"^(AI|YOU|COPY)_", "", fname[:-4])
    origin = {"AI": "My idea", "YOU": "You directed", "COPY": "Creator copy"}.get(fname.split("_")[0], "")
    hook = song = study = ""
    sp = ROOT / "specs" / f"{rid}.json"
    if sp.exists():
        try:
            s = json.load(open(sp))
            sl = s.get("slides") or s.get("segs") or []
            hook = s.get("hook") or next((x.get("title") for x in sl if isinstance(x, dict) and x.get("title")), "")
            if isinstance(hook, dict): hook = hook.get("title") or ""  # 24 Nov: rx/split specs store hook as a dict; a dict here broke the page after the 1st reel
            hook = str(hook or "")
            song = (s.get("music") or s.get("song") or "").split("/")[-1]
            st = s.get("study") or {}
            study = st.get("cite", "") if isinstance(st, dict) else ""
        except Exception:
            pass
    warn = "Hook flopped before (neck plastic)" if any(re.search(f, str(hook or ""), re.I) for f in FLOPS) else ""
    try: src, src_who = _RO.origin(fname)
    except Exception: src, src_who = "claude", ""
    newintro = fname[:-4] in _intro_pending()
    you_said, changed = _history(re.sub(r"^(AI|YOU|COPY|MINE|TRIAL|PREP)_", "", rid))
    return {"you_said": you_said, "changed": changed, "file": fname, "id": rid, "origin": origin, "src": src, "src_who": src_who, "newintro": newintro, "hook": hook, "song": song, "study": study, "warn": warn}



_QCC = {}
def qc_ok(fname):
    """Aleko 27 Nov: "only ever show the approved ones on the site, the ones that are still being checked should never be shown for review".
    A reel shows only if THIS exact file (sha1) has a PASS as its latest verdict in work/qc/verdicts.jsonl and it sits in 1 To approve."""
    fp = SRC / fname
    if not fname or not fp.exists(): return False
    k = (fname, fp.stat().st_mtime)
    if k not in _QCC:
        import hashlib
        h = hashlib.sha1(fp.read_bytes()).hexdigest(); last = None
        for ln in open(ROOT / "work" / "qc" / "verdicts.jsonl"):
            if h in ln:
                try: r = json.loads(ln)
                except Exception: continue
                if r.get("file_sha1") == h: last = str(r.get("verdict", "")).upper()
        _QCC[k] = bool(last and last.startswith("PASS"))
    return _QCC[k]

CHANGES = ROOT / "posts" / "change_notes.json"  # Aleko 25 Nov: short "what I changed last time" per reel id, written by whoever re-renders it


def _history(rid):
    """(his latest fix note for this reel, short description of the last change made)."""
    said = chg = ""
    try:
        for l in open(LOG):
            try: r = json.loads(l)
            except Exception: continue
            if re.sub(r"^(AI|YOU|COPY|MINE|TRIAL)_", "", str(r.get("id") or "").removesuffix(".mp4")) != rid: continue
            if r.get("action") == "fix" and r.get("note"): said = r["note"]
            if r.get("action") == "fixed" and r.get("note"): chg = r["note"]
    except Exception: pass
    try: chg = json.load(open(CHANGES)).get(rid) or chg
    except Exception: pass
    return said, chg


def _num(x):
    m = re.match(r"r\d+", x); return m.group(0) if m else x


def trial_items():
    """Trials section (Aleko 20 Nov): every pending trial, tagged VARIATION (its idea is a main-page reel: to approve /
    approved / hold / posted on main) or TRIAL-ONLY IDEA (never went to main = weaker idea; should be replaced by variations)."""
    import sys; sys.path.insert(0, str(ROOT / "tools"))
    from queue_upload import rest, U, BUCKET
    from zoneinfo import ZoneInfo
    mainq = {_num(r["variant"]): r["status"] for r in rest("GET", "ig_post_queue?select=variant,status&trial=eq.false")}
    folder = {}
    for d in MAIN.iterdir():
        if d.is_dir():
            for f in d.iterdir():
                if f.suffix == ".mp4": folder[_num(re.sub(r"^(AI|YOU|COPY)_", "", f.name))] = d.name[2:]
    posted = {r["variant"].split("__")[0] for r in rest("GET", "ig_post_queue?select=variant&trial=eq.true&status=eq.posted")}
    rows = rest("GET", "ig_post_queue?select=variant,slot_at,storage_path,caption&trial=eq.true&status=eq.approved&order=slot_at")
    out = []
    for r in rows:
        v = r["variant"]; n = _num(v); base = v.split("__")[0]
        if n in folder: kind, why = "variation", f"Variation of main-page reel ({folder[n]})"
        elif n in mainq: kind, why = "variation", f"Variation of main-feed reel ({mainq[n]})"
        else: kind, why = "variation", "Variation of an idea already posted (before the main queue existed)"
        # Aleko 20 Nov: some variants carry a slightly different idea so a winner can go to the main feed
        try: ang = json.load(open(ROOT / "specs" / f"{v}.json")).get("angle")
        except Exception: ang = None
        if ang: kind, why = "angle", "NEW ANGLE: can go to main feed if it wins · " + why
        it = info(v + ".mp4")
        if isinstance(it["hook"], dict): it["hook"] = it["hook"].get("title") or ""
        local = any((ROOT / "out" / v / f).exists() for f in ("post.mp4", "preview.mp4"))
        it["url"] = "" if local or not r.get("storage_path") else f"{U}/storage/v1/object/public/{BUCKET}/{r['storage_path']}"
        it.update(file=v, id=v, kind=kind, why=why,
            origin="Original" if "__" not in v else "Variant",
            slot=__import__("datetime").datetime.fromisoformat(r["slot_at"]).astimezone(ZoneInfo("America/New_York")).strftime("%a %b %d %-I%p"))
        if "inspo by" in (r.get("caption") or "").lower(): it["copy"] = True; it["why"] = "CREATOR COPY · " + it["why"]
        out.append(it)
    return out


GRID_PAGE = r"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Review grid</title><style>
*{box-sizing:border-box;margin:0}body{background:#0b0b0b;color:#eee;font:14px -apple-system,system-ui,sans-serif;padding:14px}
h1{font-size:18px;font-weight:600;margin:0 0 12px}h1 span{color:#8a8a8a;font-weight:400;margin-left:8px}
#g{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.c{background:#161616;border-radius:12px;overflow:hidden;display:flex;flex-direction:column;position:relative}
.tg{position:absolute;top:8px;left:8px;z-index:2;padding:5px 9px;border-radius:7px;font-weight:800;font-size:12px;letter-spacing:.3px;color:#fff;pointer-events:none;box-shadow:0 1px 6px rgba(0,0,0,.5)}.tg.copy{background:#8e44ad}.tg.you{background:#1f9d55}.tg.claude{background:#2d6cdf}.ni{position:absolute;top:8px;right:8px;z-index:2;padding:5px 9px;border-radius:7px;font-weight:800;font-size:12px;color:#111;background:#f5c518;pointer-events:none;box-shadow:0 1px 6px rgba(0,0,0,.5)}
.c.new{outline:2px solid #3a7bd5}
.h{grid-column:1/-1;font-size:16px;font-weight:700;margin:14px 0 2px;color:#fff}
video{width:100%;aspect-ratio:9/16;background:#000;display:block;object-fit:contain;cursor:pointer}
.m{padding:8px 10px 4px;font-size:13px;line-height:1.3;min-height:52px}.m b{display:block;color:#9a9a9a;font-weight:400;font-size:11px;margin-bottom:3px}
textarea{margin:4px 10px;width:calc(100% - 20px);background:#0f0f0f;color:#eee;border:1px solid #2a2a2a;border-radius:8px;padding:6px;font:13px inherit;resize:vertical;min-height:30px}
.b{display:flex;gap:6px;padding:6px 10px 10px}.b button{flex:1;border:0;border-radius:8px;padding:8px 0;font-weight:600;cursor:pointer;color:#fff}
.ok{background:#2f8f4e}.ot{background:#2d6cdf}.fx{background:#b07a1c}.fm{background:#7b3fbf}.fr{background:#555}.b+.b{padding-top:0}.chg{margin-top:6px;padding:6px 8px;border-radius:8px;background:rgba(255,200,80,.14);color:#eee;font-size:12px;line-height:1.35}.chg i{font-style:normal;font-weight:700}
@media(max-width:1100px){#g{grid-template-columns:repeat(3,1fr)}}@media(max-width:800px){#g{grid-template-columns:repeat(2,1fr)}}
</style></head><body><h1>To approve<span id=n></span></h1><div id=g></div><script>
fetch("/api/todo").then(r=>r.json()).then(d=>{const el=document.getElementById("todo");el.innerHTML="<b>Your to-do</b><div style='opacity:.7;font-size:13px;margin:4px 0 10px'>"+d.status+"</div><ol style='padding-left:20px'>"+d.items.map(x=>"<li style='margin-bottom:8px'>"+x+"</li>").join("")+"</ol>";document.getElementById("tdo").textContent="Your to-do ("+d.items.length+")"});
let SND=false;document.addEventListener('click',()=>{SND=true;const p=document.querySelector('#g video.on');if(p){p.muted=false}},{capture:true});
const VIS=new Map();const IO=new IntersectionObserver(es=>{es.forEach(e=>VIS.set(e.target,e.intersectionRatio));let best=null,br=0.5;VIS.forEach((r,el)=>{if(r>br&&el.isConnected){best=el;br=r}});
document.querySelectorAll('#g .c video').forEach(v=>{const c=v.closest('.c');if(c===best){if(!v.classList.contains('on')){v.classList.add('on');v.currentTime=0;v.controls=true;v.muted=!SND;v.play().catch(()=>{v.muted=true;v.play().catch(()=>{})})}}else if(v.classList.contains('on')){v.classList.remove('on');v.pause()}})},{threshold:[0,.25,.5,.6,.75,.9,1]});
const G=document.getElementById('g'),seen=new Set(JSON.parse(localStorage.getItem('gridSeen')||'[]'));let first=true;
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function card(it){const d=document.createElement('div');d.className='c'+(!first&&!seen.has(it.file)?' new':'');d.dataset.f=it.file;
const TG={copy:'COPY'+(it.src_who?' '+it.src_who:''),you:'YOUR IDEA',claude:"CLAUDE'S IDEA"+(it.src_who?' (you picked)':'')};
d.innerHTML=`<div class="tg ${it.src||'claude'}">${esc(TG[it.src||'claude'])}</div>${it.ready?'<div class=ni style="background:#2ecc71">READY ✓</div>':it.newintro?'<div class=ni>NEW INTRO COMING</div>':''}<video src="/v/${encodeURIComponent(it.file)}#t=0.6" preload=metadata playsinline muted loop></video><div class=m><b>${esc(it.file.replace('.mp4',''))}</b>${esc(it.hook)}<div class=chg>${it.you_said?`<div><i>You said:</i> ${esc(it.you_said)}</div>`:''}<div><i>Last change:</i> ${esc(it.changed||'New reel, first look')}</div></div></div><textarea placeholder="note (what to fix)">${esc(localStorage.getItem('n:'+it.file)||'')}</textarea><div class=b><button class=ok>Main</button><button class=ot>Trial</button></div><div class=b><button class=fx>Fix → Trials</button><button class=fm>Fix → Main</button><button class=fr>Fix → Re-review</button></div>`;
const v=d.querySelector('video');v.onclick=()=>{if(v.paused){document.querySelectorAll('#g video').forEach(x=>{if(x!==v){x.pause()}});v.muted=false;v.controls=true;v.play()}else v.pause()};
const ta=d.querySelector('textarea');ta.oninput=()=>localStorage.setItem('n:'+it.file,ta.value);
const act=async(a,then)=>{if(a==='fix'&&!ta.value.trim()){ta.focus();ta.placeholder='Say what to fix first…';ta.style.borderColor='#d33';return}const r=await fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:it.file,action:a,then:then||'',note:ta.value,section:'main'})});if(r.ok){localStorage.removeItem('n:'+it.file);d.remove();count()}else{d.style.outline='2px solid #a33'}};
d.querySelector('.ok').onclick=()=>act('approve_main');d.querySelector('.ot').onclick=()=>act('approve_trial');d.querySelector('.fx').onclick=()=>act('fix','trial');d.querySelector('.fm').onclick=()=>act('fix','main');d.querySelector('.fr').onclick=()=>act('fix','review');IO.observe(d);return d}
function count(){document.getElementById('n').textContent=G.querySelectorAll('.c').length+' videos · updates every 30s'}
async function load(){try{const l=await (await fetch('/api/list?pri=1')).json();const have=new Set(l.map(x=>x.file));
G.querySelectorAll('.c').forEach(c=>{if(!have.has(c.dataset.f))c.remove()});const cur=new Set([...G.querySelectorAll('.c')].map(c=>c.dataset.f));let lw='';
l.filter(it=>!cur.has(it.file)).forEach(it=>{if(first&&it.why!==lw){const h=document.createElement('div');h.className='h';h.textContent=it.why;G.appendChild(h);lw=it.why}first?G.appendChild(card(it)):G.prepend(card(it))});
l.forEach(it=>seen.add(it.file));localStorage.setItem('gridSeen',JSON.stringify([...seen]));first=false;count()}catch(e){}}
load();setInterval(load,30000);
</script></body></html>"""

PAGE = r"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Main page review</title><style>
*{box-sizing:border-box;margin:0}html,body{height:100%;background:#000;color:#fff;font:15px -apple-system,system-ui,sans-serif}
#feed{height:100%;overflow-y:scroll;scroll-snap-type:y mandatory}
.r{height:100dvh;scroll-snap-align:start;position:relative;display:flex;justify-content:center;align-items:center}
video{height:100%;max-width:100%;aspect-ratio:9/16;object-fit:contain;background:#111}
.meta{position:absolute;left:12px;top:12px;max-width:min(520px,70%);background:rgba(0,0,0,.55);padding:10px 12px;border-radius:12px;line-height:1.35}
.meta b{font-size:16px}.meta .s{opacity:.75;font-size:13px}.warn{color:#ffb4a8;font-weight:600}
.panel{position:absolute;right:12px;bottom:24px;width:min(300px,calc(100% - 24px));background:rgba(0,0,0,.6);padding:12px;border-radius:14px;backdrop-filter:blur(8px)}
button.mic{width:44px;height:64px;margin-left:6px;background:#333;font-size:22px;padding:0;vertical-align:top}button.mic.on{background:#e0245e;animation:pl 1s infinite}@keyframes pl{50%{opacity:.6}}
textarea{width:calc(100% - 50px);height:64px;vertical-align:top;border-radius:10px;border:1px solid #444;background:#111;color:#fff;padding:8px;font:inherit;resize:none}
.btns{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-top:8px}
button{border:0;border-radius:10px;padding:11px 0;font:600 14px inherit;color:#fff;cursor:pointer}
.ap{background:#1f8f4e}.at{background:#2d6cdf}.fx{background:#b8860b}.fm{background:#7b3fbf}.fr{background:#555}.flg{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}.fl{padding:4px 9px;border-radius:7px;font-weight:800;font-size:12px;letter-spacing:.3px;color:#fff}.fl.copy{background:#8e44ad}.fl.you{background:#1f9d55}.fl.claude{background:#2d6cdf}.fl.ni2{background:#f5c518;color:#111}.chg{margin-top:6px;padding:6px 8px;border-radius:8px;background:rgba(255,200,80,.14);font-size:13px;line-height:1.35}.chg b{font-size:13px}.hd{background:#3b5bab}.rj{background:#a83232}
.done{position:absolute;inset:0;display:flex;flex-direction:column;gap:14px;align-items:center;justify-content:center;font-size:28px;font-weight:700;background:rgba(0,0,0,.7)}
#top{position:fixed;right:12px;top:12px;background:rgba(0,0,0,.55);padding:6px 10px;border-radius:10px;z-index:5;font-size:13px}
#tabs{position:fixed;left:50%;top:10px;transform:translateX(-50%);z-index:6;display:flex;gap:4px;background:rgba(0,0,0,.6);padding:4px;border-radius:12px}
#tabs a{color:#fff;text-decoration:none;padding:7px 14px;border-radius:9px;font-weight:600;font-size:14px;opacity:.7}#tabs a.on{background:#fff;color:#000;opacity:1}
.tag{display:inline-block;margin-top:5px;padding:3px 8px;border-radius:7px;font-size:12px;font-weight:700}.tag.variation{background:#1f8f4e}.tag.weak{background:#b8860b}.tag.angle{background:#7b3fbf}
.empty{height:100%;display:flex;align-items:center;justify-content:center;font-size:20px;opacity:.8}
@media (max-width:760px){
#tabs{left:0;right:0;top:0;transform:none;border-radius:0;overflow-x:auto;white-space:nowrap;padding:6px 8px;padding-top:max(6px,env(safe-area-inset-top));background:#000;-webkit-overflow-scrolling:touch}
#tabs a{flex:0 0 auto;padding:7px 11px;font-size:13px}
#top{display:none}
#feed{padding-top:0}
.r{height:100dvh;min-height:0;flex-direction:column;justify-content:flex-start;align-items:stretch;padding:50px 10px 8px;overflow:hidden}
.meta{position:static;order:0;max-width:100%;margin:0 0 6px;padding:8px 10px;background:#111;font-size:13px;flex:0 0 auto}
.meta b{font-size:15px}.meta .s{font-size:12px}.meta .tag{margin-top:3px;font-size:11px}.chg{margin-top:4px;padding:4px 8px;font-size:12px}.flg{margin-bottom:4px}
video{order:1;flex:1 1 auto;min-height:0;width:100%;height:auto;max-height:none;max-width:100%;border-radius:12px;object-fit:contain}
.panel{position:static;order:2;width:100%;margin-top:6px;padding:8px;backdrop-filter:none;background:#161616;flex:0 0 auto}
.panel textarea{height:44px}.btns{margin-top:6px}.btns button{padding:9px 0;font-size:13px}
}
.undo{font-size:15px;padding:10px 22px;background:#fff;color:#000;border-radius:10px}#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#222;padding:10px 14px;border-radius:12px;z-index:9;display:none;gap:10px;align-items:center}
/* Aleko 25 Nov: video full height, compact info + buttons in a column to its LEFT (all widths) */
.r{height:100dvh!important;min-height:0!important;flex-direction:row!important;align-items:stretch!important;justify-content:center!important;padding:44px 8px 6px!important;gap:10px;overflow:hidden}
.side{display:flex;flex-direction:column;gap:8px;width:clamp(160px,30vw,320px);flex:0 0 auto;overflow-y:auto;justify-content:center}
.side .meta,.side .panel{position:static!important;width:100%!important;max-width:none!important;margin:0!important;padding:10px!important;background:#161616!important;backdrop-filter:none!important}
.r>video{order:1;height:100%!important;max-height:none!important;width:auto!important;max-width:calc(100% - 170px)!important;flex:0 1 auto;aspect-ratio:9/16;object-fit:contain;border-radius:12px}
.rk{font-weight:700;font-size:15px;margin:2px 0 4px}
.side .chg{margin-top:4px;font-size:13px}
.side .btns{grid-template-columns:1fr!important;gap:6px!important}.side .btns button{padding:9px 0!important;font-size:13px!important}
.side textarea{width:calc(100% - 46px)!important;height:180px!important;font-size:14px!important}.side .mic{width:40px!important;height:180px!important}
/* Aleko 28 Nov: "make all this stuff fit on the same screen" -> compact side column, no zooming out */
.side{justify-content:flex-start!important;gap:6px!important;overflow:hidden!important}
.side .meta,.side .panel{padding:8px!important}
.side .chg{font-size:12px!important;line-height:1.3!important;max-height:22vh;overflow-y:auto}
.side textarea{height:56px!important;font-size:13px!important;padding:6px!important}.side .mic{height:56px!important}
.side .btns{grid-template-columns:1fr 1fr!important;gap:5px!important;margin-top:5px!important}
.side .btns button{padding:8px 0!important;font-size:12.5px!important;border-radius:8px!important}
.side .btns button:first-child,.side .btns button:nth-child(2){padding:10px 0!important;font-size:13.5px!important}
</style></head><body><div id=tabs><a href="/" id=tm>To approve</a><a href="#" id=tdo onclick="document.getElementById('todo').style.display=document.getElementById('todo').style.display=='block'?'none':'block';return false">Your to-do</a></div><div id=todo style="display:none;position:fixed;top:52px;left:50%;transform:translateX(-50%);width:min(560px,92vw);max-height:70vh;overflow:auto;background:#111;border:1px solid #333;border-radius:14px;padding:14px 16px;z-index:9;font-size:15px;line-height:1.45"></div><div id=top></div><div id=toast></div><div id=feed></div><script>
const QS=new URLSearchParams(location.search),TR=QS.get('s')==='trials',CP=!!QS.get('copies');const MI=!!QS.get('mine'),PR=!!QS.get('pri'),UP=!!QS.get('upd'),IX=!!QS.get('ideas');(document.getElementById(IX?'tx':UP?'tu':PR?'tp':MI?'ti':CP?'tc':TR?'tt':QS.get('new')?'tn':'tm')||document.getElementById('tm')).className='on';
let items=[],drafts={};const tmr={};const feed=document.getElementById('feed'),top_=document.getElementById('top');
const LBL={approve:'Approved ✓',fix:'Sent to fix',hold:'On hold',reject:'Rejected'};
function esc(s){return String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function load(){try{drafts=await (await fetch('/api/drafts')).json()}catch(e){}items=await (await fetch(TR?'/api/trials':('/api/list'+(IX?'?ideas=1':UP?'?upd=1':PR?'?pri=1':new URLSearchParams(location.search).get('new')?'?new=1':'')))).json();if(CP)items=items.filter(x=>x.copy);else if(TR)items=items.filter(x=>!x.copy);else if(PR||UP){}else if(MI)items=items.filter(x=>(x.file||'').startsWith('MINE_'));/* Aleko 26 Nov: one queue = everything, MINE_ included */
if(TR){const a=items.filter(i=>i.kind==='angle').length;document.getElementById('tt').textContent=`Trials (${items.length}, ${a} new angles)`}render()}
function count(){const left=document.querySelectorAll('.r:not(.decided)').length;top_.textContent=left+' left of '+items.length}
function verPill(it){const f=(it.file||'').replace('.mp4','');const m=f.match(/__([a-z0-9_]+)$/i);const v=m?m[1]:'';const k=n=>n==null?'?':n>=1000?(n/1000).toFixed(n>=10000?0:1)+'k':String(n);
if(it.fam&&it.fam.length){const o=it.fam[0];return `<span class=fl style="background:#8e44ad">COPY ${esc(v||'re-cut')} · orig ${k(o.views)}</span>`}
return `<span class=fl style="background:#444">${v?'NEW '+esc(v):'ORIGINAL'}</span>`}
function famHtml(it){if(!it.fam||!it.fam.length)return '';const k=n=>n==null?'?':n>=1000?(n/1000).toFixed(n>=10000?0:1)+'k':String(n);const o=it.fam[0];return `<div class=chg style="background:rgba(142,68,173,.22)"><b>COPY of a posted reel</b><div><i>Original</i> ${esc(o.v)} (${o.main?'main':'trial'}, ${o.posted}): <b>${k(o.views)}</b> views</div>${it.fam.slice(1).map(x=>`<div>${esc(x.v.replace(/^.*?__/,'__'))} (${x.main?'main':'trial'}): <b>${k(x.views)}</b></div>`).join('')}</div>`}
function render(){feed.innerHTML='';if(!items.length){feed.innerHTML='<div class=empty>Nothing to review. All caught up.</div>';return}
items.forEach((it,i)=>{const d=document.createElement('div');d.className='r';d.dataset.f=it.file;d.innerHTML=
`<video src="${(it.url||((TR?'/t/':'/v/')+encodeURIComponent(it.file)))+'#t=0.1'}" playsinline loop preload=metadata controls></video>
<div class=side><div class=meta><div class=flg><span class="fl ${it.src||'claude'}">${esc(({copy:'COPY'+(it.src_who?' '+it.src_who:''),you:'YOUR IDEA',claude:"CLAUDE'S IDEA"+(it.src_who?' (you picked)':'')})[it.src||'claude'])}</span>${verPill(it)}${it.ready?'<span class=fl style="background:#2ecc71;color:#111">READY ✓</span>':''}</div>${it.kind?`<div class=rk>${esc(String(it.why||'').split(' · ').slice(0,2).join(' · '))}</div>`:''}

${famHtml(it)}<div class=chg><b>Last change:</b> ${esc(it.changed||'New reel, first look')}</div></div>
<div class=panel><textarea placeholder="Note… autosaves. Off-beat? play it and tap B on every beat">${esc(drafts[it.file]||localStorage.getItem('n:'+it.file)||'')}</textarea><button class=mic title="Speak your note">🎤</button><div class=btns>
${TR?'<button class=ap data-a=approve>Keep</button>':'<button class=ap data-a=approve_main>Approve → Main</button><button class=at data-a=approve_trial>Approve → Trial</button>'}<button class=fx data-a=fix data-then=trial>Fix → Trials</button>
<button class=fm data-a=fix data-then=main>Fix → Main</button><button class=fr data-a=fix data-then=review>Fix → Re-review</button><button class=sk data-a=fix data-then=claude style="background:#2b2b2b;border:1px solid #555">Skip: Claude works on it</button><button class=rj data-a=reject style="grid-column:1/-1">Reject (drop it)</button></div></div></div>`;
d.querySelectorAll('.btns button').forEach(b=>b.onclick=()=>decide(it,d,b.dataset.a,b.dataset.then));
const ta=d.querySelector('textarea');d.querySelector('.mic').onclick=e=>mic(ta,e.currentTarget);ta.oninput=()=>{localStorage.setItem('n:'+it.file,ta.value);clearTimeout(tmr[it.file]);tmr[it.file]=setTimeout(()=>fetch('/api/draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:it.file,note:ta.value})}),600)};
feed.appendChild(d)});
const io=new IntersectionObserver(es=>es.forEach(e=>{const v=e.target.querySelector('video');if(e.isIntersecting){v.currentTime=0;v.muted=!SOUND;v.play().catch(()=>{v.muted=true;v.play().catch(()=>{})})}else v.pause()}),{threshold:.6});
document.querySelectorAll('.r').forEach(r=>io.observe(r));count()}
async function decide(it,d,a,then){let note0='';const note1=d.querySelector('textarea').value.trim();
if(a==='fix'&&then==='claude'&&!note1){note0='SKIP: Aleko skipped it; Claude fixes it against every rule, checks it, then schedules it on TRIALS (no re-review)'}else if(a==='fix'&&!note1){d.querySelector('textarea').focus();d.querySelector('textarea').placeholder='Say what to fix…';return}
const r=await fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:it.file,action:a,then:then||'',note:note1||note0,section:TR?'trial':'main'})});
if(!r.ok){alert('Save failed');return}
localStorage.removeItem('n:'+it.file);fetch('/api/draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:it.file,note:''})});
if(true){const nx=d.nextElementSibling,pv=d.previousElementSibling;d.querySelector('video').pause();d.remove();items=items.filter(x=>x!==it);count();toast(it,d,nx,pv,then,a);if(nx)nx.scrollIntoView({behavior:'smooth'});return}
d.classList.add('decided');d.querySelector('video').pause();const o=document.createElement('div');o.className='done';o.innerHTML=`<div>${LBL[a]}</div><button class=undo>Undo</button>`;o.querySelector('.undo').onclick=async()=>{if(await undo(it)){o.remove();d.classList.remove('decided');count();d.querySelector('video').play().catch(()=>{})}};d.appendChild(o);count();
const nx=d.nextElementSibling;if(nx)setTimeout(()=>nx.scrollIntoView({behavior:'smooth'}),350)}
async function undo(it){const r=await fetch('/api/undo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:it.file,section:TR?'trial':'main'})});if(!r.ok){alert('Undo failed');return false}return true}
function toast(it,d,nx,pv,then,a){return;/* Aleko 27 Nov: 'never show this again' (the Sent to fix / Undo popup) */const t=document.getElementById('toast');t.style.display='flex';t.innerHTML=`<span>${a&&a!=='fix'?({approve_main:'Approved → Main',approve_trial:'Approved → Trial',approve:'Kept'}[a]||'Done'):'Sent to fix'}${a&&a!=='fix'?'':then?' → '+({trial:'then trials',main:'then MAIN',review:'then back to you'}[then]||then):''}</span><button class=undo>Undo</button>`;t.querySelector('.undo').onclick=async()=>{if(await undo(it)){t.style.display='none';if(nx)feed.insertBefore(d,nx);else if(pv)pv.after(d);else feed.appendChild(d);d.scrollIntoView();count()}};clearTimeout(t._h);t._h=setTimeout(()=>t.style.display='none',8000)}
let SOUND=localStorage.getItem('sound')==='1';function sound(on){SOUND=on;localStorage.setItem('sound',on?'1':'0')}
const TAPS={};function tap(r,v){const k=r.dataset.f;(TAPS[k]=TAPS[k]||[]).push(+v.currentTime.toFixed(3));
const n=TAPS[k].length;let h=r.querySelector('.taph');if(!h){h=document.createElement('div');h.className='taph';h.style.cssText='position:absolute;left:12px;bottom:24px;background:#b8860b;padding:8px 12px;border-radius:10px;font-weight:700';r.appendChild(h)}
h.textContent=n<8?`Beat taps: ${n} (keep tapping B on the beat)`:`Beat taps: ${n} saved ✓`;
if(n>=8){clearTimeout(r._t);r._t=setTimeout(()=>fetch('/api/taps',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:k,section:TR?'trial':'main',taps:TAPS[k]})}),700)}}
function cur(){let best=null,bd=1e9;document.querySelectorAll('.r').forEach(r=>{const d=Math.abs(r.getBoundingClientRect().top);if(d<bd){bd=d;best=r}});return best}
document.addEventListener('keydown',e=>{if(e.target.tagName==='TEXTAREA')return;const r=cur();if(!r)return;const v=r.querySelector('video');
if(e.code==='Space'){e.preventDefault();sound(true);v.muted=false;v.paused?v.play():v.pause()}
else if(e.key==='ArrowDown'||e.key==='j'){e.preventDefault();(r.nextElementSibling||r).scrollIntoView({behavior:'smooth'})}
else if(e.key==='ArrowUp'||e.key==='k'){e.preventDefault();(r.previousElementSibling||r).scrollIntoView({behavior:'smooth'})}
else if(e.key==='b'||e.key==='B'){tap(r,v)}
else if(e.key==='m'){v.muted=!v.muted;sound(!v.muted)}});
document.addEventListener('click',e=>{if(e.target.tagName==='VIDEO'){const v=e.target;sound(true);v.muted=false;v.paused?v.play():v.pause()}});
let REC=null;function mic(ta,b){const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(!SR||!window.isSecureContext){alert('Mic needs the secure link: https://'+location.hostname+':5078 (or tap the mic on your keyboard)');return}
if(REC){REC.stop();return}const r=new SR();r.lang='en-US';r.continuous=true;r.interimResults=true;const base=ta.value?ta.value.replace(/\s*$/,' '):'';let fin='';
r.onresult=e=>{let tmp='';for(let i=e.resultIndex;i<e.results.length;i++){const t=e.results[i][0].transcript;if(e.results[i].isFinal)fin+=t+' ';else tmp+=t}ta.value=base+fin+tmp;ta.oninput()};
r.onend=()=>{REC=null;b.classList.remove('on');ta.value=ta.value.trim();ta.oninput()};r.onerror=()=>r.stop();REC=r;b.classList.add('on');r.start()}
load();</script></body></html>"""

QUEUE_PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Work queue</title>
<style>body{font-family:-apple-system,Helvetica,sans-serif;background:#0d0d0d;color:#eee;margin:0;padding:22px;max-width:760px;margin:auto}
h1{font-size:22px;margin:0 0 4px}.sub{color:#888;font-size:13px;margin-bottom:18px}
.row{display:flex;gap:12px;align-items:center;padding:12px 14px;border-radius:12px;background:#1a1a1a;margin-bottom:8px}
.n{width:26px;color:#666;font-weight:700}.t{flex:1}.task{font-weight:600;font-size:15px}.meta{color:#999;font-size:12px;margin-top:3px}
.tag{font-size:11px;padding:3px 8px;border-radius:20px;font-weight:700}.rb{background:#2d4a7a}.tr{background:#6a3d7a}
.run{border:1px solid #4caf50}.run .task:before{content:"● ";color:#4caf50}.done{opacity:.35}
.eta{text-align:right;min-width:92px;font-size:13px}.eta b{display:block;font-size:15px}
.bar{height:4px;background:#333;border-radius:3px;margin-top:6px;overflow:hidden}.bar i{display:block;height:100%;background:#4caf50}
</style></head><body><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px"><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/">Main page</a><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/?new=1">New</a><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/?s=trials">Trials</a><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/?s=trials&copies=1">Copies</a><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/?mine=1">Claude\'s ideas</a><a style="color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px" href="/?pri=1">Priority</a><a style="color:#000;text-decoration:none;padding:7px 12px;border-radius:9px;background:#fff;font-weight:600;font-size:14px" href="/queue">Queue</a></div><h1>What REEL BOSS + TRIALS are doing</h1><div class=sub id=sub></div><div id=q></div>
<script>
function fmt(m){m=Math.max(0,Math.round(m));return m<60?m+' min':Math.floor(m/60)+'h '+(m%60)+'m'}
function clock(t){return new Date(t*1000).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})}
async function load(){const q=await (await fetch('/api/queue')).json();const now=Date.now()/1000;
const run=q.filter(t=>t.status=='running'),que=q.filter(t=>t.status=='queued').sort((a,b)=>a.added-b.added),dn=q.filter(t=>t.status=='done'&&now-t.done_at<10800).sort((a,b)=>b.done_at-a.done_at);
let html='',i=1;const lanes={};
for(const t of run){const left=Math.max(0,(t.eta_at-now)/60);lanes[t.tab]=Math.max(lanes[t.tab]||now,t.eta_at);const tot=t.mins*60||1,pct=Math.min(100,100*(now-t.started)/((t.eta_at-t.started)||1));
html+=`<div class="row run"><div class=n>${i++}</div><div class=t><div class=task>${t.task}</div><div class=meta><span class="tag ${t.tab=='TRIALS'?'tr':'rb'}">${t.tab}</span> running since ${clock(t.started)}</div><div class=bar><i style="width:${pct}%"></i></div></div><div class=eta><b>${left<1?'any minute':fmt(left)+' left'}</b>done ~${clock(t.eta_at)}</div></div>`}
for(const t of que){const st=lanes[t.tab]||now,end=st+t.mins*60;lanes[t.tab]=end;
html+=`<div class=row><div class=n>${i++}</div><div class=t><div class=task>${t.task}</div><div class=meta><span class="tag ${t.tab=='TRIALS'?'tr':'rb'}">${t.tab}</span> queued, takes ~${fmt(t.mins)}</div></div><div class=eta><b>~${clock(end)}</b>starts ~${clock(st)}</div></div>`}
for(const t of dn) html+=`<div class="row done"><div class=n>✓</div><div class=t><div class=task>${t.task}</div><div class=meta>${t.tab} finished ${clock(t.done_at)}</div></div></div>`;
const last=Math.max(now,...Object.values(lanes));document.getElementById('sub').textContent=`${run.length} running, ${que.length} queued. Everything done by ~${clock(last)}. Updates every 10s.`;
document.getElementById('q').innerHTML=html||'<p>Nothing running.</p>'}
load();setInterval(load,10000)</script></body></html>"""


CLIPS_PAGE = """<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1"><title>Clip trims</title><style>
body{background:#000;color:#fff;font-family:-apple-system,system-ui;margin:0;padding:14px}h1{font-size:20px;margin:6px 0}.sub{opacity:.7;font-size:14px;margin-bottom:14px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px}.c{background:#151515;border-radius:12px;padding:8px}.c.done{opacity:.35}
video{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;background:#222}.n{font-size:12px;opacity:.75;margin:6px 0}.a{font-size:13px;margin:4px 0}
.b{display:flex;gap:6px}button{flex:1;border:0;border-radius:8px;padding:9px;font-weight:700;font-size:14px}.ok{background:#2e7d32;color:#fff}.t{background:#333;color:#fff;font-size:12px;padding:7px}.bad{background:#c62828;color:#fff}
input{width:100%;box-sizing:border-box;margin-top:6px;padding:7px;border-radius:7px;border:0;background:#262626;color:#fff}
#tabs a{color:#fff;opacity:.75;text-decoration:none;padding:7px 12px;border-radius:9px;background:#222;font-weight:600;font-size:14px;margin-right:6px;display:inline-block;margin-bottom:6px}#tabs a.on{background:#fff;color:#000;opacity:1}
</style></head><body><div id=tabs><a href="/">Main page</a><a href="/?s=trials">Trials</a><a href="/?pri=1">Priority</a><a href="/clips" class=on>Clip trims</a><a href="/queue">Queue</a></div>
<h1>Your new clips, trimmed</h1><div class=sub>Each video loops ONLY the part I'd use. Tap Good, or Bad + a quick note (e.g. "starts too early", "I'm walking", "sideways"). <span id=cnt></span></div><div class=g id=g></div>
<script>
function esc(s){return String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function load(){const L=await (await fetch('/api/clips')).json();const g=document.getElementById('g');let left=0;
for(const c of L){const d=document.createElement('div');d.className='c'+(c.verdict?' done':'');if(!c.verdict)left++;
d.innerHTML=`<video src="/c/${encodeURIComponent(c.file)}#t=${c.a}" muted playsinline preload=none style="transform:rotate(${c.rot||0}deg)"></video><div class=a>${esc(c.action)}</div><div class=n>${esc(c.file)} · ${c.a}s to ${c.b}s · ${esc(c.folder)}${c.verdict?' · you said: '+esc(c.verdict)+(c.note?' ('+esc(c.note)+')':''):''}</div>
<div class=b><button class=ok>Good</button><button class=bad>Bad</button></div><div class=b style="margin-top:6px"><button class=t data-k=s1>Cut 1s off start</button><button class=t data-k=e1>Cut 1s off end</button><button class=t data-k=rot>Rotate</button></div><input placeholder="What's wrong? (optional for Good)">`;
const v=d.querySelector('video');v.addEventListener('timeupdate',()=>{if(v.currentTime>c.b||v.currentTime<c.a-0.3)v.currentTime=c.a});
new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){v.preload='auto';v.play().catch(()=>{})}else v.pause()}),{threshold:.5}).observe(v);
const send=async(x)=>{await fetch('/api/clipreview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:c.file,verdict:x,note:d.querySelector('input').value,a:c.a,b:c.b})});d.classList.add('done');c.verdict=x;d.querySelector('.n').insertAdjacentHTML('beforeend',' · saved: '+x)};
d.querySelectorAll('.t').forEach(btn=>btn.onclick=async()=>{const r=await (await fetch('/api/cliptrim',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:c.file,k:btn.dataset.k})})).json();c.a=r.a;c.b=r.b;c.rot=r.rot;v.style.transform='rotate('+c.rot+'deg)';v.currentTime=c.a;d.querySelector('.n').firstChild&&(d.querySelector('.n').textContent=c.file+' · '+c.a+'s to '+c.b+'s · saved')});d.querySelector('.ok').onclick=()=>send('good');d.querySelector('.bad').onclick=()=>send('bad');g.appendChild(d)}
document.getElementById('cnt').textContent=left+' of '+L.length+' left.'}
load()</script></body></html>"""


CAL_PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Posting calendar</title><style>
body{background:#000;color:#fff;font-family:-apple-system,system-ui;margin:0;padding:12px}h1{font-size:20px;margin:8px 0}.sub{opacity:.7;font-size:13px;margin-bottom:12px}
#tabs a{color:#fff;opacity:.75;text-decoration:none;padding:7px 11px;border-radius:9px;background:#222;font-weight:600;font-size:13px;margin:0 5px 6px 0;display:inline-block}#tabs a.on{background:#fff;color:#000;opacity:1}
.day{background:#111;border-radius:12px;padding:10px;margin-bottom:12px}.day h2{font-size:16px;margin:0 0 8px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:700px){.cols{grid-template-columns:1fr}}
.col h3{font-size:12px;text-transform:uppercase;opacity:.6;margin:0 0 6px}.it{display:flex;gap:8px;align-items:center;padding:6px;border-radius:8px;background:#1b1b1b;margin-bottom:5px;font-size:13px;cursor:pointer}
.it .t{min-width:62px;font-weight:700}.it.posted{opacity:.45}.it.held{border:1px solid #b8860b}.st{font-size:11px;opacity:.7;margin-left:auto}
.main .t{color:#7fd1ff}video{width:100%;max-width:320px;border-radius:10px;margin:6px 0}
</style></head><body><div id=tabs><a href="/">Main page</a><a href="/?s=trials">Trials</a><a href="/?pri=1">Priority</a><a href="/clips">Clip trims</a><a href="/calendar" id=cm>Calendar</a><a href="/calendar?t=1" id=ct>Trial calendar</a><a href="/queue">Queue</a></div>
<h1>What posts when</h1><div class=sub>Main page (blue) and trials, next 8 days. Tap a row to preview it. Faded = already posted. Gold border = held (waiting on you).</div><div id=cal>Loading…</div>
<script>
function esc(s){return String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function load(){const d=await (await fetch('/api/calendar')).json();let h='';
for(const day of d){h+=`<div class=day><h2>${day.label}</h2><div class=cols>`;
const TO=new URLSearchParams(location.search).get('t');document.getElementById(TO?'ct':'cm').className='on';for(const k of (TO?['trial']:['main','trial'])){const L=day[k];h+=`<div class="col ${k}"><h3>${k=='main'?'Main page ('+L.length+')':'Trials ('+L.length+')'}</h3>`;
for(const x of L){h+=`<div class="it ${x.status}" data-v="${esc(x.video)}"><span class=t>${x.time}</span><span>${esc(x.name)}</span><span class=st>${x.status}</span></div>`}h+='</div>'}h+='</div></div>'}
const c=document.getElementById('cal');c.innerHTML=h;c.querySelectorAll('.it').forEach(e=>e.onclick=()=>{const n=e.nextElementSibling;if(n&&n.tagName=='VIDEO'){n.remove();return}if(!e.dataset.v)return;const v=document.createElement('video');v.src=e.dataset.v;v.controls=true;v.autoplay=true;v.playsInline=true;e.after(v)})}
load()</script></body></html>"""


def _famkey(v):
    v = re.sub(r"\.mp4$", "", v or "")
    v = re.sub(r"^((main|AI|TRIAL|MINE|NIGHT|repost)_)+", "", v)
    return re.sub(r"__.*$", "", v)


def fam_views(L):
    """Aleko 29 Nov: for any reel whose family already posted, attach [{v, views, trial, posted}] (original first, then copies by views)."""
    try: P = json.load(open(ROOT / "posts" / "perf_data.json"))
    except Exception: return
    by = {}
    for x in P:
        for k in {_famkey(x.get("family")), _famkey(x.get("variant"))}:
            by.setdefault(k, {})[x.get("variant")] = x
    for it in L:
        k = _famkey(it.get("file") or it.get("id"))
        try: k = _famkey(json.load(open(ROOT / "autopilot" / "copy_of.json")).get(k, k))  # Aleko 29 Nov: hook copies with a new id
        except Exception: pass
        rows = list(by.get(k, {}).values())
        if not rows: continue
        rows.sort(key=lambda x: x.get("posted") or "")
        orig = rows[0]; rest = sorted(rows[1:], key=lambda x: -(x.get("views") or 0))
        it["fam"] = [{"v": x.get("variant"), "views": x.get("views"), "main": not x.get("trial"), "posted": (x.get("posted") or "")[:10], "orig": x is orig} for x in [orig] + rest]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, body, ctype="application/json"):
        if code == 200 and self.path.startswith("/api/list") and isinstance(body, str):  # Aleko 27 Nov HARD: only QC-passed reels are ever shown for review
            try:
                L = [it for it in json.loads(body) if qc_ok(it.get("file", ""))]
                fam_views(L)  # Aleko 29 Nov: on copies, show the original's views and every copy's views
                if "pri=1" in self.path:  # Aleko 27 Nov: "why doesnt it start with number 1" -> renumber to what is actually on screen
                    for n, it in enumerate(L, 1):
                        w = it.get("why", "") or ""
                        it["why"] = re.sub(r"^#\d+ of \d+", f"#{n} of {len(L)}", w) if re.match(r"^#\d+ of \d+", w) else f"#{n} of {len(L)}" + (f" · {w}" if w and w != "Rest of the backlog" else "")  # Aleko 29 Nov: every reel shows its number
                body = json.dumps(L)
                if "pri=1" in self.path:  # Aleko 29 Nov: he asks about reels by the # he saw -> log what each # was
                    with open(ROOT / "autopilot" / "review_served_order.jsonl", "a") as f:
                        f.write(json.dumps({"time": dt.datetime.now().isoformat(timespec="seconds"), "order": [it.get("file") for it in L]}) + "\n")
            except Exception: pass
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _file(self, fp, ctype):
        if not fp.exists(): return self._send(404, "{}")
        size = fp.stat().st_size; rng = self.headers.get("Range"); start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-"); start = int(a or 0); end = min(int(b) if b else size - 1, size - 1)
        length = end - start + 1
        self.send_response(206 if rng else 200); self.send_header("Content-Type", ctype); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(fp, "rb") as f:
            f.seek(start); left = length
            try:
                while left > 0:
                    ch = f.read(min(1 << 20, left))
                    if not ch: break
                    self.wfile.write(ch); left -= len(ch)
            except (BrokenPipeError, ConnectionResetError): pass

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if path == "/grid":
            return self._send(200, GRID_PAGE, "text/html; charset=utf-8")
        if path == "/calendar":
            return self._send(200, CAL_PAGE, "text/html; charset=utf-8")
        if path == "/api/calendar":  # Aleko 23 Nov: calendar of what posts each day (main + trials)
            import sys as _s; _s.path.insert(0, str(ROOT / "tools"))
            from main_feed import rest
            import zoneinfo; TZ = zoneinfo.ZoneInfo("America/New_York")
            now = dt.datetime.now(dt.timezone.utc)
            a = (now - dt.timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ"); b = (now + dt.timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
            rows = rest("GET", f"ig_post_queue?select=slot_at,variant,trial,status,storage_path&slot_at=gte.{a}&slot_at=lte.{b}&status=in.(approved,held,posted,processing)&order=slot_at.asc")
            days = {}
            for r in rows:
                t = dt.datetime.fromisoformat(r["slot_at"]).astimezone(TZ); key = t.strftime("%Y-%m-%d")
                d = days.setdefault(key, {"label": t.strftime("%A %b %d"), "main": [], "trial": []})
                v = r["variant"]; name = re.sub(r"^main_(AI_|YOU_|MINE_|COPY_)?", "", v)
                vid = f"/t/{v}" if r["trial"] else ""
                if not r["trial"]:
                    for fol in ("2 Approved", "3 Posted", "1 To approve"):
                        for pre in ("AI_", "YOU_", "MINE_", "COPY_", "TRIAL_", ""):
                            for cand in (name, re.sub(r"^r\d+[a-z]?_", "", name)):
                                pass
                        hit = [f for f in os.listdir(MAIN / fol) if f.endswith(".mp4") and name.split("_", 1)[-1] in f] if (MAIN / fol).exists() else []
                        if hit: vid = "/v/" + hit[0]; break
                d["trial" if r["trial"] else "main"].append({"time": t.strftime("%-I:%M %p"), "name": name.replace("_", " "), "status": r["status"], "video": vid})
            return self._send(200, json.dumps([days[k] for k in sorted(days)]))
        if path == "/queue":
            return self._send(200, QUEUE_PAGE, "text/html; charset=utf-8")
        if path == "/clips":
            return self._send(200, CLIPS_PAGE, "text/html; charset=utf-8")
        if path == "/api/clips":  # Aleko 22 Nov: he reviews every trimmed window of his new clips
            C = json.load(open(ROOT / "clips" / "clips.json")); rv = {}
            if CLIPREV.exists():
                for ln in open(CLIPREV):
                    try: r = json.loads(ln); rv[r["file"]] = r
                    except Exception: pass
            out = []
            for c in C:
                m = re.match(r"IMG_(\d+)", c.get("file", ""))
                if not m or int(m.group(1)) < 7024 or int(m.group(1)) > 7999 or str(c.get("folder", "")).startswith("_rej"): continue
                a = float(c.get("good_start") or 0); b = float(c.get("good_end") or (a + 4))
                r = rv.get(c["file"], {})
                out.append({"file": c["file"], "folder": c.get("folder", ""), "action": c.get("action") or c.get("notes") or "", "a": round(a, 2), "b": round(b, 2), "verdict": r.get("verdict", ""), "note": r.get("note", ""), "rot": c.get("rotate") or 0})
            out.sort(key=lambda x: (bool(x["verdict"]), x["file"]))
            return self._send(200, json.dumps(out))
        if path.startswith("/c/"):
            import sys; sys.path.insert(0, str(ROOT / "tools")); import render as R
            try: fp = Path(R.clip_path(os.path.basename(path[3:]))[0])
            except Exception: return self._send(404, "{}")
            return self._file(fp, "video/quicktime" if fp.suffix.lower() == ".mov" else "video/mp4")
        if path == "/api/todo":  # Aleko 26 Nov: constant to-do list so reviewing is easy
            try: items = json.load(open(ROOT / "autopilot" / "ALEKO_TODO.json"))
            except Exception: items = []
            try: top = set(json.load(open(ROOT / "autopilot" / "top_first.json")))
            except Exception: top = set()
            vis = sum(1 for f in os.listdir(SRC) if f.endswith(".mp4") and f[:-4] in top)
            H = MAIN / "_preQC_hold"; ideas = sum(1 for f in os.listdir(H) if f.startswith("MINE_r12")) if H.exists() else 0
            rework = sum(1 for f in os.listdir(SRC) if f.endswith(".mp4") and f[:-4] not in top) + (sum(1 for f in os.listdir(H) if f.startswith("_rework_")) if H.exists() else 0)
            out = [ (it["t"] + f" ({vis + ideas} ready now)") if it.get("auto") == "visible" else it["t"] for it in items]
            return self._send(200, json.dumps({"items": out, "status": f"{vis + ideas} ready to review · {rework} being fixed (they appear here automatically when ready)"}))
        if path == "/api/queue":
            try: return self._send(200, (ROOT / "autopilot" / "work_queue.json").read_text())
            except Exception: return self._send(200, "[]")
        if path == "/api/list": sweep_posted()
        if path == "/api/list" and "new=1" in (urlparse(self.path).query or ""):  # only reels he has never left a note/decision on
            seen = set()
            if LOG.exists():
                for ln in open(LOG):
                    try: r = json.loads(ln)
                    except Exception: continue
                    if r.get("section") != "trial": seen.add(r.get("id"))
            files = sorted(f for f in os.listdir(SRC) if f.endswith(".mp4") and info(f)["id"] not in seen)
            return self._send(200, json.dumps([info(f) for f in files]))
        if path == "/api/list" and "ideas=1" in (urlparse(self.path).query or ""):  # Aleko 25 Nov night: tab of tonight's new idea reels
            try: ids = json.load(open(ROOT / "autopilot" / "new_ideas_1125.json"))
            except Exception: ids = []
            out = []; HOLD = MAIN / "_preQC_hold"
            for n in ids:
                if (SRC / (n + ".mp4")).exists():
                    it = info(n + ".mp4"); it["ready"] = True; out.append(it)
            for f in sorted(os.listdir(HOLD)) if HOLD.exists() else []:  # 26 Nov: tonight's new ideas still waiting on the --sign step, viewable here
                if f.startswith("MINE_r12") and f.endswith(".mp4") and f[:-4] not in ids:
                    it = info(f); it["changed"] = "New idea, passed the checker, waiting on the final sign-off"; out.append(it)
            return self._send(200, json.dumps(out))
        if path == "/api/list" and "upd=1" in (urlparse(self.path).query or ""):  # Aleko 23 Nov: only reels re-done in today's fix pass
            since = "2026-11-23T16:00"; fixed = {}
            if LOG.exists():
                for ln in open(LOG):
                    try: r = json.loads(ln)
                    except Exception: continue
                    if r.get("action") == "fixed" and r.get("time", "") >= since: fixed[r.get("file") or ""] = r.get("note", "")
            have = [f for f in os.listdir(SRC) if f.endswith(".mp4")]
            out = []
            for f in sorted(have, key=lambda f: os.path.getmtime(SRC / f), reverse=True):
                if f in fixed or info(f)["id"] in {re.sub(r"^(AI|YOU|COPY|MINE)_", "", k[:-4]) for k in fixed}:
                    it = info(f); it["kind"] = "variation"; it["why"] = "Updated: " + (fixed.get(f) or "")[:80]; out.append(it)
            return self._send(200, json.dumps(out))
        if path == "/api/list" and "pri=1" in (urlparse(self.path).query or ""):  # Aleko 22 Nov: prioritized review list
            pri = json.load(open(ROOT / "autopilot" / "review_priority.json"))
            have = {f[:-4] for f in os.listdir(SRC) if f.endswith(".mp4")}
            rank = {k: (i, w) for i, (k, w) in enumerate(pri)}
            out = []
            try: top = json.load(open(ROOT / "autopilot" / "top_first.json"))  # Aleko 25 Nov: fully re-rendered + checked reels go on top
            except Exception: top = []
            tr = {k: i for i, k in enumerate(top)}
            for f in sorted(have, key=lambda k: (rank.get(k, (9999, ""))[0], k)):  # Aleko 27 Nov: ranked purely by score, best first
                it = info(f + ".mp4"); w = rank.get(f, (999, "Rest of the backlog"))[1]
                it["kind"] = "angle"; it["why"] = w
                if f in tr: it["ready"] = True
                out.append(it)
            return self._send(200, json.dumps(out))
        if path == "/api/list":
            try: posted = {x["variant"] for x in json.load(open(ROOT / "posts" / "perf_data.json"))}
            except Exception: posted = set()
            files = sorted(f for f in os.listdir(SRC) if f.endswith(".mp4") and info(f)["id"] not in posted)  # Aleko 20 Nov: already-posted reels never show here
            try: top = json.load(open(ROOT / "autopilot" / "top_first.json"))  # Aleko 25 Nov: fully re-rendered + checked reels go on top
            except Exception: top = []
            tr = {k: i for i, k in enumerate(top)}
            files.sort(key=lambda f: (tr.get(f[:-4], 9999), f))
            out = []
            for f in files:
                if False: continue  # (27 Nov: replaced by the qc_ok gate in _send) was: Aleko 26 Nov: "i dont want to be watching videos that arent fully ready" -> only READY reels show; anything being reworked is off the screen until it's READY again
                it = info(f); it["ready"] = True
                out.append(it)
            HOLD = MAIN / "_preQC_hold"  # Aleko 26 Nov: ONE queue = everything to approve, incl. tonight's new ideas still waiting on sign-off
            for f in sorted(os.listdir(HOLD)) if HOLD.exists() else []:
                if f.startswith("MINE_r12") and f.endswith(".mp4") and not (SRC / f).exists():
                    it = info(f); it["changed"] = "New idea (26 Nov), passed the checker"; out.append(it)
            return self._send(200, json.dumps(out))
        if path == "/api/trials":
            hide = reviewed_trials()  # Aleko 22 Nov: once he decides on a trial/copy it disappears (only a re-render 'fixed' brings it back)
            return self._send(200, json.dumps([t for t in trial_items() if t["id"] not in hide]))
        if path == "/api/drafts":
            return self._send(200, DRAFTS.read_text() if DRAFTS.exists() else "{}")
        if path.startswith("/v/") or path.startswith("/t/"):
            name = os.path.basename(path[3:])
            fp = SRC / name
            _lite = ROOT / "out" / "_lite" / name  # Aleko 23 Nov: bad signal -> serve small 540p copies when they exist
            if path.startswith("/v/") and _lite.exists() and fp.exists() and _lite.stat().st_mtime >= fp.stat().st_mtime: fp = _lite
            if path.startswith("/t/"):
                fp = next((ROOT / "out" / name / f for f in ("preview.mp4", "post.mp4") if (ROOT / "out" / name / f).exists()), ROOT / "missing")
            if not fp.exists():
                for d in list(DEST.values()) + [MAIN / "_preQC_hold"]:
                    if (d / name).exists(): fp = d / name; break
            if not fp.exists(): return self._send(404, "{}")
            size = fp.stat().st_size; rng = self.headers.get("Range")
            start, end = 0, size - 1
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-"); start = int(a or 0); end = int(b) if b else size - 1
                end = min(end, size - 1)
            length = end - start + 1
            self.send_response(206 if rng else 200)
            self.send_header("Content-Type", "video/mp4"); self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(length))
            if rng: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with open(fp, "rb") as f:
                f.seek(start); left = length
                try:
                    while left > 0:
                        chunk = f.read(min(1 << 20, left))
                        if not chunk: break
                        self.wfile.write(chunk); left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return
        self._send(404, "{}")

    def do_POST(self):
        if urlparse(self.path).path == "/api/cliptrim":  # Aleko 22 Nov: fix trims/rotation himself on the clips page
            n = int(self.headers.get("Content-Length", 0)); r = json.loads(self.rfile.read(n) or b"{}")
            cp = ROOT / "clips" / "clips.json"; C = json.load(open(cp)); res = {}
            for c in C:
                if c.get("file") == r.get("file"):
                    a = float(c.get("good_start") or 0); b = float(c.get("good_end") or a + 4)
                    if r.get("k") == "s1" and b - a > 1.5: a = round(a + 1, 2)
                    if r.get("k") == "e1" and b - a > 1.5: b = round(b - 1, 2)
                    if r.get("k") == "rot": c["rotate"] = {0: 90, 90: 180, 180: 270, 270: 0}[int(c.get("rotate") or 0)] or None
                    c["good_start"], c["good_end"] = a, b; c["aleko_trimmed"] = True
                    res = {"a": a, "b": b, "rot": c.get("rotate") or 0}
            json.dump(C, open(cp, "w"), indent=1, ensure_ascii=False)
            with open(CLIPREV, "a") as f: f.write(json.dumps({"file": r.get("file"), "verdict": "trimmed", "note": r.get("k"), **res, "time": dt.datetime.now().isoformat(timespec="seconds")}) + "\n")
            return self._send(200, json.dumps(res))
        if urlparse(self.path).path == "/api/clipreview":
            n = int(self.headers.get("Content-Length", 0)); r = json.loads(self.rfile.read(n) or b"{}")
            r["time"] = dt.datetime.now().isoformat(timespec="seconds")
            with open(CLIPREV, "a") as f: f.write(json.dumps(r) + "\n")
            return self._send(200, "{}")
        if urlparse(self.path).path == "/api/taps":  # Aleko 20 Nov: his ear sets the beat. REEL BOSS aligns cuts to these taps.
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            p = ROOT / "posts" / "beat_taps.json"; db = json.loads(p.read_text()) if p.exists() else {}
            db[os.path.basename(str(d.get("file", "")))] = {"time": dt.datetime.now().isoformat(timespec="seconds"), "section": d.get("section"), "taps": d.get("taps", [])}
            p.write_text(json.dumps(db, indent=1)); return self._send(200, '{"ok":true}')
        if urlparse(self.path).path == "/api/undo":  # Aleko 20 Nov: easy un-approve / un-fix / un-reject
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            name = os.path.basename(str(d.get("file", ""))); now = dt.datetime.now().isoformat(timespec="seconds")
            if d.get("section") == "trial":
                with open(LOG, "a") as f: f.write(json.dumps({"time": now, "section": "trial", "id": name, "action": "undo"}) + "\n")
                return self._send(200, '{"ok":true}')
            for dd in DEST.values():
                if dd != SRC and (dd / name).exists(): shutil.move(str(dd / name), str(SRC / name)); break
            q = ROOT / "posts" / "publish_queue.jsonl"
            if q.exists():
                rid = info(name)["id"]; rows = [l for l in open(q) if json.loads(l).get("id") != rid]
                q.write_text("".join(rows))
            with open(LOG, "a") as f: f.write(json.dumps({"time": now, "file": name, "id": info(name)["id"], "action": "undo"}) + "\n")
            return self._send(200, '{"ok":true}')
        if urlparse(self.path).path == "/api/draft":
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            dr = json.loads(DRAFTS.read_text()) if DRAFTS.exists() else {}
            k = os.path.basename(str(d.get("file", "")))
            if d.get("note"): dr[k] = d["note"]
            else: dr.pop(k, None)
            DRAFTS.write_text(json.dumps(dr, indent=1)); return self._send(200, '{"ok":true}')
        if urlparse(self.path).path != "/api/decide": return self._send(404, "{}")
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        name = os.path.basename(d.get("file", "")); act = d.get("action")
        if d.get("section") == "trial":  # trials: log only (TRIALS tab acts on it: Fix -> re-edit, Reject -> cancel row, Hold -> push later)
            if act not in DEST: return self._send(400, '{"error":"bad request"}')
            rec = {"time": dt.datetime.now().isoformat(timespec="seconds"), "section": "trial", "id": name, "action": act, "note": d.get("note", "")}
            if act == "fix": rec["then"] = d.get("then") or "review"
            with open(LOG, "a") as f: f.write(json.dumps(rec) + "\n")
            return self._send(200, '{"ok":true}')
        if act not in DEST: return self._send(400, '{"error":"bad request"}')
        if not (SRC / name).exists():  # 25 Nov: file was pulled (audit/fix) while he had it open -> still record his decision + note, never "Save failed"
            rec = {"time": dt.datetime.now().isoformat(timespec="seconds"), "file": name, "id": info(name)["id"], "action": act, "then": d.get("then") or "", "note": d.get("note", ""), "late": True}
            with open(LOG, "a") as f: f.write(json.dumps(rec) + "\n")
            return self._send(200, '{"ok":true}')
        if True:
            DEST[act].mkdir(parents=True, exist_ok=True); shutil.move(str(SRC / name), str(DEST[act] / name))
        rec = {"time": dt.datetime.now().isoformat(timespec="seconds"), "file": name, "id": info(name)["id"], "action": act, "note": d.get("note", "")}
        if act == "fix":  # Aleko 25 Nov: Fix -> Trials (fix, QC, then schedule on trials, no re-review) / Fix -> Main (fix, QC, then post to MAIN, no re-review) / Fix -> Re-review (fix, QC, back to 1 To approve)
            rec["then"] = d.get("then") or "review"
        if act == "approve_trial":  # Aleko 25 Nov: "i dont see where to write whether i want it posted to main or trials" -> separate Main / Trial buttons
            rec["dest"] = "trial"
            try:
                from queue_upload import rest as _rest
                v = re.sub(r"^(AI|YOU|COPY|MINE|TRIAL)_", "", name[:-4])
                rec["queue"] = _rest("PATCH", f"ig_post_queue?trial=eq.true&variant=eq.{v}&status=eq.held", {"status": "approved"})
            except Exception as e:
                rec["queue_error"] = str(e)
            with open(ROOT / "posts" / "publish_queue.jsonl", "a") as f:
                f.write(json.dumps({"time": rec["time"], "id": rec["id"], "file": str(DEST["approve_trial"] / name), "note": rec["note"], "ig_main": "no", "trial": "pending", "youtube": "pending"}) + "\n")
        elif act == "approve_main":
            rec["dest"] = "main"
            with open(ROOT / "posts" / "publish_queue.jsonl", "a") as f:
                f.write(json.dumps({"time": rec["time"], "id": rec["id"], "file": str(DEST["approve_main"] / name), "note": rec["note"], "ig_main": "pending", "youtube": "pending"}) + "\n")
        elif act == "approve" and name.startswith("TRIAL_"):  # 25 Nov: TRIAL_ files already sit HELD in their trial slot; approving flips that row to approved (trial page only, never main)
            try:
                from queue_upload import rest as _rest
                v = name[len("TRIAL_"):-4]
                rec["queue"] = _rest("PATCH", f"ig_post_queue?trial=eq.true&variant=eq.{v}&status=eq.held", {"status": "approved"})
            except Exception as e:
                rec["queue_error"] = str(e)
        elif act == "approve":  # Aleko 20 Nov: every approval is queued for IG main + YouTube Shorts; REEL BOSS schedules when disk/Mac allow
            with open(ROOT / "posts" / "publish_queue.jsonl", "a") as f:
                f.write(json.dumps({"time": rec["time"], "id": rec["id"], "file": str(DEST["approve"] / name), "note": rec["note"], "ig_main": "pending", "youtube": "pending"}) + "\n")
        with open(LOG, "a") as f: f.write(json.dumps(rec) + "\n")
        self._send(200, '{"ok":true}')


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5077))
    print(f"Reel review: http://localhost:{port}")
    # Aleko 21 Nov: mic dictation needs a secure page on the phone -> HTTPS twin on port+1 (self-signed, ~/.review_cert)
    import ssl, threading
    cd = Path.home() / ".review_cert"
    if (cd / "cert.pem").exists():
        hs = ThreadingHTTPServer(("0.0.0.0", port + 1), H)
        cx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); cx.load_cert_chain(cd / "cert.pem", cd / "key.pem")
        hs.socket = cx.wrap_socket(hs.socket, server_side=True)
        threading.Thread(target=hs.serve_forever, daemon=True).start()
        print(f"Secure (mic): https://<mac-ip>:{port + 1}")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
