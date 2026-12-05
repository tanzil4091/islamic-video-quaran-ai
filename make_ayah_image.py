"""Make a "daily ayah" image: Arabic (Uthmani) + English (or Bangla) translation.

Examples
    python make_ayah_image.py --ayah 2:255
    python make_ayah_image.py --daily                 # next ayah in sequence
    python make_ayah_image.py --ayah 94:5 --handle "@MyQuranPage"
    python make_ayah_image.py --ayah 2:255 --translation bn.bengali
    python make_ayah_image.py --list-translations en

Output goes to ./output: a PNG (1080x1350, Facebook/Instagram portrait)
and a matching caption .txt ready to post.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

from quran_source import (DEFAULT_ENGLISH_EDITION, TOTAL_AYAHS, Ayah, get_ayah,
                          list_editions)

ROOT = Path(__file__).parent
FONT_AR = ROOT / "fonts" / "NotoNaskhArabic-Regular.ttf"
FONT_BN = ROOT / "fonts" / "NotoSansBengali-Regular.ttf"
OUT_DIR = ROOT / "output"

W, H = 1080, 1350                  # feed post; videos use 1080x1920
MARGIN = 110                       # text margin from the canvas edge
BG_TOP, BG_BOTTOM = (11, 61, 46), (5, 30, 23)
GOLD = (212, 175, 95)
WHITE = (250, 248, 240)
CREAM = (232, 224, 200)
MUTED = (170, 190, 175)

FONT_EN = ROOT / "fonts" / "NotoSans-Regular.ttf"
FONT_EN_BOLD = ROOT / "fonts" / "NotoSans-SemiBold.ttf"
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def bn_num(n: int | str) -> str:
    return str(n).translate(BN_DIGITS)


def is_bangla(ayah: Ayah) -> bool:
    return ayah.translation_edition.startswith("bn.")


# ---------------------------------------------------------------- text layout

def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int, **layout) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and font.getlength(trial, **layout) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


AR_LAYOUT = dict(direction="rtl", language="ar")
BN_LAYOUT = dict(direction="ltr", language="bn")
EN_LAYOUT = dict(direction="ltr", language="en")


def _tr_style(ayah: Ayah):
    """Font file, layout and size ratio for the translation text."""
    if is_bangla(ayah):
        return FONT_BN, BN_LAYOUT, 0.58, 1.6
    return FONT_EN, EN_LAYOUT, 0.55, 1.5


def _fit(ayah: Ayah, box_w: int, box_h: int, max_ar: int = 76):
    """Find the largest font sizes where Arabic + translation fit the box."""
    tr_font, tr_layout, ratio, tr_spacing = _tr_style(ayah)
    for ar_size in range(max_ar, 29, -2):
        tr_size = max(24, round(ar_size * ratio))
        f_ar = ImageFont.truetype(str(FONT_AR), ar_size)
        f_tr = ImageFont.truetype(str(tr_font), tr_size)
        ar_lines = _wrap(ayah.arabic, f_ar, box_w, **AR_LAYOUT)
        tr_lines = _wrap(ayah.translation, f_tr, box_w, **tr_layout)
        ar_lh, tr_lh = round(ar_size * 1.95), round(tr_size * tr_spacing)
        gap = 70
        total = len(ar_lines) * ar_lh + gap + len(tr_lines) * tr_lh
        if total <= box_h:
            return f_ar, f_tr, tr_layout, ar_lines, tr_lines, ar_lh, tr_lh, gap, total
    raise ValueError(
        f"Ayah {ayah.key} is too long for one frame ({len(ayah.arabic.split())} words). "
        "Pick another ayah or split it across slides.")


# ---------------------------------------------------------------- drawing

def _background(w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        px.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, w - 40, h - 40], radius=28, outline=GOLD, width=3)
    d.rounded_rectangle([54, 54, w - 54, h - 54], radius=20, outline=GOLD, width=1)
    return img


def _ornament(d: ImageDraw.ImageDraw, cx: int, cy: int, half: int = 160):
    d.line([(cx - half, cy), (cx - 18, cy)], fill=GOLD, width=2)
    d.line([(cx + 18, cy), (cx + half, cy)], fill=GOLD, width=2)
    d.polygon([(cx, cy - 10), (cx + 10, cy), (cx, cy + 10), (cx - 10, cy)], fill=GOLD)


def render(ayah: Ayah, handle: str = "", size: tuple[int, int] = (W, H),
           reciter_name: str = "", topic: str = "", theme: str = "") -> Image.Image:
    """topic: small label at the very top (e.g. "Business & Trade in the Quran").
    theme: short headline for this ayah, shown under the surah name."""
    if not features.check("raqm"):
        sys.exit("Pillow was built without libraqm, so Arabic will not shape "
                 "correctly. Install it: see README 'Setup'.")
    w, h = size
    cx = w // 2
    tall = h > 1600                  # 9:16 video frame: keep clear of Reels UI
    img = _background(w, h)
    d = ImageDraw.Draw(img)

    # Header: optional topic label, Arabic surah name, optional theme headline
    head_y = 230 if tall else 120
    if topic:
        f_topic = ImageFont.truetype(str(FONT_EN_BOLD), 28)
        d.text((cx, head_y - 75), topic.upper(), font=f_topic, fill=MUTED, anchor="mm", **EN_LAYOUT)
    f_head = ImageFont.truetype(str(FONT_AR), 48 if tall else 44)
    d.text((cx, head_y), ayah.surah_name_ar, font=f_head, fill=GOLD, anchor="mm", **AR_LAYOUT)
    _ornament(d, cx, head_y + 65)
    body_top = head_y + 110
    if theme:
        f_theme = ImageFont.truetype(str(FONT_EN_BOLD), 46 if tall else 38)
        ty = head_y + 140
        for line in _wrap(theme, f_theme, w - 2 * MARGIN, **EN_LAYOUT):
            d.text((cx, ty), line, font=f_theme, fill=GOLD, anchor="mm", **EN_LAYOUT)
            ty += 62 if tall else 52
        body_top = ty + 30

    # Footer lines, in the translation's language
    if is_bangla(ayah):
        ffile, fbold, flay = FONT_BN, FONT_BN, BN_LAYOUT
        ref = f"সূরা {ayah.surah_name_en} · {bn_num(ayah.surah)}:{bn_num(ayah.ayah)}"
        credits = [f"অনুবাদ: {ayah.translation_name}"]
        if reciter_name:
            credits.append(f"তিলাওয়াত: {reciter_name}")
    else:
        ffile, fbold, flay = FONT_EN, FONT_EN_BOLD, EN_LAYOUT
        ref = f"Surah {ayah.surah_name_en} ({ayah.surah_meaning_en}) · {ayah.key}"
        credits = [f"Translation: {ayah.translation_name}"]
        if reciter_name:
            credits.append(f"Recitation: {reciter_name}")
    if handle:
        credits.append(handle)

    foot_top = h - (420 if tall else 205)        # ornament line above the reference
    # Body, vertically centred between header and footer
    top, bottom = body_top, foot_top - 40
    f_ar, f_tr, tr_layout, ar_lines, tr_lines, ar_lh, tr_lh, gap, total = _fit(
        ayah, w - 2 * MARGIN, bottom - top, max_ar=84 if tall else 76)
    y = top + (bottom - top - total) // 2
    for line in ar_lines:
        d.text((cx, y + ar_lh // 2), line, font=f_ar, fill=WHITE, anchor="mm", **AR_LAYOUT)
        y += ar_lh
    _ornament(d, cx, y + gap // 2, half=90)
    y += gap
    for line in tr_lines:
        d.text((cx, y + tr_lh // 2), line, font=f_tr, fill=CREAM, anchor="mm", **tr_layout)
        y += tr_lh

    _ornament(d, cx, foot_top)
    f_ref = ImageFont.truetype(str(fbold), 34)
    f_small = ImageFont.truetype(str(ffile), 24)
    ref_lines = _wrap(ref, f_ref, w - 2 * MARGIN, **flay)
    y = foot_top + 48
    for line in ref_lines:
        d.text((cx, y), line, font=f_ref, fill=GOLD, anchor="mm", **flay)
        y += 46
    y += 4
    for line in credits:
        d.text((cx, y), line, font=f_small, fill=MUTED, anchor="mm", **flay)
        y += 34
    return img


def caption(ayah: Ayah, hashtags: str = "") -> str:
    if is_bangla(ayah):
        hashtags = hashtags or "#Quran #কুরআন #DailyAyah"
        return (f"{ayah.arabic}\n\n{ayah.translation}\n\n"
                f"— সূরা {ayah.surah_name_en} ({ayah.surah_meaning_en}), আয়াত {bn_num(ayah.ayah)} "
                f"[{ayah.key}]\nঅনুবাদ: {ayah.translation_name}\n\n{hashtags}\n")
    hashtags = hashtags or "#Quran #DailyAyah #Islam"
    return (f"{ayah.arabic}\n\n\"{ayah.translation}\"\n\n"
            f"— Surah {ayah.surah_name_en} ({ayah.surah_meaning_en}) {ayah.key}\n"
            f"Translation: {ayah.translation_name}\n\n{hashtags}\n")


# ---------------------------------------------------------------- daily order

def daily_number(start: dt.date, today: dt.date | None = None) -> int:
    """Walk the Quran in order: day 0 = ayah 1, day 1 = ayah 2, ... then repeat."""
    today = today or dt.date.today()
    return (today - start).days % TOTAL_AYAHS + 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ayah", help="surah:ayah like 2:255, or a number 1..6236")
    g.add_argument("--daily", action="store_true", help="pick today's ayah in Quran order")
    g.add_argument("--list-translations", metavar="LANG", help="list translation editions, e.g. bn or en")
    p.add_argument("--start-date", default="2026-12-05", help="day the --daily sequence starts (YYYY-MM-DD)")
    p.add_argument("--translation", default=DEFAULT_ENGLISH_EDITION,
                   help="edition id (default en.sahih; bn.bengali for Bangla)")
    p.add_argument("--handle", default="", help="page name shown at the bottom, e.g. @MyQuranPage")
    a = p.parse_args(argv)

    if a.list_translations:
        for e in list_editions(a.list_translations):
            print(f"{e['identifier']:<22} {e['englishName']}  ({e['name']})")
        return 0

    ref = daily_number(dt.date.fromisoformat(a.start_date)) if a.daily else a.ayah
    ayah = get_ayah(ref, a.translation)

    OUT_DIR.mkdir(exist_ok=True)
    stem = f"ayah_{ayah.surah:03d}_{ayah.ayah:03d}"
    img_path, cap_path = OUT_DIR / f"{stem}.png", OUT_DIR / f"{stem}.txt"
    render(ayah, a.handle).save(img_path, optimize=True)
    cap_path.write_text(caption(ayah), encoding="utf-8")
    print(f"Ayah {ayah.key} ({ayah.surah_name_en})\n  image:   {img_path}\n  caption: {cap_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
