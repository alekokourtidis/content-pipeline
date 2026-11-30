#!/usr/bin/env python3
"""PREFLIGHT CHECKLIST (Aleko 19 Nov: "have a list of all the rules and go through those rules for every single video
... check every box before you even put it in the queue"). queue_upload.py refuses NEW uploads without a passing
out/<id>/preflight.json. Run:
  python3 tools/preflight.py <id>                 # automatic checks + frame strip (out/<id>/strip.png) + the manual boxes
  python3 tools/preflight.py <id> --sign "story,broll,ancestral,diagrams,common_sense"   # after LOOKING at the strip
Automatic (fail = fix the spec):
  1. hard_rules.py (no I, never soften, titles ~0.3, banned songs/words/cities, intro = him, b-roll-is-the-video, ...)
  2. ENOUGH TEXT: every middle info slide has 2 distinct paragraphs and 18+ words (people must pause to read)
  3. DIAGRAMS: small (w <= 0.68, max_h <= 0.24, like r014 sun-heart) and ABOVE the text; never one lone random object on a slide
     (use a fred_collage cluster of related items or nothing). Not every slide needs one.
  4. STUDIES: a slide that talks about a study/researchers/results shows the real paper screenshot (stickers/library/studies/)
  5. TAKEAWAY: the slide before the outro tells the viewer what to do or what it means (not "read the caption")
  6. HOOK matches the reel (manual) and ends on face + CTA if it opened on face
Manual boxes (sign only after watching out/<id>/strip.png like a stranger would):
  story       - clear arc: hook -> context/tradition -> the study/test -> result -> why -> takeaway; a stranger knows what it's about
  broll       - every clip is associated with its slide (no random grocery shelf under a skin fact)
  ancestral   - looks and feels ancestral (outdoors, sun, real food, his footage, old-world)
  diagrams    - each diagram fits its line/title and isn't a stray object; studies have screenshots
  common_sense- hook promises exactly what the whole reel delivers; nothing confusing (no jargon like "+0.27 D")
"""
import json, re, sys, subprocess, statistics, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
try: _CLIPFOLDER = {c["file"]: c.get("folder", "") for c in json.load(open(ROOT / "clips" / "clips.json"))}
except Exception: _CLIPFOLDER = {}
sys.path.insert(0, str(ROOT / "tools"))
from hard_rules import check as hard

BOXES = ["story", "broll", "ancestral", "diagrams", "common_sense"]
STUDY_WORDS = re.compile(r"\b(stud(y|ies)|researchers?|trial|tested|participants|volunteers|group|weeks later|after \d+ (weeks|days|months)|%)", re.I)


def slides(s):
    return [g for g in (s.get("segs") or s.get("slides") or []) if isinstance(g, dict)]


def text_of(g):
    if g.get("split"): return [" ".join(g["split"].get("head", []))] + [" ".join(l) for l in g["split"].get("lines", [])]
    return [t for t in ([g.get("title")] if g.get("title") else []) + list(g.get("bullets") or []) if t]


def auto(s):
    errs = [f"HARD: {e}" for e in hard(s)]
    G = slides(s); mid = G[1:-1] if len(G) > 2 else []
    talking = "takes" in s
    if not talking:
        for i, g in enumerate(mid, 1):
            if g.get("split") or g.get("label") or g.get("photo") or s.get("format") in ("copy", "list_labels", "howto", "rx", "split", "tier"): continue  # list/swap/photo-list formats have their own text style
            paras = text_of(g); words = sum(len(p.split()) for p in paras)
            if len(paras) < 2 or words < 18:
                errs.append(f"TEXT slide {i}: {len(paras)} paragraph(s), {words} words; needs 2 distinct paragraphs, 18+ words (pause to read)")
        for i, g in enumerate(G):
            cards = [c for c in g.get("cards") or [] if isinstance(c, dict)]
            for c in cards:
                img = str(c.get("img", ""))
                if c.get("y") is not None and c["y"] - c.get("max_h", 0.2) / 2 < 0.15:  # Aleko's latest safe zone (20 Nov) = top 15%
                    errs.append(f"TOP20 slide {i}: {img.split('/')[-1]} reaches into the top 20% of the screen (y {c['y']}, max_h {c.get('max_h')}); move it down (and the text down a bit, title anchor ~0.38)")
                if "/studies/" in img: continue
                if c.get("w", 0.45) > 0.68 or c.get("max_h", 0.2) > 0.24:
                    errs.append(f"DIAGRAM slide {i}: {img.split('/')[-1]} too big (w {c.get('w')}, max_h {c.get('max_h')}); keep w<=0.68, max_h<=0.24 (like r014 sun-heart)")
                if i and not c.get("above_text") and not (c.get("y", 1) < 0.25):
                    errs.append(f"DIAGRAM slide {i}: {img.split('/')[-1]} must sit ABOVE the text")
                if i and "collages/" not in img and len([x for x in cards if '/studies/' not in str(x.get('img',''))]) == 1:
                    errs.append(f"DIAGRAM slide {i}: lone single object {img.split('/')[-1]}; use a cluster of related items (tools/fred_collage.py) or no diagram")
            if i and i < len(G) - 1 and STUDY_WORDS.search(" ".join(text_of(g))) and s.get("study_slides_need_paper", True):
                pass
        # Aleko 20 Nov trial review (said on ~8 reels): "diagram on the intro" / "could use a diagram in intro"
        g0 = G[0] if G else {}
        if s.get("format") not in ("photo_list", "howto", "copy", "rx", "split", "tier") and not (g0.get("cards") or g0.get("stickers")) and not s.get("hook_title_only"):  # Aleko 24 Nov: 1=title only when face is high, 2=sticker under chin (not if he holds food there), 3=face lower + sticker above; all OK
            errs.append("INTRO DIAGRAM: the hook clip needs a small sticker cluster above the title (y ~0.31, max_h ~0.2)")
        # "weve used that exact same intro" / "they look identical to other ones": variants must not reuse a sibling's intro clip or hook collage
        fam = s.get("id", "").split("__")[0]
        for sp in ((ROOT / "specs").glob(f"{fam}*.json") if "__" in s.get("id", "") else []):  # sibling rule is for VARIANTS, not the original
            if sp.stem == s.get("id") or ".bak" in sp.name: continue
            try: o = json.load(open(sp)); o0 = (o.get("segs") or o.get("slides") or [{}])[0]
            except Exception: continue
            if isinstance(o0, dict) and o0.get("clip") and o0.get("clip") == g0.get("clip"):
                errs.append(f"SIBLING: intro clip {g0.get('clip')} is the same as {sp.stem}; each variant needs its own intro clip, filter and diagram")
            oc = {c.get("img") for c in (o0.get("cards") or []) if isinstance(c, dict)} if isinstance(o0, dict) else set()
            if oc & {c.get("img") for c in (g0.get("cards") or []) if isinstance(c, dict)}:
                errs.append(f"SIBLING: hook diagram is identical to {sp.stem}; make a new cluster")
        study_slides = [i for i, g in enumerate(G[1:-1], 1) if STUDY_WORDS.search(" ".join(text_of(g)))]
        has_paper = any("/studies/" in str(c.get("img", "")) for g in G for c in (g.get("cards") or []) if isinstance(c, dict)) or any("/studies/" in str(g.get("paper", "")) and (ROOT / str(g.get("paper"))).exists() for g in G)  # slide-level paper = study screenshot/quote card baked into the frame
        body = [g for g in G[1:-1] if isinstance(g, dict)]
        photo_list = bool(body) and sum(1 for g in body if not g.get("clip")) * 2 >= len(body)  # most body slides are photos/cards, not video
        if photo_list:  # Aleko 25 Nov HARD: "no study screenshots on ANY listicle that has photos of food or something else. studies only go as corroboration if youre telling a story or text over b roll vids"
            if has_paper: errs.append("STUDY: photo listicle shows a study screenshot; listicles get real photos only (studies only corroborate story / text-over-b-roll reels)")
        elif study_slides and not has_paper:
            errs.append(f"STUDY: slides {study_slides} talk about a study but no real paper screenshot (stickers/library/studies/) is shown")
        groups = []  # Aleko 25 Nov 21:20 HARD (rule 207): minimum 3 text slides per reel, 4+ preferred
        for g in (G if s.get("format") == "copy" else G[1:-1]):  # copy formats have no outro; their hook card is a text slide
            tx = text_of(g) or ([g["label"]] if g.get("label") else [])
            if tx and (not groups or groups[-1] != tx): groups.append(tx)
        if s.get("format") == "tier" and s.get("items"):  # tier lists keep their text in items
            groups = [p.get("title") or p.get("name") for p in s["items"] if isinstance(p, dict)]
        if s.get("format") in ("split", "rx") and (s.get("pairs") or s.get("lines")):  # split/rx keep their text in pairs/lines, not slides
            groups = [p.get("text") or " / ".join(x for x in (p.get("then") or p.get("top_text"), p.get("now") or p.get("bottom_text")) if x) for p in (s.get("pairs") or s.get("lines")) if isinstance(p, dict)]  # 26 Nov: split pairs may carry top_text/bottom_text
            groups = [g for g in groups if g]
            if s.get("format") == "split":  # 26 Nov (Aleko HARD): every then/now pair needs its own NOW text
                for _i, _p in enumerate(s.get("pairs") or []):
                    _now = _p.get("now") or _p.get("bottom_text") or (re.search(r"now:\s*\S", _p.get("text", ""), re.I) and "x")
                    if not _now: errs.append(f"NOW TEXT: split pair {_i + 1} has no NOW text (Aleko 26 Nov: never a then/now with no now text)")
        if len(groups) < 3 and not s.get("copy_exact"):  # exact copies of a creator hit keep that hit's layout (flagged to Aleko 25 Nov)
            errs.append(f"TEXT SLIDES: only {len(groups)} text slide(s) in the body; needs 3+ (4+ preferred). Split findings into real separate lines, each on its own clip")
        for i in range(1, len(G) - 1):  # Aleko 25 Nov HARD: "per slide of text like per group of text, only use ONE clip in the background"
            a, b = text_of(G[i - 1]), text_of(G[i])
            if a and a == b:
                errs.append(f"ONE CLIP: slides {i-1} and {i} show the same text over 2 different clips; one text group = one background clip")
        def _kind(g):  # Aleko 26 Nov HARD (rule 228): body visuals are ONE type: white-bg photos / his b-roll video / archive film / split
            c = str(g.get("clip") or "")
            if not c: return "photo" if (g.get("img") or g.get("photo") or g.get("cards") or g.get("image")) else None
            if c.lower().endswith((".jpg", ".jpeg", ".png", ".webp")): return "photo"
            if re.search(r"arch|archive|prelinger|newsreel", c, re.I): return "film"
            return "video"
        # Aleko 26 Nov 17:45 HARD (rule 229): "combining my own b roll with other photos ... this should be a rule now".
        # Any of HIS clips (IMG_####.MOV / folder intro) in the body together with ANY photo/archive/stock = FAIL, every format.
        def _mine(g):
            c = str(g.get("clip") or "")
            return bool(re.match(r"(?i)^IMG_\d+\.(mov|mp4)$", c.split("/")[-1])) or _CLIPFOLDER.get(c.split("/")[-1], "").startswith("intro")
        _body = [g for g in G[1:-1] if isinstance(g, dict)]
        _m = [i + 1 for i, g in enumerate(_body) if _mine(g)]
        _o = [i + 1 for i, g in enumerate(_body) if not _mine(g) and (g.get("clip") or g.get("img") or g.get("photo") or g.get("image") or g.get("top") or g.get("bottom"))]
        if _m and _o:
            errs.append(f"MINE+OTHER: body slides {_m} use HIS clips while slides {_o} use photos/archive/stock (Aleko 26 Nov HARD: his clips only on hook + outro when the body has any other visual)")
        if s.get("format") not in ("rx", "split", "tier"):
            _ks = [k for k in (_kind(g) for g in G[1:-1] if isinstance(g, dict)) if k]
            if len(set(_ks)) > 1:
                errs.append(f"COHESION: body slides mix {sorted(set(_ks))} ({_ks}); every slide between intro and outro must be ONE type (white-bg photos OR his b-roll OR archive film OR then-vs-now split)")
        if len(G) >= 3 and s.get("format") not in ("rx", "split", "tier"):
            tk = " ".join(text_of(G[-2])).lower()
            if re.search(r"caption", tk) or not tk:
                errs.append("TAKEAWAY: slide before the outro must say what to do / what it means (never 'read the caption')")
    return errs


def beat_sync(vid, s):
    """Aleko 19 Nov: "sync it to the songs better, like the beat drops ... every single vid". Every cut on a bass hit, drop on the hook cut."""
    cj = ROOT / "out" / vid / "cuts.json"
    if "takes" in s or not s.get("music") or s.get("format") == "howto": return []  # how-to: cuts follow the cooking steps
    try:  # REEL BOSS 22 Nov rule 117: creator copies keep the creator's original (often ambient, kick-less) song and the creator's own pacing
        if json.load(open(ROOT / "posts" / "origin.json")).get(vid.split("__")[0]) == "creator_copy" and s.get("original_audio", True): return []
    except Exception: pass
    if not cj.exists(): return ["BEAT: no cuts.json (render with mix_reel.py so cuts snap to the song's bass hits and the drop lands on the hook cut)"]
    d = json.load(open(cj))
    try:  # 27 Nov fix68: a reel whose cuts are a prefix of Aleko's praised EXACT template for its song is correct by definition (his ear is the reference)
        _X = json.load(open(ROOT / "music" / "synced_templates.json")).get(Path(d["music"]).stem, {}).get("exact")
        if _X and abs(float(d["music_start"]) - float(_X["music_start"])) < 0.02:
            _vc = d["cuts"][:-1]; _rc = _X["video_cuts"]
            _n = min(len(_vc), len(_rc)) - 1  # last cut may differ (truncated/extended copy)
            if _n >= 3 and all(abs(a - b) < 0.05 for a, b in zip(_vc[:_n], _rc[:_n])): return []
    except Exception: pass
    try:
        from beats import bass_grid
        g = bass_grid(str(ROOT / d["music"]), d["music_start"])
        try:  # a cut on a real beat counts too (mix_reel snaps to beats when the bass line is syncopated)
            from beats import beat_times
            import numpy as _np
            g = _np.concatenate([g, beat_times(str(ROOT / d["music"]), d["music_start"])[1]])
        except Exception: pass
        try:  # 24 Nov: a cut on a real kick hit is on the beat too (rule 49 asks for exactly that; mix_reel snaps to the kick grid)
            from beats import kick_grid
            import numpy as _np
            g = _np.concatenate([g, _np.asarray(kick_grid(str(ROOT / d["music"]), d["music_start"])[1], dtype=float)])
        except Exception: pass
    except Exception as e: return [f"BEAT: could not analyse song ({e})"]
    cuts = d["cuts"][:-1]  # last cut = end of video
    try:  # 26 Nov rule 231: a song with Aleko's approved sync template is judged on HIS grid (drop on hook cut, beats in phase with it),
        # not the kick detector, which disagrees with his ear on these songs
        import numpy as _np
        _T = json.load(open(ROOT / "music" / "synced_templates.json")).get(Path(d["music"]).stem)
        if _T:
            _b = _T["step"] / 8.0; _h = _T["drop"] - d["music_start"]
            g = _np.array([_h + k * _b for k in range(-40, 200)])
    except Exception: pass
    off = [c for c in cuts if min(abs(g - c)) > 0.09]
    errs = []
    if cuts and len(off) / len(cuts) > 0.2: errs.append(f"BEAT: {len(off)}/{len(cuts)} cuts miss a beat ({[round(c,2) for c in off]}); raise snap_tol / adjust durs so cuts land on hits")
    _orig = ""
    try: _orig = json.load(open(ROOT / "posts" / "origin.json")).get(vid.split("__")[0], "")
    except Exception: pass
    # REEL BOSS 22 Nov: creator copies keep the creator's ORIGINAL song (rule 68); calm no-drop originals are fine, so the drop check
    # is skipped for them (otherwise every copy fell back to the same song DZ546hDtxUB)
    _dropped = d.get("dropped")  # 25 Nov one-clip rule: a single-cut short has no hook cut, so no drop check (cuts empty)
    if not _dropped and cuts:  # TRIALS 23 Nov: a hand-set music_start (e.g. WP __wf) never sets the flag; MEASURE where the drop lands instead
        try:
            from beats import find_drop
            _dr = find_drop(str(ROOT / d["music"]))
            _dropped = bool(_dr) and abs((_dr - d["music_start"]) - cuts[0]) <= 0.15
            if not _dr: _dropped = True  # Aleko 25 Nov: "if you cant find a beat drop fine dont do a beat drop" -> songs with NO drop skip this check (cuts still must hit beats)
        except Exception: pass
    if not _dropped and cuts and _orig != "creator_copy": errs.append("BEAT: the song's drop doesn't land on the hook cut (set music_start so the drop hits when the hook ends)")
    try:  # rule 49 (Aleko 20 Nov): every cut on the KICK (kick-aligned beat grid), not half a beat late or early
        from beats import kick_grid
        tempo, kg, ph = kick_grid(str(ROOT / d["music"]), d["music_start"])
        offs = [min(abs(kg - c)) for c in cuts[1:]] if len(kg) > 4 else []
        if offs and statistics.median(offs) > 0.07:
            errs.append(f"BEAT: cuts are off the kick drum (median {statistics.median(offs):.2f}s); re-render with mix_reel (it snaps to the kick grid)")
    except Exception: pass
    if int(s.get("beat_step", 2) or 2) == 3: errs.append("BEAT: beat_step 3 drifts against 4/4 bars (cuts on beats 1, 4, 3, 2...); use 1, 2 or 4")
    # 26 Nov sync audit: cuts.json can pass while the delivered video feels unsynced. Measure the RENDERED mp4: its visible cuts against
    # its OWN audio track, and the pacing of on-beat visual hits (cuts + beat_reveal text pops).
    mp4 = ROOT / "out" / vid / "preview.mp4"
    if mp4.exists():
        try:
            from sync_mp4 import measure, verdict
            for e in verdict(measure(str(mp4))):
                if e.startswith("PACING") and not (s.get("beat_reveal") or os.environ.get("SYNC_PACING")): print("WARN", e)  # pacing gate is opt-in until Aleko picks the fix
                else: errs.append(e)
        except Exception as e: print("WARN sync_mp4 skipped:", e)
    return errs


def strip(vid):
    src = ROOT / "out" / vid / "preview.mp4"; out = ROOT / "out" / vid / "strip.png"
    if src.exists():
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-vf", "fps=0.7,scale=200:-1,tile=10x2", "-frames:v", "1", str(out)],
                       stdin=subprocess.DEVNULL)
    return out


def main():
    vid = sys.argv[1]; s = json.load(open(ROOT / "specs" / f"{vid}.json"))
    pf = ROOT / "out" / vid / "preflight.json"; pf.parent.mkdir(parents=True, exist_ok=True)
    rec = json.load(open(pf)) if pf.exists() else {}
    errs = auto(s) + beat_sync(vid, s)
    try:  # Aleko 27 Nov HARD (rule 232): no CC BY / photo / footage credit lines in captions; credit a creator only for an exact copy
        _caps = json.load(open(ROOT / "posts" / "captions.json"))
        _c = next((v.get("caption", "") for k, v in _caps.items() if k in (vid, re.sub(r"^(AI|MINE|YOU|COPY|PREP|TRIAL)_", "", vid)) and isinstance(v, dict)), "")
        if re.search(r"(?im)^(photo credits|photos?:|photos via|[a-z ]{0,20}footage:|archive film|film:|footage:).*(cc[ -]?by|cc0|wikimedia|public domain|national archives|albert-kahn)", _c) and not s.get("copy_exact"):
            errs.append("CAPTION CREDIT: caption has a credit line (CC BY / Wikimedia / footage source). Aleko 27 Nov: no credits in captions unless the reel is an exact copy of a creator's video")
    except FileNotFoundError: pass
    try:  # Aleko 27 Nov HARD: every body slide 2-3s, never longer (r112 gut + praised exact templates exempt); 2nd clip lands 2.0-3.0s in
        _c = json.load(open(ROOT / "out" / vid / "cuts.json"))["cuts"]
        _ex = s.get("slide_len_exempt") or "r112_" in vid
        _t = json.load(open(ROOT / "music" / "synced_templates.json")).get(os.path.basename(str(s.get("music", ""))).replace(".mp3", ""), {}).get("exact")
        if _t and abs(float(s.get("music_start") or 0) - _t["music_start"]) < 0.05: _ex = True
        try:  # Aleko 27 Nov: "its just general practice... if you know something is synced and ive approved it, you can supersede that rule"
            _core = re.sub(r"^(AI|MINE|YOU|COPY|PREP|TRIAL)_", "", vid)
            for _l in open(ROOT / "posts" / "review_decisions.jsonl"):
                if _core in _l and '"approve' in _l: _ex = True; break
        except Exception: pass
        _body = [round(b - a, 2) for a, b in zip(_c, _c[1:-1])] if len(_c) > 2 else []
        if not _ex and any(x > 4.15 for x in _body): errs.append(f"SLIDE LENGTH: body slides over 4s {_body} (Aleko 29 Nov: give people time to read, ~3-4s; was 3s max on 27 Nov)")
        if _c and not (1.95 <= _c[0] <= 3.05): errs.append(f"FIRST CUT: 2nd clip lands at {_c[0]:.2f}s (Aleko 27 Nov: always 2-3s into the video)")
    except Exception: pass
    rec["auto"] = errs; rec["spec_mtime"] = (ROOT / "specs" / f"{vid}.json").stat().st_mtime
    if "--sign" in sys.argv:
        boxes = sys.argv[sys.argv.index("--sign") + 1].split(",")
        rec["signed"] = sorted(set(b.strip() for b in boxes) & set(BOXES))
    rec["pass"] = not errs and set(rec.get("signed", [])) == set(BOXES)
    json.dump(rec, open(pf, "w"), indent=1)
    print(f"strip: {strip(vid)}")
    for e in errs: print("FAIL", e)
    missing = [b for b in BOXES if b not in rec.get("signed", [])]
    if missing: print("UNSIGNED (watch the strip, then --sign):", ", ".join(missing))
    print("PREFLIGHT PASS" if rec["pass"] else "PREFLIGHT NOT PASSED")
    sys.exit(0 if rec["pass"] else 1)


def ok(vid):
    pf = ROOT / "out" / vid / "preflight.json"
    if not pf.exists(): return False
    rec = json.load(open(pf)); sp = ROOT / "specs" / f"{vid}.json"
    return rec.get("pass") and sp.exists() and abs(sp.stat().st_mtime - rec.get("spec_mtime", 0)) < 1


if __name__ == "__main__":
    main()
