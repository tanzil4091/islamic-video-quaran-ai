"""Make a "daily ayah" image: Arabic (Uthmani) + Bangla translation.

Examples
    python make_ayah_image.py --ayah 2:255
    python make_ayah_image.py --daily                 # next ayah in sequence
    python make_ayah_image.py --ayah 94:5 --handle "@MyQuranPage"
    python make_ayah_image.py --list-translations bn

Output goes to ./output: a PNG (1080x1350, Facebook/Instagram portrait)
and a matching caption .txt ready to post.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

from quran_source import (DEFAULT_BANGLA_EDITION, TOTAL_AYAHS, Ayah, get_ayah,
                          list_editions)

ROOT = Path(__file__).parent
FONT_AR = ROOT / "fonts" / "NotoNaskhArabic-Regular.ttf"
FONT_BN = ROOT / "fonts" / "NotoSansBengali-Regular.ttf"
OUT_DIR = ROOT / "output"

W, H = 1080, 1350
MARGIN = 110                       # text margin from the canvas edge
BG_TOP, BG_BOTTOM = (11, 61, 46), (5, 30, 23)
GOLD = (212, 175, 95)
WHITE = (250, 248, 240)
CREAM = (232, 224, 200)
MUTED = (170, 190, 175)

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def bn_num(n: int | str) -> str:
    return str(n).translate(BN_DIGITS)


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


def _fit(ayah: Ayah, box_w: int, box_h: int):
    """Find the largest font sizes where Arabic + translation fit the box."""
    for ar_size in range(76, 29, -2):
        bn_size = max(24, round(ar_size * 0.58))
        f_ar = ImageFont.truetype(str(FONT_AR), ar_size)
        f_bn = ImageFont.truetype(str(FONT_BN), bn_size)
        ar_lines = _wrap(ayah.arabic, f_ar, box_w, **AR_LAYOUT)
        bn_lines = _wrap(ayah.translation, f_bn, box_w, **BN_LAYOUT)
        ar_lh, bn_lh = round(ar_size * 1.95), round(bn_size * 1.6)
        gap = 70
        total = len(ar_lines) * ar_lh + gap + len(bn_lines) * bn_lh
        if total <= box_h:
            return f_ar, f_bn, ar_lines, bn_lines, ar_lh, bn_lh, gap, total
    raise ValueError(
        f"Ayah {ayah.key} is too long for one image ({len(ayah.arabic.split())} words). "
        "Pick another ayah or split it across a carousel.")


# ---------------------------------------------------------------- drawing

def _background() -> Image.Image:
    img = Image.new("RGB", (W, H))
    px = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        px.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, W - 40, H - 40], radius=28, outline=GOLD, width=3)
    d.rounded_rectangle([54, 54, W - 54, H - 54], radius=20, outline=GOLD, width=1)
    return img


def _ornament(d: ImageDraw.ImageDraw, cy: int, half: int = 160):
    cx = W // 2
    d.line([(cx - half, cy), (cx - 18, cy)], fill=GOLD, width=2)
    d.line([(cx + 18, cy), (cx + half, cy)], fill=GOLD, width=2)
    d.polygon([(cx, cy - 10), (cx + 10, cy), (cx, cy + 10), (cx - 10, cy)], fill=GOLD)


def render(ayah: Ayah, handle: str = "") -> Image.Image:
    if not features.check("raqm"):
        sys.exit("Pillow was built without libraqm, so Arabic/Bangla will not shape "
                 "correctly. Install it: see README 'Setup'.")

    img = _background()
    d = ImageDraw.Draw(img)

    # Header: Arabic surah name
    f_head = ImageFont.truetype(str(FONT_AR), 44)
    d.text((W // 2, 120), ayah.surah_name_ar, font=f_head, fill=GOLD, anchor="mm", **AR_LAYOUT)
    _ornament(d, 185)

    # Body, vertically centred between header and footer
    top, bottom = 230, H - 230
    f_ar, f_bn, ar_lines, bn_lines, ar_lh, bn_lh, gap, total = _fit(ayah, W - 2 * MARGIN, bottom - top)
    y = top + (bottom - top - total) // 2
    for line in ar_lines:
        d.text((W // 2, y + ar_lh // 2), line, font=f_ar, fill=WHITE, anchor="mm", **AR_LAYOUT)
        y += ar_lh
    _ornament(d, y + gap // 2, half=90)
    y += gap
    for line in bn_lines:
        d.text((W // 2, y + bn_lh // 2), line, font=f_bn, fill=CREAM, anchor="mm", **BN_LAYOUT)
        y += bn_lh

    # Footer: reference, translation credit, page handle
    _ornament(d, H - 205)
    f_ref = ImageFont.truetype(str(FONT_BN), 34)
    f_small = ImageFont.truetype(str(FONT_BN), 22)
    ref = f"সূরা {ayah.surah_name_en} · {bn_num(ayah.surah)}:{bn_num(ayah.ayah)}"
    d.text((W // 2, H - 158), ref, font=f_ref, fill=GOLD, anchor="mm", **BN_LAYOUT)
    d.text((W // 2, H - 112), f"অনুবাদ: {ayah.translation_name}", font=f_small, fill=MUTED, anchor="mm", **BN_LAYOUT)
    if handle:
        d.text((W // 2, H - 80), handle, font=f_small, fill=MUTED, anchor="mm", **BN_LAYOUT)
    return img


def caption(ayah: Ayah, hashtags: str = "#Quran #কুরআন #DailyAyah") -> str:
    return (
        f"{ayah.arabic}\n\n"
        f"{ayah.translation}\n\n"
        f"— সূরা {ayah.surah_name_en} ({ayah.surah_meaning_en}), আয়াত {bn_num(ayah.ayah)} "
        f"[{ayah.key}]\n"
        f"অনুবাদ: {ayah.translation_name}\n\n"
        f"{hashtags}\n"
    )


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
    p.add_argument("--translation", default=DEFAULT_BANGLA_EDITION, help="edition id (default bn.bengali)")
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
