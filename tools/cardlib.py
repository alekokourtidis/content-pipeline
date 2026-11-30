#!/usr/bin/env python3
"""cardlib: editorial cards on top of tools/pharma_cards.py / pharma_cards2.py build().
Module settings (override before calling build, or pass kwargs):
  FOOTER   footer string, left (default pharma one)
  PHOTODIR directory (relative to repo root, or absolute) holding photos <key>.jpg/.png
  BG       None = black page (old look); a colour string e.g. "#efedeb" = full-bleed page background (no black bars)
  COLOR    True = keep photo colour (skip convert('L'))
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance
ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920; CY0, CH = 288, 1152; PH = 640
PANEL = "#efedeb"; INK = "#141414"; GREY = "#8a8785"
F = ROOT / "fonts/dl"
FOOTER = "WHAT BIG PHARMA DOESN'T WANT YOU TO KNOW"
HANDLE = ""  # Aleko 25 Nov HARD: never his name or handle in slide text (was "@alekokourtidis")
PHOTODIR = "stickers/library/pharma2"
BG = PANEL  # Aleko 24 Nov: never black bars
COLOR = False

def wrap(d, t, f, mw):
    out, cur = [], ""
    for w in t.split():
        x = (cur + " " + w).strip()
        if d.textlength(x, font=f) <= mw or not cur: cur = x
        else: out.append(cur); cur = w
    return out + ([cur] if cur else [])

def find_photo(key, photodir=None):
    pd = Path(photodir or PHOTODIR); pd = pd if pd.is_absolute() else ROOT / pd
    for ext in (".jpg", ".jpeg", ".png"):
        if (pd / (key + ext)).exists(): return pd / (key + ext)
    if Path(key).exists(): return Path(key)
    raise FileNotFoundError(f"{key} in {pd}")

def build(i, key, a, b, fy, lines, outp, N, footer=None, photodir=None, bg="default", color=None, crop=None, handle=None, badge=None):
    bg = BG if bg == "default" else bg
    color = COLOR if color is None else color
    im = ImageOps.exif_transpose(Image.open(find_photo(key, photodir)))
    im = im.convert("RGB") if color else im.convert("L")
    if crop:
        c0, c1, c2, c3 = crop; im = im.crop((int(c0 * im.width), int(c1 * im.height), int(c2 * im.width), int(c3 * im.height)))
    sc = max(W / im.width, PH / im.height); im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    top = int((im.height - PH) * fy); im = im.crop(((im.width - W) // 2, top, (im.width - W) // 2 + W, top + PH))
    if color:
        im = ImageEnhance.Contrast(ImageOps.autocontrast(im, cutoff=0.5)).enhance(1.04)
    else:
        im = ImageOps.autocontrast(im, cutoff=1); im = ImageEnhance.Contrast(im).enhance(1.08)
    fr = Image.new("RGB", (W, H), bg or "black"); fr.paste(Image.new("RGB", (W, CH), bg or PANEL), (0, CY0)); fr.paste(im.convert("RGB"), (0, CY0))
    d = ImageDraw.Draw(fr)
    mono = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 17)
    cnt = badge or f"{i+1:02d} / {N:02d}"; tw = d.textlength(cnt, font=mono)  # badge: e.g. a year on story reels (no numbering, rule 159)
    d.rectangle((28, CY0 + 28, 28 + tw + 28, CY0 + 28 + 40), fill=(20, 20, 20)); d.text((42, CY0 + 38), cnt, font=mono, fill="#dddddd")
    rf = ImageFont.truetype(str(F / "PlayfairDisplay.ttf"), 92); rf.set_variation_by_name("Regular")
    itf = ImageFont.truetype(str(F / "PlayfairDisplay-Italic.ttf"), 92)
    try: itf.set_variation_by_name("Regular")
    except Exception: pass
    bf = ImageFont.truetype(str(F / "PlayfairDisplay.ttf"), 30); bf.set_variation_by_name("Regular")
    y = CY0 + PH + 44; x = 56
    d.text((x, y), a + (" " if b else ""), font=rf, fill=INK); x2 = x + d.textlength(a + (" " if b else ""), font=rf); d.text((x2, y), b, font=itf, fill=INK)
    y += 128
    for p in lines:
        for ln in wrap(d, p, bf, W - 112): d.text((56, y), ln, font=bf, fill="#2a2a2a"); y += 42
        y += 14
    assert y < CY0 + CH - 70, (key, y)
    fy_ = CY0 + CH - 46
    d.text((56, fy_), footer or FOOTER, font=mono, fill=GREY)
    h = handle or HANDLE; d.text((W - 56 - d.textlength(h, font=mono), fy_), h, font=mono, fill=GREY)
    fr.save(outp)
