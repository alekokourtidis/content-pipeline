import os
#!/usr/bin/env python3
"""Render a trial reel from a spec JSON.

usage: python3 tools/render.py specs/<id>.json

spec = {
  "id": "r001_raw_milk_list",
  "music": "music/Dfnbs2NuI22.mp3",          # optional, baked into preview
  "music_start": 0,
  "slides": [
    {"clip": "IMG_5197.MOV", "start": 0, "dur": 2.6,
     "title": "...",            # big line (hook)
     "bullets": ["...", "..."], # optional "•" bullets
     "text_y": 0.42},           # vertical center of text block (0-1)
    {"card": "Thanks for watching :)", "dur": 1.5}   # black end card
  ]
}
Outputs out/<id>/post.mp4 (silent, metadata wiped) and out/<id>/preview.mp4 (with music, metadata wiped).
"""
import json, subprocess, sys, os, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
W, H, FPS = 1080, 1920, 30
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"
FONT_IDX = 4  # Condensed Bold, closest to IG "Classic" text
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
           "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")

CLIPS = {c["file"]: c for c in json.load(open(ROOT / "clips/clips.json"))}


# 21 Nov: hardware encoder for intermediate segments (4x less CPU); MIX_SW=1 falls back to libx264.
import os as _os
VENC = ["-c:v", "libx264", "-crf", "18", "-preset", "fast"] if _os.environ.get("MIX_SW") else ["-c:v", "h264_videotoolbox", "-b:v", "24M", "-allow_sw", "1"]

def _plain_sdr(p):
    """True when a clip needs no proxy: not HDR (HLG/PQ) and short side <= 1080."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,color_transfer",
                        "-of", "json", str(p)], capture_output=True, text=True)
    try: st = json.loads(r.stdout)["streams"][0]
    except Exception: return False
    w, h = st.get("width", 9999), st.get("height", 9999)
    return st.get("color_transfer") not in ("arib-std-b67", "smpte2084") and min(w, h) <= (1920 if w > h else 1080)  # compressed landscape clips keep a 1920 short side


def clip_path(name):
    c = CLIPS[name]
    p = ROOT / "clips" / c["folder"] / name
    if not p.exists():
        px0 = ROOT / "clips" / "_proxy" / (name + ".mp4")
        if px0.exists() and c["folder"] != "_rejected":  # 25 Nov: originals with proxies may sit on the SSD (Aleko); the proxy is all renders need
            return px0, dict(c, hdr=False)
        raise SystemExit(f"missing clip file {p}")
    if c["folder"] == "_rejected":
        raise SystemExit(f"{name} is rejected")
    px = ROOT / "clips" / "_proxy" / (name + ".mp4")  # 1080p SDR, already tone-mapped (tools/make_proxies.py)
    if not px.exists() and _plain_sdr(p):  # 18 Nov: Aleko now shoots 1080p SDR -> nothing to tone-map or shrink, use the original
        return p, dict(c, hdr=False)
    if not px.exists():  # build it on first use (~3s on the video chip) instead of tone-mapping on the CPU every render
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_proxies.py"), "--clip", name])
    if px.exists():
        return px, dict(c, hdr=False)
    return p, c


def _greedy(font, text, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tlen(font, t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


TRACK = -2  # IG Classic is tightly spaced


def tlen(font, t):
    return sum(font.getlength(c) + TRACK for c in t) - TRACK


# Text styles, matched against real frames. SF Pro (system variable font) set to condensed is the
# closest local match to Instagram Sans Condensed (IG "Classic"), which Meta doesn't distribute.
#  frederick: heavier weight (frederickhperry / gabliftss_ bullet slides)
#  wilks:     medium weight (wilks.tickle item labels: big item name + smaller line under it)
SF = "/System/Library/Fonts/SFNS.ttf"
# 15 Nov: Aleko picked SF Pro Text Bold (normal width) + slight black outline, for every style.
STYLES = {"frederick": {"wdth": 100, "opsz": 17, "wght": 700, "track": 0},
          "wilks": {"wdth": 100, "opsz": 17, "wght": 700, "track": 0}}
STROKE = 3
_FC = {}


def get_font(size, style):
    k = (size, style)
    if k not in _FC:
        st = STYLES[style]
        f = ImageFont.truetype(SF, size)
        f.set_variation_by_axes([st["wdth"], st["opsz"], 400, st["wght"]])  # Width, Optical Size, GRAD, Weight
        _FC[k] = f
    return _FC[k]


SAFE_TOP, SAFE_BOT = 0.15, 0.75  # Aleko 20 Nov HARD RULE: nothing in the top 15% or bottom 25% of the screen. NEVER.
def safe_zone(img, what="overlay", top_lim=None):
    """Shift an RGBA overlay up/down so every visible pixel sits inside 15%-75% of the height; raise if it can't fit."""
    a = img.getchannel("A").point(lambda v: 255 if v > 60 else 0); bb = a.getbbox()
    if not bb: return img
    lo, hi = int(H * (SAFE_TOP if top_lim is None else top_lim)), int(H * SAFE_BOT); top, bot = bb[1], bb[3]
    if bot - top > hi - lo: raise SystemExit(f"SAFE ZONE: {what} is {bot-top}px tall, more than the 15%-75% band ({hi-lo}px). Cut text or shrink cards.")
    dy = (hi - bot) if bot > hi else (lo - top) if top < lo else 0
    if not dy: return img
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(img, dest=(0, max(dy, 0)), source=(0, max(-dy, 0)))
    print(f"safe_zone: moved {what} {dy:+d}px to stay inside 15%-75%"); return out

def hook_stack(slide, face=None):
    """Aleko 21 Nov HARD: hook diagram placement = COPY r013_morning_sun__v4 (Helios chariot + sun): big diagram near the
    top (may dip a bit into the top 15%), hook text big and overlapping the diagram's bottom edge, all above his head.
    Exceptions (his words): his face is NOT in the opening shot (villain / "they sell you this" reels) -> text+diagram
    centred a little above the exact middle; or the top block would cover his face -> shrink the diagram.
    face = (top, bottom) of his face in the hook frame (0-1) from tools/facebox, or None if no face."""
    cs = slide.get("cards") or []
    if slide.get("hook_free"): return slide
    slide = dict(slide); slide.pop("below_face", None)
    if face is None:  # no face on screen: centre, a little above the middle
        slide["stack"] = False; slide["anchor"] = 0.47; slide["safe_top"] = 0.10
    else:
        slide["stack"] = True; slide["stack_top"] = 0.10; slide["safe_top"] = 0.08
    slide["title_size"] = max(slide.get("title_size", 72), 72)
    if not cs:
        if face is not None:
            slide["anchor"] = 0.27
            if face[0] < 0.27 + 0.05:  # Aleko 29 Nov: "fine if it covers my hair a little, just not over my eyes" -> stay HIGH, bottom of the text above his eye line (was: under his chin)
                eyes = face[0] + 0.4 * (face[1] - face[0])
                slide["anchor"] = round(max(0.17, min(0.27, eyes - 0.08)), 3); slide["center"] = True
        return slide
    slide["cards"] = []
    mh = 0.2
    if face is not None and 0.10 <= face[0] - 0.08 - 0.15 < 0.13:  # 24 Nov: just enough room above: small sticker from the very top
        slide["stack_top"] = 0.08; mh = round(face[0] - 0.08 - 0.15, 3)
    elif face is not None and face[0] < 0.10 + 0.13 + 0.12:  # Aleko 24 Nov: no room above his head -> block goes UNDER his face (middle of screen)
        slide["stack_top"] = round(face[1] + 0.03, 3); mh = min(0.2, 0.75 - 0.13 - slide["stack_top"])
        if mh < 0.08:  # face fills the frame: title only, under his chin
            slide["stack"] = False; slide["cards"] = []; slide["anchor"] = min(0.70, face[1] + 0.08); slide["center"] = True; return slide
    elif face is not None and face[0] < 0.10 + mh + 0.12: mh = max(0.13, face[0] - 0.10 - 0.12)  # keep his face clear
    for c in cs:
        c = dict(c); c.pop("below_text", None); c["above_text"] = True
        c["max_h"] = mh; c["w"] = 0.92; c["gap"] = -0.035
        try:  # boxed images (x-rays, studies, photos with labels): never let the text overlap them
            _a = Image.open(ROOT / c["img"]).convert("RGBA").getchannel("A"); _w, _h = _a.size
            if min(_a.getpixel((int(_w * 0.15), _h - 4)), _a.getpixel((int(_w * 0.85), _h - 4))) > 200: c["gap"] = 0.015
        except Exception: pass
        slide["cards"].append(c)
    return slide


def text_png(slide, out):
    """IG 'Classic' text, thin dark outline, greedy wrap at ~80% width like IG does."""
    global TRACK
    style = slide.get("style", "frederick")
    TRACK = STYLES[style]["track"]
    sx = 1.0
    CW = W
    img = Image.new("RGBA", (CW, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    blocks = []
    maxw = int(W * slide.get("width", 0.80) / sx)
    if slide.get("title"):
        f = get_font(slide.get("title_size", 80), style)
        blocks.append((_greedy(f, slide["title"], maxw), f, int(f.size * slide.get("title_gap", 0.6)), slide.get("title_color", "#ffffff")))
    for b in slide.get("bullets", []):
        f = get_font(slide.get("bullet_size", 76), style)
        blocks.append((_greedy(f, b, maxw), f, int(f.size * slide.get("bullet_gap", 1.05)), "#ffffff"))  # 24 Nov: bullet_gap lets a text wall sit above his head (pepper)
    if slide.get("sub"):
        f = get_font(slide.get("sub_size", 52), style)
        blocks.append((_greedy(f, slide["sub"], maxw), f, 0, slide.get("sub_color", "#ffffff")))
    lh = lambda f: int(f.size * 1.18)
    # LOCKED POSITION (Aleko: text centered, never moves between clips).
    # Title grows upward from the anchor line; everything under it starts at the anchor.
    anchor = int(H * slide.get("anchor", 0.47))
    y = anchor
    if slide.get("title"):
        tl, tf, tg, tc = blocks[0]
        y = anchor - len(tl) * lh(tf)
        if len(blocks) == 1:  # title only (hooks/end): center it on the anchor
            y = anchor - len(tl) * lh(tf) // 2
    if slide.get("center"):  # whole text block centered on the anchor (default mid-screen)
        total = sum(len(l) * lh(f) + g for l, f, g, _ in blocks) - blocks[-1][2]
        y = anchor - total // 2
    # Aleko 17 Nov: sticker + text stack. Sticker starts ~24% down (never the top 20%), text runs right under it,
    # so the whole block spans ~1/4 to ~3/4 of the screen instead of centring the text alone.
    stack_card = next((c for c in slide.get("cards", []) if c.get("above_text")), None)
    if stack_card and slide.get("stack", True):
        _im = Image.open(ROOT / stack_card["img"]); _tw = int(W * stack_card.get("w", 0.45)); _th = int(_im.height * _tw / _im.width)
        if stack_card.get("max_h") and _th > H * stack_card["max_h"]: _th = int(H * stack_card["max_h"])
        y = int((H * slide.get("stack_top", 0.24) + _th + H * stack_card.get("gap", 0.02)) * CW / W)
    _min_y = int(H * 0.15 * CW / W)  # Aleko 21 Nov HARD: TEXT never in the top 15% (diagrams may reach up there, text may not)
    if slide.get("title") or slide.get("bullets"):
        if y < _min_y: y = _min_y
    text_top = y * W / CW
    for bi, (lines, f, gap, col) in enumerate(blocks):
        for ln in lines:
            x = (CW - tlen(f, ln)) / 2
            for c in ln:
                d.text((x, y), c, font=f, fill=col, stroke_width=STROKE, stroke_fill=(0, 0, 0, 255))
                x += f.getlength(c) + TRACK
            y += lh(f)
        y += gap
    if slide.get("top"):  # header label near top (e.g. "Kitchen", "1. Raw honeycomb")
        f = get_font(slide.get("top_size", 70), style)
        yy = int(H * 0.17)
        for ln in _greedy(f, slide["top"], maxw):
            x = (CW - tlen(f, ln)) / 2
            for c in ln:
                d.text((x, yy), c, font=f, fill=slide.get("top_color", "#ffffff"), stroke_width=STROKE, stroke_fill=(0, 0, 0, 255))
                x += f.getlength(c) + TRACK
            yy += lh(f)
    text_bottom = y * W / CW
    if CW != W:
        img = img.resize((W, H), Image.LANCZOS)
    # picture cards (background-removed PNGs), drawn UNDER the text
    if slide.get("cards"):
        base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for c in slide["cards"]:
            im = Image.open(ROOT / c["img"]).convert("RGBA")
            tw = int(W * c.get("w", 0.45)); th = int(im.height * tw / im.width)
            if c.get("max_h") and th > H * c["max_h"]:
                th = int(H * c["max_h"]); tw = int(im.width * th / im.height)
            im = im.resize((tw, th), Image.LANCZOS)
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel("A").point(lambda a: int(a * 0.45)))
            sh = sh.filter(ImageFilter.GaussianBlur(8))
            cx, cy = int(W * c.get("x", 0.5)), int(H * c.get("y", 0.25))
            if c.get("above_text"):  # sit just above the text block
                cy = int(text_top - H * c.get("gap", 0.02) - th // 2)
            if c.get("below_text"):  # real study screenshot under the paragraphs (Aleko 17 Nov)
                cy = int(text_bottom + H * c.get("gap", 0.02) + th // 2)
            base.alpha_composite(sh, (cx - tw // 2 + 4, cy - th // 2 + 8))
            base.alpha_composite(im, (cx - tw // 2, cy - th // 2))
            if c.get("cross"):  # red X over 'villain' stickers (seed oils, cereal...)
                dx = ImageDraw.Draw(base); m = int(min(tw, th) * 0.08); lw = max(10, int(min(tw, th) * 0.07))
                x0, y0, x1, y1 = cx - tw // 2 + m, cy - th // 2 + m, cx + tw // 2 - m, cy + th // 2 - m
                dx.line([(x0, y0), (x1, y1)], fill=(230, 20, 20, 255), width=lw); dx.line([(x0, y1), (x1, y0)], fill=(230, 20, 20, 255), width=lw)
        base.alpha_composite(img)
        img = base
    img = safe_zone(img, "text/cards", slide.get("safe_top"))
    img.save(out)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-2000:]); raise SystemExit("ffmpeg failed")


def render(spec_path):
    spec = json.load(open(spec_path))
    if spec.get("format") == "photo_list" and any("photo" in sl for sl in spec.get("slides", [])):  # photo-list reels have their own renderer
        import subprocess as _sp; r_ = _sp.run([sys.executable, str(Path(__file__).parent / "photo_list_reel.py"), str(spec_path)]); sys.exit(r_.returncode)
    from hard_rules import enforce; enforce(spec)  # Aleko's hard rules, always on (even LINT=0)
    # Aleko 17 Nov: snap every cut to the beat when the song's beats are evenly spaced (default on)
    if spec.get("beat_sync", True) and spec.get("music"):
        try:  # Aleko 17 Nov: the beat DROP lands exactly when the hook cuts to slide 2
            if spec.get("drop_sync", True) and spec.get("slides"):
                from beats import find_drop
                dr = find_drop(str(ROOT / spec["music"]))
                if dr:
                    spec["music_start"] = round(max(0.0, dr - spec["slides"][0]["dur"]), 2)
                    print("drop at", dr, "-> music_start", spec["music_start"])
        except Exception as e:
            print("drop sync skipped:", e)
        try:
            from beats import beat_times, bass_grid
            import numpy as _np
            _, bt = beat_times(str(ROOT / spec["music"]), spec.get("music_start", 0))
            gaps = _np.diff(bt)
            if len(bt) > 8 and gaps.std() / gaps.mean() < 0.1:
                bg = bass_grid(str(ROOT / spec["music"]), spec.get("music_start", 0))  # cut on the bass hits
                if len(bg) < 6: bg = bt
                t = 0.0; end_prev = 0.0
                for sl in spec["slides"]:
                    t += sl["dur"]
                    near = float(bg[abs(bg - t).argmin()])
                    try:  # never stretch past the end of the source clip
                        cl = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                                   str(clip_path(sl["clip"])[0])], capture_output=True, text=True).stdout)
                        maxd = (cl - sl.get("start", 0) - 0.05) / sl.get("speed", 1.0)
                        if near - end_prev > maxd:
                            earlier = bg[(bg <= end_prev + maxd) & (bg >= end_prev + 0.8)]
                            near = float(earlier[-1]) if len(earlier) else t
                    except Exception:
                        pass
                    if near - end_prev >= 0.8 and abs(near - t) <= 0.7:
                        sl["dur"] = round(near - end_prev, 3); t = near
                    end_prev = t
                print("bass-synced cuts:", [round(sum(x["dur"] for x in spec["slides"][:i + 1]), 2) for i in range(len(spec["slides"]))])
            else:
                print("beats uneven, cuts left as written")
        except Exception as e:
            print("beat sync skipped:", e)
    if os.environ.get("LINT", "1") != "0":  # rules learned from Aleko's feedback (tools/lint.py)
        from lint import check
        errs, warns = check(spec)
        for w in warns: print("WARN ", w)
        if errs: raise SystemExit("LINT FAILED:\n" + "\n".join(errs))
    fam = spec.get("family", spec["id"])  # trial variants of one reel share frames on purpose (16 Nov)
    # Aleko 16 Nov: reusing clips ACROSS reels is fine; never the same frames twice WITHIN one reel
    seen = []
    for s in spec["slides"]:
        if "clip" not in s:
            continue
        a, b = s["start"], s["start"] + s["dur"] * s.get("speed", 1.0)
        for f, a2, b2 in seen:
            if f == s["clip"] and a < b2 and b > a2 and not s.get("punch"):
                raise SystemExit(f"REUSE inside this reel: {s['clip']} {a}-{b} overlaps {a2}-{b2}")
        seen.append((s["clip"], a, b))
    out = ROOT / "out" / spec["id"]; out.mkdir(parents=True, exist_ok=True)
    segs = []
    for i, s in enumerate(spec["slides"]):
        s.setdefault("style", spec.get("style", "frederick"))
        png = out / f"t{i}.png"; seg = out / f"s{i}.mp4"
        if "card" in s:
            text_png({"title": s["card"], "anchor": 0.5, "title_size": 64, "style": s["style"]}, png)
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d={s['dur']}",
                 "-i", str(png), "-filter_complex", "[0][1]overlay=0:0,format=yuv420p",
                 *VENC, "-t", str(s["dur"]), str(seg)])
        else:
            p, c = clip_path(s["clip"])
            if i == 0:  # Aleko 21 Nov HARD: morning-sun placement when his face opens the reel, else centred
                fj = out / "face0.jpg"; _f = None
                try:
                    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s.get("start", 0) + 0.4), "-i", str(p), "-frames:v", "1",
                         "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", str(fj)])
                    o = subprocess.run([str(ROOT / "tools" / "facebox"), str(fj)], capture_output=True, text=True).stdout.split()
                    _f = (max(0.0, float(o[0]) - 0.4 * (float(o[1]) - float(o[0]))), float(o[1])) if len(o) == 2 else None  # 25 Nov: include his hair
                except Exception: pass
                if s.get("face") is not None: _f = tuple(s["face"]) if s["face"] else None
                text_png(hook_stack(s, _f), png)
            else:
                text_png(s, png)
            vf = (TONEMAP + "," if c.get("hdr") else "")
            sp = s.get("speed", 1.0)
            if not ((0.75 if spec.get("beat_synced") else 0.8) <= sp <= 1.0): raise SystemExit(f"speed {sp} not allowed (0.8-1.0 only)")
            if s["dur"] < 3.0: print(f"note: {s['clip']} on screen {s['dur']}s (<3s is fine, general guideline only)")
            fpsf = f"fps={FPS}"  # no interpolation/blending: both made visible waves
            if s.get("crop"):  # [x,y,w,h] fractions of the source, e.g. sky above his head
                cx,cy,cw,ch = s["crop"]; vf += f"crop=iw*{cw}:ih*{ch}:iw*{cx}:ih*{cy},"
            if s.get("rotate"):  # sideways-filmed clip with no rotation metadata: 90 = clockwise, 270 = counter-clockwise
                vf += {90: "transpose=1,", 270: "transpose=2,", 180: "hflip,vflip,"}[s["rotate"]]
            vf += f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{fpsf},setsar=1"
            if sp != 1.0:
                vf = f"setpts=PTS/{sp}," + vf
            if s.get("stab", False):  # OFF by default: vidstab warps read as waves
                trf = str(out / f"stab_{len(segs)}.trf")
                run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s["start"]), "-t", str(round(s["dur"] * sp + 0.05, 3)), "-i", str(p),
                     "-vf", f"vidstabdetect=shakiness=6:accuracy=15:result={trf}", "-f", "null", "-"])
                vf = f"vidstabtransform=input={trf}:smoothing=40:zoom=4:optzoom=0," + vf
            if s.get("punch"):  # filtered reuse: punch-in
                z = 1 + s["punch"]
                vf += f",scale=iw*{z}:ih*{z},crop={W}:{H}"
            if s.get("grade"):
                vf += "," + s["grade"]
            if s.get("still"):
                raise SystemExit("still/frame-zoom is BANNED (Aleko, 15 Nov). Use a real clip.")
            if False:
                fr = out / f"still_{len(segs)}.png"
                svf = (TONEMAP + "," if c.get("hdr") else "")
                if s.get("crop"):
                    cx,cy,cw,ch = s["crop"]; svf += f"crop=iw*{cw}:ih*{ch}:iw*{cx}:ih*{cy},"
                svf += f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2}"
                run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s["start"]), "-i", str(p), "-frames:v", "1", "-vf", svf, str(fr)])
                nfr = int(s["dur"] * FPS) + 2; zz = float(s["still"])
                vf = (f"zoompan=z='1+{zz}*on/{nfr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={nfr}:s={W}x{H}:fps={FPS},setsar=1")
                srcargs = ["-loop", "1", "-t", str(s["dur"] + 0.1), "-i", str(fr)]
            else:
                srcargs = ["-ss", str(s["start"]), "-t", str(round(s["dur"] * s.get("speed", 1.0) + 0.05, 3)), "-i", str(p)]
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", *srcargs,
                 "-i", str(png), "-filter_complex", f"[0:v]{vf}[v];[v][1]overlay=0:0,format=yuv420p",
                 "-an", "-t", str(s["dur"]), *VENC, str(seg)])
        segs.append(seg)
    lst = out / "list.txt"; lst.write_text("".join(f"file '{s}'\n" for s in segs))
    joined = out / "joined.mp4"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    dur = sum(s["dur"] for s in spec["slides"])
    wipe = ["-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact",
            "-flags:v", "+bitexact", "-flags:a", "+bitexact"]
    # silent track so IG accepts it; add the song in-app
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-display_rotation", "0", "-i", str(joined), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", *wipe, str(out / "post.mp4")])
    if spec.get("music"):
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-display_rotation", "0", "-i", str(joined), "-ss", str(spec.get("music_start", 0)),
             "-stream_loop", "-1", "-i", str(ROOT / spec["music"]), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
             "-af", f"afade=t=out:st={max(dur-1,0)}:d=1", "-t", str(dur), *wipe, str(out / "preview.mp4")])
    # verify metadata wiped
    for f in ["post.mp4", "preview.mp4"]:
        fp = out / f
        if not fp.exists():
            continue
        tags = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags:stream_tags",
                                          "-of", "json", str(fp)], capture_output=True, text=True).stdout)
        found = dict(tags.get("format", {}).get("tags", {}))
        for st in tags.get("streams", []):
            found.update({k: v for k, v in st.get("tags", {}).items() if k not in ("language", "handler_name", "vendor_id")})
        bad = {k: v for k, v in found.items() if k.lower() in ("encoder", "creation_time", "location", "com.apple.quicktime.make",
                                                                "com.apple.quicktime.model", "com.apple.quicktime.location.iso6709")
               or "apple" in k.lower() or "location" in k.lower()}
        if bad:
            raise SystemExit(f"METADATA LEFT in {f}: {bad}")
    for x in out.glob("s*.mp4"): x.unlink()
    for x in out.glob("t*.png"): x.unlink()
    joined.unlink(); lst.unlink()
    # usage log
    log = [x for x in json.load(open(ROOT / "usage_log.json")) if x["reel"] != spec["id"]]
    for s in spec["slides"]:
        if "clip" in s:
            log.append({"file": s["clip"], "start": s["start"], "end": round(s["start"] + s["dur"] * s.get("speed", 1.0), 2),
                        "reel": spec["id"], "family": spec.get("family", spec["id"])})
    json.dump(log, open(ROOT / "usage_log.json", "w"), indent=1)
    print("done", out, f"{dur:.1f}s")


if __name__ == "__main__":
    for sp in sys.argv[1:]:
        render(sp)
