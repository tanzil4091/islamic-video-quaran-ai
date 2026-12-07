"""Animated Quran reels in the "Opening" design, plus matching thumbnails.

    python make_surah_reel.py                                   # Surah Al-Fatiha, one reel
    python make_surah_reel.py --topic topics/business.json --only 4:29 17:35
                                                                # one reel per ayah of a topic

Look: a dawn sky with a rising sun, slowly turning light rays and floating light,
a glass panel with the ayah(s) timed to the recitation, a gold progress bar and an
opening title card in gold calligraphy. Every reel uses the same design; only the
words change (surah or topic title, Arabic word, ayahs, headline).

Short ayahs are recited again until the reel reaches MIN_SECONDS. Text, translation
and audio always come from the verified source (quran_source.py).

Output:
  surah:  output/<slug>/<stem>.mp4, <stem>_thumb.jpg, <stem>.txt
  topic:  output/<topic slug>/NN_SSS_AAA.mp4, ..._thumb.jpg, ....txt
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, features

import reel
from reel import (AR, CREAM, EN, F_ARABIC, F_ARABIC_TITLE, F_HEADLINE, F_TRANSLATION, F_UI,
                  F_UI_MED, FPS, GOLD, H, HOOK, PANEL, TEXT_W, W, WHITE, brand_mark, font,
                  gold_text, hook_line, ornament, shadowed_text, wrap)
from quran_source import DEFAULT_ENGLISH_EDITION, DEFAULT_RECITER, RECITERS, get_audio, get_ayah
from topic_research import load_env

ROOT = Path(__file__).parent
F_ITALIC = ROOT / "fonts" / "Lora-Italic.ttf"

SURAHS = {
    1: dict(slug="al-fatiha", stem="al_fatiha", name="Al-Fatiha", arabic="الفاتحة",
            meaning="The Opening", tagline="The Mother of the Book", ayahs=7,
            hashtags="#Quran #AlFatiha #SurahFatiha #Islam #QuranRecitation #Husary"),
}

INTRO = 1.9           # seconds of title card before the recitation
GAP = 0.35            # silence between ayahs
REPEAT_GAP = 1.0      # silence before a repeated recitation
TAIL = 1.6
MIN_SECONDS = 18.0    # short ayahs are recited again until the reel is this long
MAX_REPEATS = 4
SUN = (W // 2, 1330)  # sun position: rising from behind the first dune

SMALL_WORDS = {"a", "an", "the", "and", "or", "but", "by", "of", "to", "in", "on", "at",
               "for", "with", "from", "is", "as"}


def headline_case(text: str) -> str:
    """'trade by mutual consent' -> 'Trade by Mutual Consent'."""
    words = text.split()
    return " ".join(w if (i and w.lower() in SMALL_WORDS) else (w[:1].upper() + w[1:])
                    for i, w in enumerate(words))


def label_text(label: str) -> str:
    """Letter-spaced small caps for short labels ("S U R A H"), word-spaced for long ones."""
    return " ".join(label.upper()) if len(label) <= 8 else label.upper().replace(" ", "  ")


# ---------------------------------------------------------------- reel specs

def surah_spec(surah: int) -> dict:
    info = SURAHS[surah]
    return dict(
        slug=info["slug"], stem=info["stem"],
        refs=[f"{surah}:{n}" for n in range(1, info["ayahs"] + 1)],
        title=f"Surah {info['name']}", subtitle=info["meaning"],
        panel_ar=f"سورة {info['arabic']}", panel_ar_kufi=True, ref_name=info["name"],
        intro_label="Surah", intro_ar=info["arabic"], intro_en=info["meaning"],
        intro_tag=info["tagline"],
        th_label="Surah", th_ar=info["arabic"], th_white="Al-", th_gold=info["name"].split("-", 1)[-1],
        th_line=info["meaning"], th_tag=info["tagline"],
        th_pill=f"{info['ayahs']} Ayahs  ·  Full Recitation",
        caption_head=[f"Surah {info['name']} ({info['meaning']}) · {info['tagline']}"],
        hashtags=info["hashtags"], number_ayahs=True,
    )


def expand_ref(ref: str) -> list[str]:
    """'26:181-183' -> ['26:181', '26:182', '26:183']; '4:29' -> ['4:29']."""
    s, rest = ref.split(":")
    a, _, b = rest.partition("-")
    return [f"{int(s)}:{n}" for n in range(int(a), int(b or a) + 1)]


def ref_label(refs: list[str]) -> str:
    """['26:181', '26:182', '26:183'] -> '26:181-183'."""
    return refs[0] if len(refs) == 1 else f"{refs[0]}-{refs[-1].split(':')[1]}"


def topic_specs(topic_path: Path, only: list[str] | None, part_start: int = 1,
                part_total: int | None = None) -> list[dict]:
    """One spec per ayah of a topic file (same format as topics/business.json)."""
    topic = json.loads(topic_path.read_text(encoding="utf-8"))
    slug = topic.get("slug") or topic_path.stem
    word = topic.get("topic_word") or topic["topic"]
    arabic = topic.get("topic_arabic", "")
    verses = [v for v in topic["verses"] if v.get("theme") and v["theme"] != "REVIEW"]
    if only:
        order = {r: i for i, r in enumerate(only)}
        verses = sorted((v for v in verses if v["ref"] in order), key=lambda v: order[v["ref"]])
        missing = set(only) - {v["ref"] for v in verses}
        if missing:
            sys.exit(f"Not in {topic_path.name}: {', '.join(sorted(missing))}")
    specs = []
    total_parts = part_total or (part_start - 1 + len(verses))
    for i, v in enumerate(verses, part_start):
        refs = expand_ref(v["ref"])
        s, a = (int(x) for x in refs[0].split(":"))
        theme = headline_case(v["theme"])
        specs.append(dict(
            slug=slug, stem=f"{i:02d}_{s:03d}_{a:03d}", refs=refs, ref_key=v["ref"],
            title=topic["topic"], subtitle=theme,
            panel_ar=None, panel_ar_kufi=False, ref_name=None,
            intro_label="What the Quran says about", intro_ar=arabic, intro_en=word,
            intro_tag=theme,
            th_label="What the Quran says about", th_ar=arabic, th_white="", th_gold=word,
            th_line=theme, th_tag=None, th_pill=f"Part {i} of {total_parts}  ·  Full Recitation",
            th_palette=topic.get("thumbnail_palette"),
            caption_head=[theme],
            footer=f"{topic['topic']} · Part {i}",
            hashtags=topic.get("hashtags", "#Quran #Islam"), number_ayahs=len(refs) > 1,
        ))
    return specs


# ---------------------------------------------------------------- scene art

def sky() -> Image.Image:
    """Dawn sky: night blue at the top, warm gold at the horizon, dunes below."""
    stops = [(0.00, (6, 10, 32)), (0.28, (22, 24, 64)), (0.50, (78, 48, 92)),
             (0.62, (196, 112, 86)), (0.68, (246, 182, 104)), (0.72, (120, 66, 40)),
             (1.00, (12, 7, 5))]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0)
                d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * k) for a, b in zip(c0, c1)))
                break
    img = img.convert("RGBA")

    # stars in the upper sky
    rnd = random.Random(1)
    st = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    for _ in range(160):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.45)
        r = rnd.choice([1, 1, 1.5, 2, 2.5])
        a = int(255 * (1 - y / (H * 0.45)) * rnd.uniform(0.4, 1))
        sd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 245, 220, a))
    img.alpha_composite(st.filter(ImageFilter.GaussianBlur(0.6)))

    # faint eight-pointed-star lattice in the sky
    pat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    step = 180
    for row, y in enumerate(range(-step, int(H * 0.6), step)):
        off = step / 2 if row % 2 else 0
        for x in range(-step, W + step, step):
            for rot in (0, 45):
                pts = [(x + off + 70 * math.cos(math.radians(rot + 90 * k + 45)),
                        y + 70 * math.sin(math.radians(rot + 90 * k + 45))) for k in range(4)]
                pd.polygon(pts, outline=(232, 196, 120, 22), width=2)
    fade = Image.linear_gradient("L").resize((W, H)).point(lambda v: max(0, 255 - v * 2))
    pat.putalpha(Image.composite(pat.getchannel("A"), Image.new("L", (W, H), 0), fade))
    img.alpha_composite(pat)

    # sun glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in ((620, 60), (420, 90), (260, 140), (150, 200)):
        gd.ellipse([SUN[0] - r, SUN[1] - r, SUN[0] + r, SUN[1] + r], fill=(255, 196, 110, a))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    # soft warm core (no hard edge, so it never reads as a grey disc under the dimming)
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(core).ellipse([SUN[0] - 110, SUN[1] - 110, SUN[0] + 110, SUN[1] + 110],
                                 fill=(255, 226, 160, 230))
    img.alpha_composite(core.filter(ImageFilter.GaussianBlur(45)))

    # dunes in front of the sun
    for base, amp, col, seed in ((1330, 60, (70, 38, 22), 2), (1430, 80, (40, 22, 13), 3),
                                 (1560, 70, (20, 11, 7), 4)):
        r2 = random.Random(seed)
        ph, fq = r2.uniform(0, 6), r2.uniform(1.2, 2.0)
        pts = [(x, base + amp * math.sin(ph + fq * x / W * math.pi) * math.sin(x / W * math.pi * 0.9 + 0.3))
               for x in range(0, W + 10, 10)]
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(pts + [(W, H), (0, H)], fill=(*col, 255))
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.5)))
    return img


def rays(size: int = 2400) -> Image.Image:
    """Soft light rays from a centre point; rotated slowly in the video."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    n = 18
    for k in range(n):
        a0 = 2 * math.pi * k / n
        w = math.radians(3.2 if k % 2 else 5.5)
        pts = [(c, c), (c + c * math.cos(a0 - w), c + c * math.sin(a0 - w)),
               (c + c * math.cos(a0 + w), c + c * math.sin(a0 + w))]
        d.polygon(pts, fill=(255, 214, 150, 60 if k % 2 else 85))
    img = img.filter(ImageFilter.GaussianBlur(14))
    # fade out with distance from the centre
    r = Image.radial_gradient("L").resize((size, size)).point(lambda v: max(0, 255 - int(v * 1.15)))
    img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", img.size, 0), r))
    return img


def particles() -> Image.Image:
    """Floating golden light specks; two identical stacked tiles so they scroll seamlessly."""
    tile = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    rnd = random.Random(7)
    for _ in range(70):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        r = rnd.choice([2, 3, 3, 4, 6, 9, 14])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 220, 150, rnd.randint(40, 150) if r < 6 else 40))
    tile = tile.filter(ImageFilter.GaussianBlur(2.2))
    out = Image.new("RGBA", (W, H * 2), (0, 0, 0, 0))
    out.paste(tile, (0, 0))
    out.paste(tile, (0, H))
    return out


# ---------------------------------------------------------------- overlays

def fitted(path: Path, text: str, size: int, max_w: int, min_size: int, layout=EN):
    """Largest font (<= size) for which text fits in max_w."""
    f = font(path, size)
    while size > min_size and f.getlength(text, **layout) > max_w:
        size -= 2
        f = font(path, size)
    return f


def base_layer(spec: dict, panel_ar: str) -> tuple[Image.Image, int, int]:
    """Dimming, glass panel, title, hook, branding. Returns (img, body_top, body_bottom)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(70 + 80 * (y / H) ** 1.4)))
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(panel).rounded_rectangle(PANEL, radius=46, fill=(8, 8, 18, 140),
                                            outline=(*GOLD, 170), width=2)
    img.alpha_composite(panel)
    cx = W // 2

    # above the panel: hook, title, small-caps subtitle
    gold_text(img, (cx, PANEL[1] - 150), spec["title"], fitted(F_HEADLINE, spec["title"], 70, W - 120, 46))
    sub = spec["subtitle"].upper().replace(" ", "  ")
    shadowed_text(img, (cx, PANEL[1] - 78), sub, fitted(F_UI_MED, sub, 28, W - 140, 20), CREAM, blur=4)
    hook_line(img, HOOK, cx, PANEL[1] - 250, size=40)

    # inside the panel, top: Arabic surah name + ornament
    if spec["panel_ar_kufi"]:
        gold_text(img, (cx, PANEL[1] + 78), panel_ar, font(F_ARABIC_TITLE, 54), AR, glow=False)
    else:
        gold_text(img, (cx, PANEL[1] + 74), panel_ar, font(F_ARABIC, 50), AR, glow=False)
    ornament(ImageDraw.Draw(img), cx, PANEL[1] + 140, 150)
    body_top = PANEL[1] + 175
    body_bottom = PANEL[3] - 190

    # under the panel: branding, then progress-bar track above the panel
    brand_mark(img, cx, PANEL[3] + 62)
    ImageDraw.Draw(img).rounded_rectangle([PANEL[0] + 40, PANEL[1] - 22, PANEL[2] - 40, PANEL[1] - 14],
                                          radius=4, fill=(255, 255, 255, 60))
    return img, body_top, body_bottom


def wrap_arabic(text: str, f, max_w: int) -> list[str]:
    """Wrap Arabic, never starting or ending a line on a lone pause mark (e.g. ۚ):
    a token made only of combining marks stays with the word before it."""
    units: list[str] = []
    for tok in text.split():
        if units and all(unicodedata.category(c) == "Mn" for c in tok):
            units[-1] += " " + tok
        else:
            units.append(tok)
    lines, cur = [], ""
    for u in units:
        trial = f"{cur} {u}".strip()
        if cur and f.getlength(trial, **AR) > max_w:
            lines.append(cur)
            cur = u
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


PAUSE_MARKS = set("ۖۗۘۙۚۛ")
MIN_AR_SINGLE = 56                         # smallest Arabic size before splitting into pages


def _fit(arabic: str, translation: str, box_h: int, min_ar: int):
    """Largest sizes (and wrapped lines) for which the text fits box_h, or None."""
    for ar_size in range(96, min_ar - 1, -4):
        tr_size = max(32, round(ar_size * 0.48))
        f_ar, f_tr = font(F_ARABIC, ar_size), font(F_TRANSLATION, tr_size)
        ar_lines = wrap_arabic(arabic, f_ar, TEXT_W)
        tr_lines = wrap(f"“{translation}”", f_tr, TEXT_W)
        ar_lh, tr_lh = round(ar_size * 1.9), round(tr_size * 1.5)
        height = len(ar_lines) * ar_lh + 90 + len(tr_lines) * tr_lh
        if height <= box_h:
            return f_ar, f_tr, ar_lines, tr_lines, ar_lh, tr_lh, height
    return None


def _units(arabic: str) -> list[str]:
    units: list[str] = []
    for tok in arabic.split():
        if units and all(unicodedata.category(c) == "Mn" for c in tok):
            units[-1] += " " + tok
        else:
            units.append(tok)
    return units


def _best_cut(n: int, target: float, good: set[int]) -> int:
    """Cut index near target (0<cut<n), preferring indexes in good within 25% of n."""
    near = [c for c in good if 0 < c < n and abs(c - target) <= max(2, n * 0.25)]
    if near:
        return min(near, key=lambda c: abs(c - target))
    return min(max(1, round(target)), n - 1)


def split_pages(arabic: str, translation: str, k: int) -> list[tuple[str, str, float]]:
    """Split one ayah into k pages: Arabic at pause marks, translation at sentence or
    clause ends, both near the same share of the text. Returns (arabic, translation, weight)."""
    au, tw = _units(arabic), translation.split()
    if k <= 1 or len(au) < k or len(tw) < k:
        return [(arabic, translation, 1.0)]
    total = sum(len(u) for u in au)
    a_good = {i + 1 for i, u in enumerate(au) if PAUSE_MARKS & set(u)}
    t_good = {i + 1 for i, w in enumerate(tw) if w[-1:] in ".;:!?" or w.endswith(('."', '?"', '!"'))}
    t_soft = {i + 1 for i, w in enumerate(tw) if w[-1:] == ","}
    a_cuts, t_cuts, done = [], [], 0
    for j in range(1, k):
        a_cut = _best_cut(len(au), len(au) * j / k, {c for c in a_good if c > (a_cuts[-1] if a_cuts else 0)})
        share = sum(len(u) for u in au[:a_cut]) / total
        t_cut = _best_cut(len(tw), len(tw) * share, ({c for c in t_good} or t_soft) |
                          (t_soft if not t_good else set()))
        if a_cuts and (a_cut <= a_cuts[-1] or t_cut <= t_cuts[-1]):
            return [(arabic, translation, 1.0)]
        a_cuts.append(a_cut)
        t_cuts.append(t_cut)
    pages, a0, t0 = [], 0, 0
    for a1, t1 in zip(a_cuts + [len(au)], t_cuts + [len(tw)]):
        ar, tr = " ".join(au[a0:a1]), " ".join(tw[t0:t1])
        pages.append((ar, tr, sum(len(u) for u in au[a0:a1]) / total))
        a0, t0 = a1, t1
    return pages


def plan_pages(ayah, box_h: int) -> list[tuple[str, str, float]]:
    """One page if the ayah fits at a readable size, otherwise 2-4 pages."""
    if _fit(ayah.arabic, ayah.translation, box_h, MIN_AR_SINGLE):
        return [(ayah.arabic, ayah.translation, 1.0)]
    for k in (2, 3, 4):
        pages = split_pages(ayah.arabic, ayah.translation, k)
        if len(pages) == k and all(_fit(a, t, box_h, MIN_AR_SINGLE) for a, t, _ in pages):
            return pages
    return [(ayah.arabic, ayah.translation, 1.0)]


def body_box(total: int, body_top: int, body_bottom: int) -> tuple[int, int]:
    return body_top, body_bottom + (40 if total == 1 else 0)   # no dots: more room


def ayah_layer(ayah, idx: int, total: int, body_top: int, body_bottom: int,
               ref_name: str | None, page: tuple[str, str, float] | None = None,
               page_no: int = 0, pages: int = 1) -> Image.Image:
    """One ayah (or one page of a long ayah): Arabic, translation, reference and,
    for several ayahs, progress dots."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx = W // 2
    body_top, body_bottom = body_box(total, body_top, body_bottom)
    arabic, translation = (page[0], page[1]) if page else (ayah.arabic, ayah.translation)
    fit = _fit(arabic, translation, body_bottom - body_top, 48)
    if not fit:
        print(f"    WARNING: {ayah.key} text is too long for the panel even at the smallest size")
        fit = _fit(arabic, translation, 10 ** 6, 48)
    f_ar, f_tr, ar_lines, tr_lines, ar_lh, tr_lh, height = fit
    y = body_top + (body_bottom - body_top - height) // 2
    for line in ar_lines:
        shadowed_text(img, (cx, y + ar_lh // 2), line, f_ar, WHITE, AR, blur=8)
        y += ar_lh
    ornament(ImageDraw.Draw(img), cx, y + 45, 70)
    y += 90
    for line in tr_lines:
        shadowed_text(img, (cx, y + tr_lh // 2), line, f_tr, CREAM, blur=5)
        y += tr_lh

    # footer: reference (+ page n/N), plus dots filled up to this ayah when there are several
    fy = PANEL[3] - 130 if total > 1 else PANEL[3] - 105
    ref = f"Surah {ref_name or ayah.surah_name_en} · {ayah.key}"
    if pages > 1:
        ref += f"  ({page_no + 1}/{pages})"
    shadowed_text(img, (cx, fy), ref, font(F_UI, 34), GOLD, blur=4)
    if total > 1:
        d = ImageDraw.Draw(img)
        gap, r = 34, 7
        x0 = cx - gap * (total - 1) / 2
        for k in range(total):
            x = x0 + k * gap
            if k < idx:
                d.ellipse([x - r, fy + 62 - r, x + r, fy + 62 + r], fill=(*GOLD, 255))
            elif k == idx:
                d.ellipse([x - r - 4, fy + 62 - r - 4, x + r + 4, fy + 62 + r + 4], fill=(*GOLD, 255),
                          outline=(255, 240, 200, 255), width=2)
            else:
                d.ellipse([x - r, fy + 62 - r, x + r, fy + 62 + r], outline=(*GOLD, 160), width=2)
    return img


def intro_layer(spec: dict) -> Image.Image:
    """Opening title card: big gold calligraphy over the dawn."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, 90))
    cx = W // 2
    shadowed_text(img, (cx, 640), label_text(spec["intro_label"]), font(F_UI, 34), CREAM, blur=4)
    if spec["intro_ar"]:
        gold_text(img, (cx, 860), spec["intro_ar"],
                  fitted(F_ARABIC_TITLE, spec["intro_ar"], 250, W - 160, 120, AR), AR)
    gold_text(img, (cx, 1100), spec["intro_en"], fitted(F_HEADLINE, spec["intro_en"], 96, W - 120, 56))
    ornament(ImageDraw.Draw(img), cx, 1190, 160)
    shadowed_text(img, (cx, 1260), spec["intro_tag"],
                  fitted(F_ITALIC, spec["intro_tag"], 46, W - 120, 32), CREAM, blur=5)
    return img


def thumbnail(scene: Image.Image, ray: Image.Image, spec: dict, tag: str, out: Path) -> Path:
    img = scene.copy()
    rl = ray.copy()
    rl.putalpha(rl.getchannel("A").point(lambda v: min(255, int(v * 1.3))))
    img.alpha_composite(rl, (SUN[0] - rl.width // 2, SUN[1] - rl.height // 2))
    img.alpha_composite(particles().crop((0, 0, W, H)))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(H):
        t = abs(y / H - 0.42) * 2
        sd.line([(0, y), (W, y)], fill=(0, 0, 0, int(60 + 110 * t)))
    img.alpha_composite(shade)
    cx = W // 2

    hook_line(img, HOOK, cx, 300, size=46)
    lab = label_text(spec["th_label"])
    shadowed_text(img, (cx, 470), lab, fitted(F_UI, lab, 36, W - 140, 24), CREAM, blur=4)
    if spec["th_ar"]:
        gold_text(img, (cx, 700), spec["th_ar"], fitted(F_ARABIC_TITLE, spec["th_ar"], 290, W - 160, 140, AR), AR)

    # name: optional white part + gold part ("Al-" + "Fatiha", or just "Business")
    white, goldw = spec["th_white"], spec["th_gold"]
    f_name = fitted(F_HEADLINE, white + goldw, 120, W - 120, 70)
    total = f_name.getlength(white) + f_name.getlength(goldw)
    x0 = cx - total / 2
    if white:
        shadowed_text(img, (x0, 990), white, f_name, WHITE, anchor="lm", blur=10)
    gold_text(img, (x0 + f_name.getlength(white), 990), goldw, f_name, anchor="lm", glow=False)

    shadowed_text(img, (cx, 1110), spec["th_line"], fitted(F_HEADLINE, spec["th_line"], 64, W - 120, 40),
                  WHITE, blur=8)
    ornament(ImageDraw.Draw(img), cx, 1180, 170)
    shadowed_text(img, (cx, 1245), tag, fitted(F_ITALIC, tag, 46, W - 120, 30), CREAM, blur=6)

    # pill
    f_pill = font(F_UI_MED, 32)
    label = spec["th_pill"]
    tw = f_pill.getlength(label)
    y = 1350
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([cx - tw / 2 - 34, y - 32, cx + tw / 2 + 34, y + 32], radius=32,
                        fill=(0, 0, 0, 160), outline=(*GOLD, 230), width=2)
    d.text((cx, y), label, font=f_pill, fill=GOLD, anchor="mm", **EN)
    brand_mark(img, cx, H - 420, logo_size=96, text_size=36)
    if spec.get("th_palette"):
        img = recolor(img, spec["th_palette"])
    img.convert("RGB").save(out, quality=93)
    return out


# Thumbnail colour themes per topic ("thumbnail_palette" in the topic file), so each
# series is recognisable at a glance. Stops map brightness to colour: shadows -> highlights;
# white stays white, gold accents take the palette's light colour.
PALETTES = {
    "teal": [(0.0, (2, 12, 20)), (0.30, (6, 50, 64)), (0.55, (18, 112, 122)),
             (0.78, (120, 214, 204)), (1.0, (255, 255, 250))],
}


def palette_color(palette: str, t: float) -> tuple[float, float, float]:
    """Colour of the palette at brightness t (0..1)."""
    stops = PALETTES[palette]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t0 <= t <= t1:
            k = (t - t0) / (t1 - t0)
            return tuple(a + (b - a) * k for a, b in zip(c0, c1))
    return stops[-1][1]


def recolor(img: Image.Image, palette: str) -> Image.Image:
    """Gradient-map the finished thumbnail into a palette (keeps all shapes and text)."""
    lut = [round(palette_color(palette, v / 255)[ch]) for ch in range(3) for v in range(256)]
    lum = img.convert("L")
    return Image.merge("RGB", [lum] * 3).point(lut).convert("RGBA")


def palette_cube(palette: str, path: Path, size: int = 33) -> Path:
    """The same gradient map as recolor(), as a 3D LUT for ffmpeg's lut3d (whole video)."""
    lines = [f"LUT_3D_SIZE {size}"]
    for b in range(size):                     # .cube order: red changes fastest
        for g in range(size):
            for r in range(size):
                lum = (0.299 * r + 0.587 * g + 0.114 * b) / (size - 1)
                c = palette_color(palette, min(1.0, lum))
                lines.append(" ".join(f"{v / 255:.5f}" for v in c))
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path


# ---------------------------------------------------------------- build

def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{res.stderr[-2500:]}")
    return res.stdout


def build(spec: dict, reciter: str) -> Path:
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed or not on PATH (see README).")
    if not features.check("raqm"):
        sys.exit("Pillow needs libraqm for Arabic (see README 'Setup').")
    folder = ROOT / "output" / spec["slug"]
    folder.mkdir(parents=True, exist_ok=True)
    stem = spec["stem"]
    out = folder / f"{stem}.mp4"

    refs = spec["refs"]
    print(f"[{stem}] fetching {', '.join(refs)} ({RECITERS.get(reciter, reciter)})")
    ayahs = [get_ayah(r, DEFAULT_ENGLISH_EDITION) for r in refs]
    for a in ayahs:
        a.arabic = a.arabic.replace("﻿", "")
    audios = [get_audio(r, reciter) for r in refs]
    lens = [reel.media_seconds(a) for a in audios]

    # play list: each ayah once; if the whole reel is short, recite everything again
    def length(rep: int) -> float:
        return INTRO + rep * (sum(lens) + GAP * (len(lens) - 1)) + (rep - 1) * REPEAT_GAP + TAIL
    repeats = 1
    while length(repeats) < MIN_SECONDS and repeats < MAX_REPEATS:
        repeats += 1
    segments, t = [], INTRO              # (ayah index, audio, start, length, gap after)
    for rep in range(repeats):
        for i, (p, L) in enumerate(zip(audios, lens)):
            last_in_rep = i == len(audios) - 1
            gap = (REPEAT_GAP if rep < repeats - 1 else 0) if last_in_rep else GAP
            segments.append((i, p, t, L, gap))
            t += L + gap
    total = t + TAIL

    panel_ar = spec["panel_ar"] or ayahs[0].surah_name_ar
    tag = spec["th_tag"] or f"Surah {ayahs[0].surah_name_en} · {ref_label(spec['refs'])}"

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        print(f"[{stem}] drawing layers")
        scene = sky()
        scene.convert("RGB").save(tmp / "sky.png")
        ray = rays()
        ray.save(tmp / "rays.png")
        particles().save(tmp / "particles.png")
        base, body_top, body_bottom = base_layer(spec, panel_ar)
        base.save(tmp / "base.png")
        bt, bb = body_box(len(ayahs), body_top, body_bottom)
        page_plan = [plan_pages(a, bb - bt) for a in ayahs]
        for a, pp in zip(ayahs, page_plan):
            if len(pp) > 1:
                print(f"[{stem}] {a.key} shown as {len(pp)} pages")

        # when each page layer is on screen (pages split each recitation by text share;
        # consecutive repeats of the same page merge)
        starts = []                       # (layer name, start)
        for i, _, start, L, _ in segments:
            t0 = start
            for p, (_, _, w) in enumerate(page_plan[i]):
                starts.append((f"ayah{i}_{p}", t0 - 0.15))
                t0 += L * w
        windows = []                      # [layer name, start, end]
        for n, (name, start) in enumerate(starts):
            end = starts[n + 1][1] if n + 1 < len(starts) else total
            if windows and windows[-1][0] == name:
                windows[-1][2] = end
            else:
                windows.append([name, max(start, 0.1), end])
        intro_layer(spec).save(tmp / "intro.png")
        for i, a in enumerate(ayahs):
            for p, page in enumerate(page_plan[i]):
                ayah_layer(a, i, len(ayahs), body_top, body_bottom, spec["ref_name"], page, p,
                           len(page_plan[i])).save(tmp / f"ayah{i}_{p}.png")
        thumb = thumbnail(scene, ray, spec, tag, folder / f"{stem}_thumb.jpg")

        # one audio track: intro silence, recitation with gaps, loudness normalised
        a_in, a_f = [], []
        for n, (_, p, _, _, gap) in enumerate(segments):
            a_in += ["-i", str(p)]
            a_f.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={gap}[a{n}]")
        a_f.append("".join(f"[a{n}]" for n in range(len(segments))) +
                   f"concat=n={len(segments)}:v=0:a=1,adelay={int(INTRO * 1000)}:all=1,"
                   f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,apad[a]")
        print(f"[{stem}] mixing recitation ({repeats}x)" if repeats > 1 else f"[{stem}] mixing recitation")
        run(["ffmpeg", "-y", "-v", "error", *a_in, "-filter_complex", ";".join(a_f), "-map", "[a]",
             "-t", f"{total:.3f}", "-c:a", "pcm_s16le", str(tmp / "audio.wav")])

        loop = ["-loop", "1", "-framerate", str(FPS), "-i"]
        inputs = [*loop, str(tmp / "sky.png"),          # 0
                  *loop, str(tmp / "rays.png"),         # 1
                  *loop, str(tmp / "particles.png"),    # 2
                  *loop, str(tmp / "base.png"),         # 3
                  *loop, str(tmp / "intro.png")]        # 4
        for name, _, _ in windows:
            inputs += [*loop, str(tmp / f"{name}.png")]  # 5..
        track_w = PANEL[2] - PANEL[0] - 80
        Image.new("RGBA", (track_w, 8), (0, 0, 0, 0)).save(tmp / "canvas.png")
        bar = 5 + len(windows)
        inputs += ["-f", "lavfi", "-i", f"color=c=0xE8C478:s={track_w}x8:r={FPS}",
                   *loop, str(tmp / "canvas.png"),
                   "-i", str(tmp / "audio.wav")]
        audio_idx = bar + 2

        nframes = int(total * FPS) + 1
        rs = ray.width
        f = [
            # slow push-in on the sky
            f"[0:v]scale=1620:2880,zoompan=z='1+0.10*on/{nframes}':x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},format=rgba[sky]",
            # turning light rays
            f"[1:v]format=rgba,rotate=a='t*0.035':c=none:ow={rs}:oh={rs},"
            f"colorchannelmixer=aa='0.85'[ray]",
            f"[sky][ray]overlay=x={SUN[0] - rs // 2}:y={SUN[1] - rs // 2}[s1]",
            # rising light specks
            "[2:v]format=rgba[pt]",
            f"[s1][pt]overlay=x=0:y='-mod(t*45,{H})'[s2]",
            # panel and branding fade in as the intro fades out
            f"[3:v]format=rgba,fade=t=in:st={INTRO - 0.5:.2f}:d=0.7:alpha=1[base]",
            "[s2][base]overlay=0:0[v0]",
        ]
        last = "v0"
        for n, (_, start, end) in enumerate(windows):
            fade_out = "" if end >= total - 0.01 else f",fade=t=out:st={end - 0.3:.3f}:d=0.3:alpha=1"
            f.append(f"[{5 + n}:v]format=rgba,fade=t=in:st={start:.3f}:d=0.45:alpha=1{fade_out}[p{n}]")
            f.append(f"[{last}][p{n}]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'[v{n + 1}]")
            last = f"v{n + 1}"
        f.append(f"[4:v]format=rgba,fade=t=in:st=0:d=0.5:alpha=1,"
                 f"fade=t=out:st={INTRO - 0.6:.2f}:d=0.6:alpha=1[intro]")
        f.append(f"[{last}][intro]overlay=0:0:enable='lte(t,{INTRO + 0.1:.2f})'[vi]")
        # gold progress bar
        f.append(f"[{bar + 1}:v]format=rgba[canvas];[{bar}:v]format=rgba[barc];"
                 f"[canvas][barc]overlay=x='-overlay_w+overlay_w*t/{total:.3f}':y=0[prog]")
        f.append(f"[vi][prog]overlay=x={PANEL[0] + 40}:y={PANEL[1] - 22}:"
                 f"enable='gte(t,{INTRO - 0.2:.2f})'[vb]")
        grade = ""
        if spec.get("th_palette"):                    # whole video in the topic's colour theme
            palette_cube(spec["th_palette"], tmp / "palette.cube")
            grade = f"format=rgb24,lut3d=file='{tmp / 'palette.cube'}',"
        f.append(f"[vb]crop={W}:{H}:0:0,{grade}fade=t=in:st=0:d=0.4,"
                 f"fade=t=out:st={total - 0.7:.3f}:d=0.7,format=yuv420p[v]")

        print(f"[{stem}] rendering {total:.1f}s video (a few minutes)")
        run(["ffmpeg", "-y", "-v", "error", *inputs,
             "-filter_complex", ";".join(f), "-map", "[v]", "-map", f"{audio_idx}:a",
             "-t", f"{total:.3f}", "-r", str(FPS),
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)])

    caption = [*spec["caption_head"], ""]
    for a in ayahs:
        num = f" ({a.ayah})" if spec["number_ayahs"] else ""
        caption += [f"{a.arabic}{num}", f"\"{a.translation}\"", ""]
    if spec.get("footer"):
        a = ayahs[0]
        caption += [f"— Surah {a.surah_name_en} ({a.surah_meaning_en}) {ref_label(spec['refs'])}",
                    spec["footer"], ""]
    caption += [f"Recitation: {RECITERS.get(reciter, reciter)}", f"By {reel.BRAND}", "", spec["hashtags"]]
    (folder / f"{stem}.txt").write_text("\n".join(caption) + "\n", encoding="utf-8")

    print(f"[{stem}] done: {out.name} ({total:.1f}s), {thumb.name}, {stem}.txt")
    return out


# ---------------------------------------------------------------- posted registry

OUTPUT = ROOT / "output"
STEM_REF = re.compile(r"^\d+_(\d{3})_(\d{3})$")


def _load_posted(folder: Path) -> dict:
    f = folder / "posted.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def posted_refs() -> dict[str, str]:
    """Every ayah already posted, from all output/*/posted.json: {"4:29": "business/01_004_029"}."""
    seen: dict[str, str] = {}
    by_slug = {info["slug"]: (n, info) for n, info in SURAHS.items()}
    for f in sorted(OUTPUT.glob("*/posted.json")):
        slug = f.parent.name
        data = json.loads(f.read_text(encoding="utf-8"))
        # old single-video format: {"facebook": {...}}
        entries = {by_slug[slug][1]["stem"]: data} if "facebook" in data and slug in by_slug else data
        for stem, rec in entries.items():
            if not isinstance(rec, dict) or not rec.get("facebook"):
                continue
            refs = rec.get("refs")
            if not refs:
                if (mt := STEM_REF.match(stem)):
                    refs = [f"{int(mt.group(1))}:{int(mt.group(2))}"]
                elif slug in by_slug:
                    n, info = by_slug[slug]
                    refs = [f"{n}:{k}" for k in range(1, info["ayahs"] + 1)]
                else:
                    refs = []
            for r in refs:
                seen.setdefault(r, f"{slug}/{stem}")
    return seen


def post(spec: dict, video: Path, log=print) -> str:
    """Publish one reel to the Facebook Page and record it (with its ayah refs)."""
    import fb_reels
    import requests
    folder = video.parent
    caption = (folder / f"{spec['stem']}.txt").read_text(encoding="utf-8").replace("﻿", "")
    res = fb_reels.publish_reel(video, caption, folder / f"{spec['stem']}_thumb.jpg", log=log)
    data = _load_posted(folder)
    data[spec["stem"]] = {"refs": spec["refs"], "facebook": {"at": time.strftime("%Y-%m-%d %H:%M"), **res}}
    (folder / "posted.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    version = os.environ.get("FB_GRAPH_VERSION", "v23.0")
    st = {}
    for _ in range(24):                                   # wait until Facebook has published it
        r = requests.get(f"https://graph.facebook.com/{version}/{res['video_id']}",
                         params={"fields": "status", "access_token": os.environ["FB_PAGE_TOKEN"]},
                         timeout=30).json()
        st = r.get("status", {})
        if st.get("video_status") in ("ready", "error") or "error" in r:
            break
        time.sleep(15)
    link = f"https://www.facebook.com/reel/{res['video_id']}"
    log(f"[{spec['stem']}] posted ({st.get('video_status')}, publishing "
        f"{st.get('publishing_phase', {}).get('status')}): {link}")
    return link


def main() -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--surah", type=int, default=1, choices=sorted(SURAHS))
    ap.add_argument("--topic", type=Path, help="topic file, e.g. topics/business.json (one reel per ayah)")
    ap.add_argument("--only", nargs="+", metavar="S:A", help="with --topic: just these ayahs, in this order")
    ap.add_argument("--count", type=int, help="with --topic: make at most this many (new) reels")
    ap.add_argument("--part-start", type=int,
                    help="with --topic: number of the first part (default: continue after what is posted)")
    ap.add_argument("--part-total", type=int, help="with --topic: total parts shown as \"Part N of T\"")
    ap.add_argument("--reciter", default=DEFAULT_RECITER, help=f"default {DEFAULT_RECITER}")
    ap.add_argument("--post", action="store_true", help="publish each reel to the Facebook Page after making it")
    ap.add_argument("--gap-minutes", type=float, default=5, help="with --post: minutes between posts (default 5)")
    ap.add_argument("--allow-repost", action="store_true",
                    help="make/post ayahs even if they were already posted before")
    ap.add_argument("--rebuild", action="store_true", help="render again even if the video file exists")
    a = ap.parse_args()

    done = {} if a.allow_repost else posted_refs()
    if a.topic:
        topic = json.loads(a.topic.read_text(encoding="utf-8"))
        slug = topic.get("slug") or a.topic.stem
        all_specs = topic_specs(a.topic, a.only)
        fresh = [s for s in all_specs if not any(r in done for r in s["refs"])]
        for s in all_specs:
            if s not in fresh:
                hit = next(r for r in s["refs"] if r in done)
                print(f"skip {s['ref_key']}: already posted ({hit} in {done[hit]})")
        refs = [s["ref_key"] for s in fresh][: a.count] if a.count else [s["ref_key"] for s in fresh]
        if not refs:
            print("Nothing new to make: every chosen ayah has already been posted.")
            return 0
        start = a.part_start or (len(_load_posted(OUTPUT / slug)) + 1)
        specs = topic_specs(a.topic, refs, start, a.part_total)
    else:
        spec = surah_spec(a.surah)
        if any(r in done for r in spec["refs"]):
            print(f"skip Surah {SURAHS[a.surah]['name']}: already posted. Use --allow-repost to make it again.")
            return 0
        specs = [spec]

    last_post = 0.0
    for spec in specs:
        out = ROOT / "output" / spec["slug"] / f"{spec['stem']}.mp4"
        if out.exists() and not a.rebuild:
            print(f"[{spec['stem']}] already made, using {out.name}")
        else:
            out = build(spec, a.reciter)
        if not a.post:
            continue
        secs = reel.media_seconds(out)
        if not 3 <= secs <= 90:
            print(f"[{spec['stem']}] not posted: {secs:.1f}s is outside Facebook's 3-90 s Reels limit")
            continue
        wait = last_post + a.gap_minutes * 60 - time.time()
        if wait > 0:
            print(f"[{spec['stem']}] waiting {wait / 60:.1f} min before posting")
            time.sleep(wait)
        post(spec, out)
        last_post = time.time()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
