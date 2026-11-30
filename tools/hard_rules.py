#!/usr/bin/env python3
"""HARD rules from Aleko that ALWAYS run, even with LINT=0 (lint.py also has older style checks that
LINT=0 skips). Every renderer (render.py, mix_reel.py, talk_reel.py) calls enforce(spec) and refuses to render.
When Aleko gives a rule a machine can test, add it HERE so we stop going back and forth.
  python3 tools/hard_rules.py specs/<id>.json [...]     # check specs by hand
"""
import json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))

# Aleko 19 Nov: "the 'I' comes once i have authority" / "less about me and more about what other people can do"
FIRST_PERSON = re.compile(r"\b(i|i'm|im|i've|i'd|i'll|my|me|mine|myself)\b", re.I)
FP_OK = set()
try: FP_OK = {k for k, v in json.load(open(ROOT / "posts/first_person_ab.json")).items() if v == "I"}  # the A/B "I" arm
except Exception: pass
FP_OK = FP_OK | {"r1050_goata"}  # 22 Nov: Aleko dictated this hook word for word
FP_OK = FP_OK | {"r200_free_habits"}  # 24 Nov: Aleko dictated the outro "What am I missing? Follow for more"

# Aleko 19 Nov: "never back down or soften your positioning ... conceding does not help at all"
SOFTEN = [r"more research", r"not proven", r"isn'?t proven", r"\bmay help\b", r"\bmight\b", r"to be fair", r"doesn'?t mean", r"does not mean", r"no human (trial|study)", r"not measured", r"\ban association\b",
          r"in moderation", r"talk to your doctor", r"consult", r"results vary", r"correlation", r"not a cure", r"\bcaveat\b",
          r"\bto be clear\b", r"\bnot saying\b", r"everyone is different", r"small study", r"small trial", r"early findings", r"just \d+ (people|adults|participants)", r"only \d+ (people|adults|participants)", r"preliminary", r"\bmay be\b", r"\bcould be\b"]
# standing rules: never God/religion/deities, never "great-grandparents", no cholesterol, no "see a doctor"
RELIGION = [r"\bgods?\b", r"\bchurch\b", r"\bbible\b", r"\bjesus\b", r"\bdeit(y|ies)\b", r"great.?grandparents?", r"cholesterol", r"see a doctor", r"\bfolks?\b"]
# Aleko 19 Nov: "dont say in boston"
CITIES = [r"\bboston\b", r"\bcambridge\b", r"\bmassachusetts\b", r"\bnew england\b"]  # Aleko 20 Nov: ONLY block where he lives (privacy). Other cities are fine (e.g. "researchers in Prague").  # 20 Nov: "Researchers in Prague" slipped through
# Aleko 19 Nov: downloaded drone/landscape b-roll banned (these stock close-ups are allowed)
YT_OK = ("YT_wM2z_bees_comb.mp4", "YT_Gm3t_milk_hut.mp4", "YT_Gm3t_milk_fill.mp4", "YT_UlfN_marrow_bone_crosscut_board.mp4")
BANNED_SONGS = ("De6CooLTfup", "C9VrWGyPeOW", "DZVQAPJK2rD", "DcH2rmSM91K", "C8pXGWUtorS", "DexERV4Pn1N")  # DexERV4Pn1N: voiceover "this is my night time routine to optimize" (Aleko 20 Nov: never again)  # C8pXGWUtorS: "BAN the sound" (r020 jam v2, 20 Nov)  # DcH2rmSM91K: banned 19 Nov on r073 T3  # "HORRIFIC ... like a joke audio"
try:  # 25 Nov: also every song listed under music/songs.json "_banned" (DdnZ0Z-TSi0 slipped through twice)
    import json as _j, pathlib as _pl
    BANNED_SONGS = tuple(set(BANNED_SONGS) | set(_j.load(open(_pl.Path(__file__).resolve().parent.parent / 'music' / 'songs.json')).get('_banned', {}).keys()))
except Exception: pass


def texts(seg):
    out = [seg.get("title") or "", seg.get("text") or ""] + list(seg.get("bullets") or [])
    for c in seg.get("cards") or []:
        if isinstance(c, dict): out += [c.get("text") or "", c.get("caption") or ""]
    return [t for t in out if t]


def check(spec):
    errs = []
    sid = spec.get("id", "?")
    segs = [s for s in (spec.get("slides") or spec.get("segs") or []) if isinstance(s, dict)]
    talking = "takes" in spec
    lines = [(i, t) for i, s in enumerate(segs) for t in texts(s)]
    if talking: lines = [(0, spec.get("hook") or "")] + [(0, spec.get("closer") or "")]

    for i, t in lines:
        if sid not in FP_OK and FIRST_PERSON.search(t.replace("’", "'")):
            errs.append(f"slide {i}: first person in on-screen text (no 'I/my/me' until he has authority): {t[:70]}")
        for b in SOFTEN:
            if re.search(b, t, re.I): errs.append(f"slide {i}: softening/conceding /{b}/ (never back down): {t[:70]}")
        for b in RELIGION:
            if b == r"cholesterol" and spec.get("cholesterol_ok"): continue  # Aleko 29 Nov dictated "It lowers your good cholesterol" (r375 trans fat): per-reel exception only
            if re.search(b, t, re.I): errs.append(f"slide {i}: banned topic/word /{b}/ (no religion, no great-grandparents, no cholesterol): {t[:70]}")
        for b in CITIES:
            if re.search(b, t, re.I): errs.append(f"slide {i}: city name /{b}/ (never reveal where Aleko lives): {t[:70]}")
        if "—" in t: errs.append(f"slide {i}: em dash: {t[:70]}")

    for i, s in enumerate(segs):
        a = s.get("anchor")
        if s.get("title") and a is not None and not 0.2 <= a <= 0.42 and not (spec.get("style") in ("frederick", "wilks") and i > 0) and not (i > 0 and s.get("center") and 0.2 <= a <= 0.6) and not ((s.get("below_face") or s.get("hook_free")) and 0.42 < a <= 0.65):  # Aleko 20 Nov: centered text on non-hook slides is OK; below_face=true lets a hook sit under his chin when his face fills the top (never cover his face)  # list item labels sit mid-screen by design
            errs.append(f"slide {i}: title anchor {a}; titles sit ~75% up the screen (anchor 0.28-0.32), never top 20%, never low")
        c = str(s.get("clip", ""))
        if c.startswith("YT_") and c not in YT_OK:
            errs.append(f"slide {i}: {c} is downloaded landscape/drone b-roll (banned)")

    if talking and spec.get("music"):
        errs.append("talking reel has music (Aleko: no music on talking reels)")
    m = str(spec.get("music", ""))
    if any(b in m for b in BANNED_SONGS): errs.append(f"song {m} is BANNED (joke audio)")
    if m:
        try:
            songs = json.load(open(ROOT / "music/songs.json"))
            if songs.get(Path(m).stem, {}).get("approved") is False:
                errs.append(f"song {m} not approved yet (new songs need Aleko's OK)")
        except Exception: pass

    # Aleko 20 Nov: diagrams centered (flagged "off center" on 7 reels)
    for i, s in enumerate(segs):
        for c in (s.get("cards") or []):
            if isinstance(c, dict) and not c.get("side_ok") and abs(float(c.get("x", 0.5)) - 0.5) > 0.05:
                errs.append(f"slide {i}: diagram {str(c.get('img',''))[-40:]} is off center (x {c.get('x')}); center it at x 0.5 above the text")
    # Aleko 19 Nov: "where the b roll IS the video, NO diagrams" (stock cutouts on footage that already shows the subject)
    if not talking:  # Aleko 20 Nov: no exemptions, r033 included
        from broll_is_video import is_food
        for i, s in enumerate(segs):
            if is_food(str(s.get("clip", ""))) and not s.get("diagram_ok"):  # diagram_ok: Aleko asked for a diagram here (anatomy/mechanism, not a cutout of the thing on screen)
                bad = [c for c in (s.get("cards") or []) + (s.get("stickers") or [])
                       if "stickers/library" in (u := str(c.get("img", c) if isinstance(c, dict) else c)) and "/studies/" not in u and "paper" not in u]
                if bad: errs.append(f"slide {i}: stock cutout over footage that already shows the subject (b-roll IS the video)")
    # Aleko 19 Nov (REEL BOSS): clip-level rules
    try:
        _c = json.load(open(ROOT / "clips/clips.json"))
        if isinstance(_c, dict) and "clips" in _c: _c = _c["clips"]
        if isinstance(_c, list): _c = {x.get("file"): x for x in _c}
    except Exception: _c = {}
    def meta(k):
        v = _c.get(k) or _c.get(k.replace(".MOV", ".mov")) or _c.get(k.replace(".mov", ".MOV")) or {}
        return v if isinstance(v, dict) else {}
    def villain(k):
        m = meta(k); f = str(m.get("folder", "")); t = " ".join(m.get("topics") or []).lower()
        return f.endswith("/slop") or f.endswith("/grocery_labels") or any(w in t for w in ("processed food", "seed oil", "slop", "junk"))
    # "never EVER use the bad videos as b roll ... unless its specifically a before/after like healthy food vs not healthy"
    premise = re.search(r"sell you|they call .*bad|they say .*bad|would buy|never buy|instead|vs\\.?\\b|swap", " ".join(t for _, t in lines), re.I)
    if not spec.get("before_after") and not premise:  # villain/swap reels: the bad clips ARE the point
        for i, s in enumerate(segs):
            c = str(s.get("clip", ""))
            about_bad = re.search(r"seed oil|canola|corn oil|soybean|vegetable oil|crisco|margarine|processed|ultra.?processed|junk|sugar|syrup|pastr|cake|cereal|snack|bars?\\b|candy|soda|label|ingredient|additive|dye|preservative|slop|fake|cheap|gumm|popcorn|chips|energy drink|juice drink|sell you|instead|would buy|never buy|microwave|fried|fast food", " ".join(texts(s)), re.I)
            if c and villain(c) and not s.get("contrast") and not about_bad:  # 19 Nov: fine when the slide is ABOUT the bad thing
                errs.append(f"slide {i}: {c} is 'bad food' footage used as background b-roll; only allowed when the slide is about that bad thing or a before/after")
    # "intro clip always me ... not of the meat"
    if segs and not talking and sid.split("__")[0] not in ("r033_told_you_dangerous",) and not spec.get("faceless_ok"):
        c0 = str(segs[0].get("clip", ""))
        m0 = meta(c0); is_him = m0.get("folder") == "intro" or m0.get("aleko_in_shot") or m0.get("me_no") or "selfie" in str(m0.get("action", "")).lower() or "aleko" in json.dumps(m0).lower() or re.search(r"\bhim\b", str(m0.get("action", "")) + str(m0.get("subjects", "")))
        if spec.get("food_intro"): is_him = True  # Aleko 22 Nov rule 115: a "why eat more X" reel may open on his clip of that food
        if c0 and str(m0.get("folder", "")).startswith("broll") and not is_him:
            errs.append(f"slide 0: intro clip {c0} ({meta(c0).get('folder')}) is not him; the hook clip must be Aleko (clips folder 'intro')")
    # REEL BOSS 19 Nov: a clip shorter than start+dur makes the video end before the audio (r074 cut out early)
    for i, s in enumerate(segs):
        m = meta(str(s.get("clip", ""))); L = m.get("duration")
        if L and s.get("dur") and float(s.get("start", 0)) + float(s["dur"]) * float(s.get("speed", 1) or 1) > float(L) + 0.05:
            errs.append(f"slide {i}: {s.get('clip')} is {L}s but slide needs start {s.get('start',0)} + {s['dur']}s; pick a longer clip or shorten")
    # Aleko 22 Nov: clips with a steady window (clips.json good_start/good_end) must not use the shaky part
    for i, s in enumerate(segs):
        m = meta(str(s.get("clip", "")))
        if m.get("good_start") is not None and m.get("good_end") is not None and s.get("dur"):
            _st = float(s.get("start", 0) or 0); _en = _st + float(s["dur"]) * float(s.get("speed", 1) or 1)
            _wins = m.get("good_windows") or [[m["good_start"], m["good_end"]]]
            if not any(_st >= float(a) - 1e-6 and _en <= float(b) + 0.05 for a, b in _wins):
                errs.append(f"slide {i}: {s.get('clip')} uses the shaky part (steady window {m['good_start']}-{m['good_end']}); move start")
    # Aleko 20 Nov: "these random shower clips, only use if it specifically relates to the video" (Spartan study slide sat on an outdoor shower)
    SHOWER_OK = re.compile(r"shower|bath|tub|soak|epsom|towel|soap|shampoo|hair|deodorant|bathroom|wash|rinse|skin care|toothpaste|floss|laundry|detergent|cleaner|propolis|magnesium", re.I)
    for i, s in enumerate(segs):
        m = meta(str(s.get("clip", ""))); blob = (json.dumps(m.get("subjects", "")) + json.dumps(m.get("topic_tags", "")) + str(m.get("folder", ""))).lower()
        if ("shower" in blob or "bathroom" in blob or "bathtub" in blob) and not SHOWER_OK.search(" ".join(texts(s)) + " " + sid):
            errs.append(f"slide {i}: {s.get('clip')} is a shower/bath clip but the slide isn't about showers/bathing; use b-roll that matches the line")
    for i, s in enumerate(segs):  # clips.json avoid:true (upside down, mislabeled, rejected) never render
        if meta(str(s.get("clip", ""))).get("avoid"): errs.append(f"slide {i}: {s.get('clip')} is marked avoid in clips.json ({str(meta(str(s.get('clip',''))).get('notes',''))[-80:]})")
    if segs and meta(str(segs[0].get("clip", ""))).get("no_intro"):  # Aleko 26 Nov: "never use that vid for intros"
        errs.append(f"slide 0: {segs[0].get('clip')} is marked no_intro in clips.json (Aleko: never use it as an intro)")
    # Aleko 20 Nov trial review: CTA wording. "follow for more calm is a terrible cta never say that again"
    for i, s in enumerate(segs):
        for t in texts(s):
            m = re.search(r"follow (along )?for more ([^.!\n]*)", t, re.I)
            if m and m.group(2).strip() and not re.search(r"ancestral|greekmaxxing|real food|primal health|ancient healing|health around the world", m.group(2), re.I):  # Aleko 29 Nov added: primal health, ancient healing, health around the world; bare "Follow for more" OK
                errs.append(f"slide {i}: CTA 'follow for more {m.group(2)}'; use 'Follow for more ancestral health' (or greekmaxxing for Greek reels)")
    # "video 3 is bad because its slowed down of me running, never do that"
    for i, s in enumerate(segs):
        m = meta(str(s.get("clip", "")))
        if float(s.get("speed", 1) or 1) < 0.95:  # Aleko: NO slow-mo, ever (was: only running clips)
            errs.append(f"slide {i}: {s.get('clip')} is slowed to {s.get('speed')}x; NO slow-mo ever (Aleko). Use a longer clip/start instead")
    # "never do that"
    # "never put two orange juice drinking clips that are so similar back to back"
    for i in range(1, len(segs)):
        a, b = meta(str(segs[i-1].get("clip", ""))), meta(str(segs[i].get("clip", "")))
        _cont = segs[i-1].get("clip") == segs[i].get("clip") and abs(float(segs[i].get("start", 0) or 0) - float(segs[i-1].get("start", 0) or 0) - float(segs[i-1].get("dur", 0) or 0)) < 0.35  # Aleko 24 Nov: one outro clip, two text beats = the SAME shot continuing, not a repeat
        if a and b and a.get("action") and a.get("action") == b.get("action") and a.get("setting") == b.get("setting") and not _cont:
            errs.append(f"slides {i-1}-{i}: near-identical clips back to back ({a.get('action')}); pick a different shot")
    # Aleko 20 Nov (r079 slop reel): "the text is not good it keeps moving around". The same text carried across cuts must stay in ONE spot.
    G2 = [g for g in (spec.get("segs") or spec.get("slides") or []) if isinstance(g, dict)]
    for i in range(1, len(G2)):
        a, b = G2[i - 1], G2[i]
        if a.get("title") and a.get("title") == b.get("title") and any(a.get(k) != b.get(k) for k in ("anchor", "size", "width", "title_size", "below_face")):
            errs.append(f"slides {i-1}-{i}: the same title '{str(a.get('title'))[:40]}' jumps position/size between cuts; keep repeated text in one spot")
    # Aleko 21 Nov: "a clip is too short or too long (all should be about the same length), the last clip cta is too long".
    if not spec.get("hook_free") and spec.get("format") != "copy":
        # a "slide" = consecutive segs carrying the same text (rule 70 split shots count as ONE slide)
        _key = lambda g: (g.get("title"), str(g.get("sub")), str(g.get("bullets")), str(g.get("text")), g.get("label"))
        groups = []
        for i, g in enumerate(G2[1:-1], 1):
            if not g.get("dur"): continue
            if groups and _key(G2[groups[-1][0]]) == _key(g) and groups[-1][-1] == i - 1: groups[-1].append(i)
            else: groups.append([i])
        gd = [(grp[0], sum(float(G2[j]["dur"]) for j in grp)) for grp in groups]
        ds = sorted(d for _, d in gd)
        if len(ds) >= 3:
            med = ds[len(ds) // 2]
            for i, d in gd:
                if d > med * 1.4 or d < med * 0.6:
                    errs.append(f"slide {i}: {d:.2f}s vs typical {med:.2f}s; keep middle clips about the same length (split long text, merge or extend short ones)")
        # Aleko 21 Nov: "the last list of the reels is too long and wrong font": the last numbered item looks exactly like the others.
        import re as _re
        nums = [g for g in G2 if _re.match(r"\s*\d+[.)]", str(g.get("title") or ""))]
        if len(nums) >= 3:
            a, b = nums[-2], nums[-1]
            for k in ("box", "size", "title_size", "font", "anchor", "photo"):
                va, vb = (bool(a.get(k)), bool(b.get(k))) if k == "photo" else (a.get(k), b.get(k))  # photo lists: every photo differs; only the slide type must match
                if va != vb: errs.append(f"list: last item '{str(b.get('title'))[:30]}' has a different {k} ({b.get(k)} vs {a.get(k)}); it must look exactly like the others")
            if any(b.get(k) for k in ("sub", "bullets", "text")) and not any(a.get(k) for k in ("sub", "bullets", "text")): errs.append("list: last item carries extra paragraph text the others don't have")
            if a.get("dur") and b.get("dur") and abs(float(b["dur"]) - float(a["dur"])) > 0.35: errs.append(f"list: last item lasts {float(b['dur']):.2f}s vs {float(a['dur']):.2f}s; same duration as the others")
        # Aleko 21 Nov: "for intro outro, walking in the sun etc our more recent ones are a LOT better". Him-on-camera open/close = Nov 15+ footage.
        try:
            _C = {x["file"]: x for x in json.load(open(Path(__file__).resolve().parent.parent / "clips/clips.json"))}
            for _pos, _g in (("intro", G2[0]), ("outro", G2[-1])):
                _c = _C.get(_g.get("clip") or "")
                if _c and _c.get("folder") == "intro" and (_c.get("captured") or "9999") < "2026-11-15" and not _g.get("aleko_picked"):  # aleko_picked: he chose this clip himself
                    errs.append(f"{_pos}: {_g.get('clip')} was filmed {_c.get('captured')}; intro/outro of him must be his recent footage (filmed Nov 15+)")
        except Exception: pass
        if len(G2) >= 3:
            o = G2[-1]
            ct = " ".join(str(o.get(k) or "") for k in ("title", "sub", "text")).split()
            if len(ct) > 7 and not spec.get("cta_dictated"): errs.append(f"outro: CTA is {len(ct)} words; keep it short (max 7, e.g. 'Follow for more ancestral health')")  # 26 Nov: cta_dictated = Aleko dictated a longer CTA word for word (r1012)
            if o.get("box") in ("hook", "serif"): errs.append("outro: leftover white-box label on the outro (box hook/serif); the outro CTA is plain text")
            if o.get("dur") and float(o["dur"]) > 3.2: errs.append(f"outro: {float(o['dur']):.1f}s; outro is ~2.6s (rule 76), set end_with_song off")
    try:  # rule 111 (22 Nov): no song in more than 2 recent reels (23 reels shared one template song and the queue blocked them)
        import time as _t, glob as _g
        _m = spec.get("music"); _fam = sid.split("__")[0]
        _me = Path(__file__).resolve().parent.parent / "specs" / f"{sid}.json"
        if _m and not spec.get("format") == "copy" and (not _me.exists() or _t.time() - os.stat(_me).st_birthtime < 3 * 86400):
            _n = set()
            for _f in _g.glob(str(Path(__file__).resolve().parent.parent / "specs" / "*.json")):
                if _t.time() - os.stat(_f).st_birthtime > 3 * 86400: continue  # only reels CREATED in the last 3 days (new builds); old families' re-renders keep their songs
                _st = Path(_f).stem
                if _st.split("__")[0] == _fam: continue
                try:
                    if json.load(open(_f)).get("music") == _m: _n.add(_st.split("__")[0])
                except Exception: pass
            if len(_n) >= 4: print(f"WARNING rule 111: song {_m} is already used by {len(_n)} other new reels ({', '.join(sorted(_n)[:4])}); the queue blocks same-song neighbours, so pick a different song", file=sys.stderr)  # warning, not a block: song reuse is spread across the whole queue
    except Exception: pass
    try:  # rule 113 (Aleko 23 Nov: "tag all the ones with me in it with a number and make sure youre not being too repetitive")
        import me_clips as _mc
        _idx = _mc.me_index(); _mine = [c for c in _mc.spec_clips(spec) if c in _idx]
        if _mine and not spec.get("format") == "copy":
            _wu = _mc.window_uses(sid, with_start=True); _own = _mc.spec_clip_starts(spec)  # 22 Nov Aleko: "move it forward or back a second ... so its not EXACTLY the same" -> only same-shot reuse counts
            _sp = ROOT / "specs" / f"{sid}.json"
            import time as _tm
            _new = (not _sp.exists()) or _tm.time() - os.stat(_sp).st_birthtime < 2 * 86400  # new builds: block. Re-renders of older queued reels: warn until the queue is rebalanced (23 Nov)
            for _c in _mine:
                _o = sorted({v for v, st in _wu.get(_c, []) if any(abs(st - s0) < _mc.SAME_SHOT for s0 in _own.get(_c, [0.0]))})
                if len(_o) >= _mc.MAX_USES:
                    (lambda m: print("WARNING rule 113: " + m, file=sys.stderr))(f"clip #{_idx[_c]['me_no']} ({_c}) is already in {len(_o)} reels at the same start point (within {_mc.SAME_SHOT:.0f}s) posting within 10 days of this one ({', '.join(_o[:3])}); max {_mc.MAX_USES}. Shift the start by 1s+ or pick a green/orange clip: python3 tools/me_clips.py")
    except Exception as _e: print(f"WARNING rule 113 check skipped: {_e}", file=sys.stderr)
    return errs



def text_amount(spec):
    """Aleko 22 Nov (said many times): MORE TEXT. Every body slide = 2 paragraphs, ~25+ words."""
    if spec.get("format") in ("photo_list", "split", "rx", "case_file", "tier", "copy", "howto", "list") or spec.get("text_light"): return []
    try:
        if json.load(open(Path(__file__).resolve().parent.parent / "posts" / "origin.json")).get(spec.get("id", "").split("__")[0]) == "creator_copy": return []
    except Exception: pass
    segs = spec.get("segs") or spec.get("slides") or []
    if len(segs) < 3 or any("items" in g for g in segs): return []
    errs, prev = [], None
    for i, g in enumerate(segs[1:-1], 1):
        paras = [str(b) for b in (g.get("bullets") or []) if str(b).strip()]
        if g.get("sub"): paras.append(str(g["sub"]))
        if g.get("text"): paras += [x for x in str(g["text"]).split("\n\n") if x.strip()]
        key = (g.get("title"), tuple(paras))
        if key == prev: continue
        prev = key
        words = len(" ".join(paras).split())
        if not paras: continue
        if len(paras) < 2 or words < 25:
            errs.append(f"slide {i}: only {len(paras)} paragraph(s), {words} words. Aleko: MORE TEXT, every body slide needs 2 paragraphs (~25+ words): the claim + the proof/detail")
    return errs


def cropped_cards(spec):
    """Aleko 22 Nov: 'I never want to see a cropped diagram or half diagram ever again.' A sticker whose opaque pixels run
    into an edge of its PNG (but isn't a full rectangular photo card) was cut off: fail."""
    from PIL import Image
    root = Path(__file__).resolve().parent.parent; errs = []; seen = set()
    for i, g in enumerate(spec.get("segs") or spec.get("slides") or []):
        for c in g.get("cards") or []:
            f = c.get("img")
            if not f or f in seen or c.get("photo_strip"): continue  # photo_strip: a row of whole rectangular photos (straight edges are photo borders), verified by eye
            seen.add(f)
            try: im = Image.open(root / f)
            except Exception: continue
            if im.mode != "RGBA": continue
            a = im.getchannel("A")
            _bb = a.getbbox()  # 22 Nov: padding a cut sticker with transparent margin doesn't un-cut it; measure the object itself
            if _bb: a = a.crop(_bb)
            w, h = a.size; px = a.load()
            def frac(pts):  # longest CONTIGUOUS opaque run along the edge, as a fraction (a straight cut = long run)
                best = cur = 0
                for x, y in pts:
                    cur = cur + 1 if px[x, y] > 128 else 0; best = max(best, cur)
                return best / max(1, len(pts))
            edges = [frac([(x, 0) for x in range(0, w, 2)]), frac([(x, h - 1) for x in range(0, w, 2)]),
                     frac([(0, y) for y in range(0, h, 2)]), frac([(w - 1, y) for y in range(0, h, 2)])]
            if all(e > 0.9 for e in edges):  # full rectangular card: fine if it's a real photo/study card, NOT a sticker flattened onto white
                rgb = im.convert("RGB"); W_, H_ = rgb.size; P = rgb.load()
                border = [P[x, 0] for x in range(0, W_, 4)] + [P[x, H_ - 1] for x in range(0, W_, 4)] + [P[0, y] for y in range(0, H_, 4)] + [P[W_ - 1, y] for y in range(0, H_, 4)]
                if sum(1 for p_ in border if min(p_) > 238) / max(1, len(border)) > 0.85 and not c.get("study_card") and not c.get("white_bg_ok"):
                    errs.append(f"slide {i}: sticker {f} sits on a WHITE BOX (flattened onto white). Use transparent, complete pieces (Aleko: no boxes, no cut-offs)")
                continue
            bad = [n for n, e in zip(("top", "bottom", "left", "right"), edges) if e > 0.22]
            if bad: errs.append(f"slide {i}: sticker {f} is CUT OFF at the {'/'.join(bad)} edge (object touches the PNG border). Use a complete sticker (re-cut with tools/grid_keycut.py or regenerate)")
    return errs


def talking_hook(spec):
    """Aleko 22 Nov: never use an intro/outro clip where he is talking."""
    try:
        C = {x["file"]: x for x in json.load(open(Path(__file__).resolve().parent.parent / "clips/clips.json"))}
    except Exception: return []
    segs = spec.get("segs") or spec.get("slides") or []
    errs = []
    for pos, g in (("hook", segs[0] if segs else {}), ("outro", segs[-1] if segs else {})):
        c = C.get(g.get("clip") or "", {})
        if re.search(r"\btalk|speak|says|talking", json.dumps([c.get("action"), c.get("notes"), c.get("subjects")]).lower()) or c.get("talking"):
            errs.append(f"{pos}: {g.get('clip')} shows him TALKING; never use talking clips as intro/outro (Aleko 22 Nov)")
    return errs


def no_grade_on_him(spec):
    """Aleko 23 Nov: never color-grade/filter his own clips (archive film may be darkened behind text)."""
    return [f"seg {i}: {g.get('clip')} has a color grade '{str(g.get('grade'))[:30]}'; never filter Aleko's own clips (rule 155)"
            for i, g in enumerate(spec.get("segs") or spec.get("slides") or [])
            if isinstance(g, dict) and str(g.get("clip", "")).upper().startswith("IMG_") and g.get("grade") and not g.get("aleko_ok_grade")]  # aleko_ok_grade: he asked for a subtle filter (e.g. winner variants, 23 Nov)


def beat_synced(spec):
    """Aleko 23 Nov: every reel's cuts must sync to the music (not creator copies, which keep the original edit)."""
    if spec.get("format") in ("copy",) or spec.get("creator_copy") or spec.get("origin") == "creator_copy": return []
    return [] if spec.get("beat_sync") else ["beat_sync is off: every cut must land on the music beat (rule 163); set \"beat_sync\": true"]


def song_covers(spec):
    """Aleko 23 Nov: 'music is too short and repeats every 5 seconds'. Song (from music_start) must cover the whole reel."""
    import subprocess
    m = spec.get("music"); segs = spec.get("segs") or spec.get("slides") or []
    if not m or not segs: return []
    tot = sum(float(g.get("dur", 0) or 0) for g in segs if isinstance(g, dict))
    try:
        sd = float(subprocess.run(["ffprobe", "-v", "0", "-show_entries", "format=duration", "-of", "csv=p=0", str(Path(__file__).resolve().parent.parent / m)], capture_output=True, text=True).stdout)
    except Exception: return []
    left = sd - float(spec.get("music_start") or 0)
    return [f"song {Path(m).name} has {left:.1f}s from music_start but the reel is {tot:.1f}s: it would loop; pick a longer song (rule 181)"] if tot and left + 0.3 < tot else []


def enforce(spec):
    e = check(spec) + text_amount(spec) + cropped_cards(spec) + talking_hook(spec) + no_grade_on_him(spec) + beat_synced(spec) + song_covers(spec)
    if os.environ.get("VARIETY", "1") != "0" and not spec.get("variety_exempt"):  # variety_exempt: Aleko 27 Nov, recipe reels (one cooking session) e.g. r900. Aleko 21 Nov rules 100-101: no look-alike / same-session b-roll back to back
        try:
            from clip_variety import check as _vc
            e = e + ["b-roll variety: " + x for x in _vc(spec, quiet=True)]
        except SystemExit: raise
        except Exception as _ex: print("variety check skipped:", _ex, file=sys.stderr)
    if e:
        print("HARD RULE FAIL (tools/hard_rules.py):\n  " + "\n  ".join(e), file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    bad = 0
    for p in sys.argv[1:]:
        e = check(json.load(open(p)))
        if e: bad += 1; print(Path(p).stem); [print("  ", x) for x in e]
    print(f"{len(sys.argv) - 1 - bad}/{len(sys.argv) - 1} pass")
