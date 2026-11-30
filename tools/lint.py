"""Pre-render check: every rule Aleko has given that a machine can test.
render.py calls check(spec) and refuses to render on any ERROR.
When he gives new feedback that is testable, ADD A CHECK HERE (that is how the engine learns).
"""
import json, re, sys
from collections import Counter

BANNED = [  # vague / AI / colloquial phrasings he has rejected
    r"\bthe point is\b", r"if we can learn anything", r"\bthe catch\b", r"fast fuel",
    r"\bran (about )?\d+ minutes shorter", r"\bsimplified\b", r"here'?s the thing",
    r"what if i told you", r"skin cancer", r"follow for part 2", r"—",  # em dash
]

def check(spec):
    errs, warns = [], []
    S = spec["slides"]
    for i, s in enumerate(S):
        txt = " ".join([s.get("title") or ""] + s.get("bullets", []))
        for b in BANNED:
            if re.search(b, txt, re.I): errs.append(f"slide {i}: banned phrase /{b}/ in: {txt[:70]}")
        if s.get("anchor", 0.47) < 0.25: errs.append(f"slide {i}: text anchor {s.get('anchor')} puts text in the top 20% of the screen (Aleko rule: never; grazing hair is fine, covering face is not)")
        if s.get("anchor", 0.47) > 0.55 and s.get("title"): errs.append(f"slide {i}: text anchor {s.get('anchor')} too low (Aleko: text goes above the head ~0.25, or just below it / mid-screen ~0.5, never lower)")
        if s.get("still"): errs.append(f"slide {i}: still/frame-zoom is banned")
        sp = s.get("speed", 1.0)
        if not 0.8 <= sp <= 1.0: errs.append(f"slide {i}: speed {sp} outside 0.8-1.0")
        if s.get("cta_end"): errs.append(f"slide {i}: no separate follow/CTA clip at the end")
        if any("follow for more" in b.lower() for b in s.get("bullets", [])):
            warns.append(f"slide {i}: 'Follow for more' line (darkness shipped without one)")
        if i == len(S) - 1 and "follow for more" in (s.get("title") or "").lower():
            continue  # his follow-clip ending (wanted again from 16 Nov)
        if i == 0 or spec.get("style") == "wilks":  # list reels: item title + why line, no paragraph/layout rules
            if i == 0 and not s.get("title"): errs.append("hook slide needs a title")
            if spec.get("style") == "wilks" and 0 < i < len(S) - 1 and not s.get("sub"):
                errs.append(f"slide {i}: list item needs a one-line WHY under it")
            continue
        if s["dur"] < 3.0: warns.append(f"slide {i}: {s['dur']}s < 3s (guideline only)")
        nb = len(s.get("bullets", []))
        if nb != 2: errs.append(f"slide {i}: {nb} paragraphs, rule is 2 per clip")
        if not s.get("center"): errs.append(f"slide {i}: text must be centered ('center': true)")
        if s.get("width", 0.8) > 0.72: errs.append(f"slide {i}: text column too wide ({s.get('width')}), use 0.70")
        if s["clip"] in BUSY_CLIPS and s.get("cards"):
            errs.append(f"slide {i}: {s['clip']} is a busy clip, no stickers/diagrams over it (Aleko 16 Nov)")
        nw = sum(len(b.split()) for b in s.get("bullets", []))
        if nw < 30: errs.append(f"slide {i}: only {nw} words, he wants enough text that people pause to read (30+)")
        elif nw < 38: warns.append(f"slide {i}: {nw} words, on the light side (honey slides run ~40)")
        for c in s.get("cards", []):
            if not (c.get("above_text") or c.get("below_text")): errs.append(f"slide {i}: card must sit above or below text ('above_text': true)")
            if c.get("w", 0.45) > 0.7: errs.append(f"slide {i}: card too big (w {c['w']})")
        for b in s.get("bullets", []):
            if re.match(r"^(their|they|it|this)\b", b, re.I) and i > 0:
                warns.append(f"slide {i}: paragraph starts with '{b.split()[0]}', would a stranger know who that is?")
    subs = Counter(s.get("sub") for s in S if s.get("sub") and not s["sub"].startswith(("(", "\u201c", "\""))) if spec.get("style") != "wilks" else Counter()
    for k, v in subs.items():
        if v > 1: errs.append(f"source line repeated {v}x: {k} (show it once)")
    if len(subs) > 1: warns.append(f"{len(subs)} studies cited; default is ONE (he asked why 2)")
    if len(subs) > 2: errs.append(f"{len(subs)} studies cited, max 2")
    # never a sticker cut from his own footage (Aleko, repeated 16 Nov): cards/ = frames of his clips
    for i, s in enumerate(S):
        for c in s.get("cards", []):
            if c["img"].startswith("cards/"): errs.append(f"slide {i}: {c['img']} is a frame of his own video, use real stickers of the thing instead")
    # same sticker image on more than one slide (he: 'you repeat the same images')
    import os
    root = __file__.rsplit("/tools/", 1)[0] + "/"
    seen = {}
    for i, s in enumerate(S):
        for c in s.get("cards", []):
            sc = root + c["img"][:-4] + ".layers.json"
            parts = json.load(open(sc)) if os.path.exists(sc) else [c["img"]]
            for p in set(parts):
                if p in seen and seen[p] != i: errs.append(f"slide {i}: sticker {p.split('/')[-1]} already used on slide {seen[p]}")
                seen.setdefault(p, i)
    # repeated sentence shapes read as AI (he rejected 4 of 6 list lines for this)
    alltxt = " ".join(" ".join(s.get("bullets", []) + [s.get("sub") or ""]) for s in S).lower()
    for pat in ["instead of", "for centuries", "for all of history", "like people", "the way"]:
        n = alltxt.count(pat)
        if n > 1: warns.append(f"'{pat}' used {n}x across the reel, vary the sentence shape")
    # a reel is EITHER a why/story reel OR a recipe, never both (Aleko 16 Nov, coffee reel)
    if spec.get("kind") != "recipe" and re.search(r"\b(my recipe|cups? of|\d+ cups?|tbsp|tsp|whisk|freeze|stir every|preheat)\b", alltxt):
        errs.append("recipe steps inside a why reel: pick one (set spec kind='recipe' if it IS a recipe)")
    # reserved clips (Aleko 16 Nov): tibetan shop ONLY in a tibetan-shop reel; ask_first never without his OK
    for i, s in enumerate(S):
        r = RESERVED.get(s.get("clip"))
        if r == "tibetan_shop" and spec.get("topic") != "tibetan_shop": errs.append(f"slide {i}: {s['clip']} is Tibetan-shop footage, only for a tibetan_shop reel")
        if r == "ask_first" and not spec.get("aleko_ok_" + s["clip"]): errs.append(f"slide {i}: {s['clip']} is reserved, ASK ALEKO first (then set aleko_ok_<clip>: true)")
    # Aleko 19 Nov: "no weird environment b-roll drone clips, cut those entirely" (downloaded YT landscape/drone/sunrise/fog)
    for i, s in enumerate(S):
        if str(s.get("clip", "")).startswith("YT_") and s["clip"] not in ("YT_wM2z_bees_comb.mp4", "YT_Gm3t_milk_hut.mp4", "YT_Gm3t_milk_fill.mp4", "YT_UlfN_marrow_bone_crosscut_board.mp4"):
            errs.append(f"slide {i}: {s['clip']} is downloaded landscape/drone b-roll, BANNED by Aleko 19 Nov; use his own footage")
    # Aleko 19 Nov: songs he called horrific/joke audio. Never again. (files moved to music/_banned)
    if any(b in str(spec.get("music", "")) for b in ("C9VrWGyPeOW",)):
        errs.append(f"song {spec.get('music')} is BANNED by Aleko (joke audio)")
    clips = Counter(s["clip"] for s in S)
    face = [s["clip"] for s in S if s["clip"] in FACE_CLIPS]
    if len(face) > 2: errs.append(f"his face appears {len(face)}x (max 2: start and end)")
    return errs, warns

try:
    FACE_CLIPS = {c["file"] for c in json.load(open(__file__.rsplit("/tools/", 1)[0] + "/clips/clips.json")) if c.get("folder") == "intro"}
    RESERVED = {c["file"]: c["reserved"] for c in json.load(open(__file__.rsplit("/tools/", 1)[0] + "/clips/clips.json")) if c.get("reserved")}
    BUSY_CLIPS = {c["file"] for c in json.load(open(__file__.rsplit("/tools/", 1)[0] + "/clips/clips.json")) if c.get("busy")}
except Exception:
    FACE_CLIPS = set(); BUSY_CLIPS = set(); RESERVED = {}

if __name__ == "__main__":
    e, w = check(json.load(open(sys.argv[1])))
    for x in w: print("WARN ", x)
    for x in e: print("ERROR", x)
    print("OK" if not e else f"{len(e)} errors")
