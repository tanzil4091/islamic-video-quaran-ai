"""Animated Quran reels and matching thumbnails.

A reel = background photo with a slow zoom + dark glass panel + animated text
(Arabic, English translation, headline) + gold progress bar + real recitation.

Length rule: if one recitation is shorter than MIN_SECONDS (18 s) the ayah is
recited again (up to 8 times) until it reaches 18 s. Long ayahs are never cut:
the video simply runs as long as the recitation. Ayahs too long for one screen
are shown as several pages, timed to the recitation.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, features

import os

from logo import logo_at
from quran_source import Ayah

ROOT = Path(__file__).parent
FONTS = ROOT / "fonts"
F_ARABIC = FONTS / "AmiriQuran-Regular.ttf"
F_ARABIC_TITLE = FONTS / "ReemKufi-Bold.ttf"
F_HEADLINE = FONTS / "PlayfairDisplay-Bold.ttf"
F_TRANSLATION = FONTS / "OpenSans-Medium.ttf"   # clear, upright, easy on phones
F_UI = FONTS / "Poppins-SemiBold.ttf"
F_UI_MED = FONTS / "Poppins-Medium.ttf"

W, H = 1080, 1920
FPS = 30
MIN_SECONDS = 18.0
MAX_REPEATS = 8
LEAD_IN, TAIL, REPEAT_GAP = 0.8, 1.2, 1.2

GOLD = (232, 196, 120)
GOLD_DEEP = (190, 145, 70)
WHITE = (255, 255, 255)
CREAM = (245, 236, 215)
MUTED = (215, 215, 205)

BRAND = os.environ.get("BRAND_NAME", "Tanzil Ansari")
# Hook line shown above the topic title. Set HOOK_TEXT="" in .env to turn it off.
HOOK = os.environ.get("HOOK_TEXT", "Do you know what Allah said?")

AR = dict(direction="rtl", language="ar")
EN = dict(direction="ltr", language="en")

# Reels UI covers the top ~200px and bottom ~380px; keep text inside this band.
PANEL = (70, 470, W - 70, H - 400)
TEXT_W = PANEL[2] - PANEL[0] - 100


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def wrap(text: str, f, max_w: int, layout=EN) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and f.getlength(trial, **layout) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def shadowed_text(layer: Image.Image, xy, text, f, fill, layout=EN, anchor="mm",
                  shadow=(0, 0, 0, 200), blur=6, offset=(0, 4)):
    """Draw text with a soft drop shadow onto an RGBA layer."""
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0] + offset[0], xy[1] + offset[1]), text, font=f,
                            fill=shadow, anchor=anchor, **layout)
    layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(layer).text(xy, text, font=f, fill=fill, anchor=anchor, **layout)


def gold_text(layer: Image.Image, xy, text, f, layout=EN, anchor="mm", glow=True):
    """Text filled with a vertical gold gradient and a soft glow."""
    mask = Image.new("L", layer.size, 0)
    ImageDraw.Draw(mask).text(xy, text, font=f, fill=255, anchor=anchor, **layout)
    bbox = mask.getbbox()
    if not bbox:
        return
    if glow:
        g = Image.new("RGBA", layer.size, (*GOLD_DEEP, 0))
        g.putalpha(mask.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.8)))
        layer.alpha_composite(g)
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        sh.putalpha(mask.filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * 0.7)))
        layer.alpha_composite(sh, (0, 4))
    grad = Image.new("RGBA", layer.size)
    gd = ImageDraw.Draw(grad)
    top, bot = bbox[1], max(bbox[3], bbox[1] + 1)
    for y in range(top, bot + 1):
        t = (y - top) / (bot - top)
        c = tuple(round(a + (b - a) * t) for a, b in zip((255, 228, 160), GOLD_DEEP))
        gd.line([(bbox[0], y), (bbox[2], y)], fill=(*c, 255))
    grad.putalpha(mask)
    layer.alpha_composite(grad)


def ornament(d: ImageDraw.ImageDraw, cx: int, cy: int, half: int, color=GOLD):
    d.line([(cx - half, cy), (cx - 16, cy)], fill=color, width=2)
    d.line([(cx + 16, cy), (cx + half, cy)], fill=color, width=2)
    d.polygon([(cx, cy - 9), (cx + 9, cy), (cx, cy + 9), (cx - 9, cy)], fill=color)


def spaced(text: str) -> str:
    return " ".join(text)            # simple letter-spacing for small caps labels


def topic_heading(layer: Image.Image, topic: str, cx: int, cy: int, max_w: int,
                  size: int = 74, min_size: int = 50, max_lines: int = 2,
                  bottom: int | None = None, with_ornament: bool = True):
    """Big gold series title, auto-sized to fit in max_lines.
    Centred on cy, or (if bottom is given) placed so its last line ends at bottom."""
    while True:
        f = font(F_HEADLINE, size)
        lines = wrap(topic, f, max_w)
        if len(lines) <= max_lines or size <= min_size:
            break
        size -= 4
    if len(lines) == 1 and size > 64:
        f = font(F_HEADLINE, size)
    lh = round(f.size * 1.12)
    if bottom is not None:
        cy = bottom - f.size * 0.5 - (len(lines) - 1) * lh / 2
    y = cy - (len(lines) - 1) * lh / 2
    for line in lines:
        gold_text(layer, (cx, round(y)), line, f)
        y += lh
    oy = round(y - lh / 2 + f.size * 0.62)
    if with_ornament:
        ornament(ImageDraw.Draw(layer), cx, oy, 110)
    topic_heading.top = round(cy - (len(lines) - 1) * lh / 2 - f.size * 0.6)
    return oy


def hook_line(layer: Image.Image, text: str, cx: int, cy: int, size: int = 42):
    """Attention line like "Do you know what Allah said?" with "Allah" in gold."""
    if not text:
        return
    f = font(F_UI, size)
    while f.getlength(text) > W - 140 and size > 28:
        size -= 2
        f = font(F_UI, size)
    parts = text.split("Allah")
    total = f.getlength(text)
    x = cx - total / 2
    for i, chunk in enumerate(parts):
        if chunk:
            shadowed_text(layer, (x, cy), chunk, f, WHITE, anchor="lm", blur=5)
            x += f.getlength(chunk)
        if i < len(parts) - 1:
            gold_text(layer, (x, cy), "Allah", f, anchor="lm", glow=False)
            x += f.getlength("Allah")


def brand_mark(layer: Image.Image, cx: int, cy: int, logo_size: int = 76, text_size: int = 30):
    """TA badge + "By Tanzil Ansari", centred on (cx, cy)."""
    f_by = font(F_UI_MED, text_size)
    f_name = font(F_UI, text_size)
    by, name = "By ", BRAND
    text_w = f_by.getlength(by) + f_name.getlength(name)
    gap = 18
    total = logo_size + gap + text_w
    x0 = int(cx - total / 2)
    layer.alpha_composite(logo_at(logo_size), (x0, int(cy - logo_size / 2)))
    tx = x0 + logo_size + gap
    shadowed_text(layer, (tx, cy), by, f_by, MUTED, anchor="lm", blur=4)
    gold_text(layer, (tx + f_by.getlength(by), cy), name, f_name, anchor="lm", glow=False)


# ---------------------------------------------------------------- page layout

@dataclass
class Page:
    arabic: str
    translation: str
    weight: float                    # share of recitation time


@dataclass
class Layout:
    pages: list[Page]
    ar_size: int
    tr_size: int
    body_top: int
    body_bottom: int


def _chunks(words: list[str], k: int) -> list[str]:
    n = len(words)
    bounds = [round(i * n / k) for i in range(k + 1)]
    return [" ".join(words[bounds[i]:bounds[i + 1]]) for i in range(k)]


def _height(ar: str, tr: str, ar_size: int, tr_size: int) -> int:
    ar_lines = wrap(ar, font(F_ARABIC, ar_size), TEXT_W, AR)
    tr_lines = wrap(f"“{tr}”", font(F_TRANSLATION, tr_size), TEXT_W)
    return len(ar_lines) * round(ar_size * 1.9) + 80 + len(tr_lines) * round(tr_size * 1.5)


def plan_layout(ayah: Ayah, body_top: int, body_bottom: int) -> Layout:
    box_h = body_bottom - body_top
    ar_words, tr_words = ayah.arabic.split(), ayah.translation.split()
    for k in range(1, 13):
        if k > len(ar_words):
            break
        ar_parts, tr_parts = _chunks(ar_words, k), _chunks(tr_words, k)
        for ar_size in range(88, 51, -4):
            tr_size = max(32, round(ar_size * 0.48))
            if all(_height(a, t, ar_size, tr_size) <= box_h for a, t in zip(ar_parts, tr_parts)):
                total = sum(len(a) for a in ar_parts) or 1
                pages = [Page(a, t, len(a) / total) for a, t in zip(ar_parts, tr_parts)]
                return Layout(pages, ar_size, tr_size, body_top, body_bottom)
    raise ValueError(f"Could not lay out {ayah.key}")


# ---------------------------------------------------------------- layers

def base_layer(ayah: Ayah, topic: str, theme: str, reciter: str, handle: str,
               part: str = "") -> tuple[Image.Image, int, int]:
    """Static layer: dimming, glass panel, header, footer. Returns (img, body_top, body_bottom)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # dim the photo so text always reads (darker towards the bottom)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(95 + 85 * t)))
    # glass panel
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(panel).rounded_rectangle(PANEL, radius=46, fill=(6, 10, 14, 120),
                                            outline=(*GOLD, 150), width=2)
    img.alpha_composite(panel)
    cx = W // 2

    # topic title above the panel: large gold heading with glow
    topic_heading(img, topic, cx, 0, max_w=W - 150, size=68, bottom=PANEL[1] - 48,
                  with_ornament=False)
    hook_line(img, HOOK, cx, topic_heading.top - 34)

    # headline + surah name inside the panel
    y = PANEL[1] + 62
    gold_text(img, (cx, y), ayah.surah_name_ar, font(F_ARABIC, 46), AR, glow=False)
    y += 58
    if theme:
        f_head = font(F_HEADLINE, 56)
        lines = wrap(theme, f_head, TEXT_W)
        if len(lines) > 2:
            f_head = font(F_HEADLINE, 46)
            lines = wrap(theme, f_head, TEXT_W)
        for line in lines:
            shadowed_text(img, (cx, y + 32), line, f_head, WHITE)
            y += 66
        y += 6
    ornament(ImageDraw.Draw(img), cx, y + 14, 130)
    body_top = y + 50

    # footer inside the panel: the ayah reference only
    f_ref = font(F_UI, 34)
    fy = PANEL[3] - 70
    ornament(ImageDraw.Draw(img), cx, fy - 42, 130)
    shadowed_text(img, (cx, fy), f"Surah {ayah.surah_name_en} · {ayah.key}", f_ref, GOLD, blur=4)
    if part:
        ImageDraw.Draw(img).text((cx, fy + 44), part.upper(), font=font(F_UI_MED, 22),
                                 fill=MUTED, anchor="mm", **EN)
    body_bottom = fy - 80

    # branding under the panel + progress-bar track
    brand_mark(img, cx, PANEL[3] + 62)
    if handle:
        shadowed_text(img, (cx, PANEL[3] + 130), handle, font(F_UI_MED, 26), MUTED, blur=4)
    ImageDraw.Draw(img).rounded_rectangle([PANEL[0] + 40, PANEL[1] - 22, PANEL[2] - 40, PANEL[1] - 14],
                                          radius=4, fill=(255, 255, 255, 60))
    return img, body_top, body_bottom


def page_layer(page: Page, lay: Layout) -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx = W // 2
    f_ar, f_tr = font(F_ARABIC, lay.ar_size), font(F_TRANSLATION, lay.tr_size)
    ar_lines = wrap(page.arabic, f_ar, TEXT_W, AR)
    tr_lines = wrap(f"“{page.translation}”", f_tr, TEXT_W)
    ar_lh, tr_lh = round(lay.ar_size * 1.9), round(lay.tr_size * 1.5)
    total = len(ar_lines) * ar_lh + 80 + len(tr_lines) * tr_lh
    y = lay.body_top + (lay.body_bottom - lay.body_top - total) // 2
    for line in ar_lines:
        shadowed_text(img, (cx, y + ar_lh // 2), line, f_ar, WHITE, AR, blur=8)
        y += ar_lh
    d = ImageDraw.Draw(img)
    d.line([(cx - 60, y + 40), (cx + 60, y + 40)], fill=(*GOLD, 200), width=2)
    y += 80
    for line in tr_lines:
        shadowed_text(img, (cx, y + tr_lh // 2), line, f_tr, CREAM, blur=5)
        y += tr_lh
    return img


# ---------------------------------------------------------------- thumbnail

def thumbnail(bg: Path, ayah: Ayah, topic: str, topic_arabic: str, theme: str,
              handle: str, part: str, out: Path) -> Path:
    img = Image.open(bg).convert("RGB").resize((W, H))
    img = ImageEnhance.Color(img).enhance(1.15)
    img = img.convert("RGBA")
    shade = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shade)
    for y in range(H):
        t = abs(y / H - 0.5) * 2
        sd.line([(0, y), (W, y)], fill=(0, 0, 0, int(110 + 90 * t)))
    img.alpha_composite(shade)
    d = ImageDraw.Draw(img)
    cx = W // 2

    # series title, large and gold
    oy = topic_heading(img, topic, cx, 370, max_w=W - 140, size=82, min_size=56)
    hook_line(img, HOOK, cx, topic_heading.top - 40, size=46)
    if part:
        f_part = font(F_UI, 26)
        tw = f_part.getlength(part.upper())
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([cx - tw / 2 - 26, oy + 30, cx + tw / 2 + 26, oy + 78], radius=24,
                            fill=(*GOLD, 235))
        d.text((cx, oy + 54), part.upper(), font=f_part, fill=(25, 20, 10), anchor="mm", **EN)

    # big Arabic calligraphy of the topic (or the surah name)
    word = topic_arabic or ayah.surah_name_ar
    size = 230
    while size > 110 and font(F_ARABIC_TITLE, size).getlength(word, **AR) > W - 160:
        size -= 10
    gold_text(img, (cx, 760), word, font(F_ARABIC_TITLE, size), AR)

    # headline, last word in gold
    f_head = font(F_HEADLINE, 92)
    lines = wrap(theme or topic, f_head, W - 160)
    if len(lines) > 3:
        f_head = font(F_HEADLINE, 74)
        lines = wrap(theme or topic, f_head, W - 160)
    y = 1030
    for i, line in enumerate(lines):
        if i == len(lines) - 1 and len(lines) > 1 and " " not in line:
            gold_text(img, (cx, y), line, f_head, glow=False)
        elif i == len(lines) - 1 and " " in line:
            head, last = line.rsplit(" ", 1)
            wh = f_head.getlength(head + " ")
            total_w = wh + f_head.getlength(last)
            x0 = cx - total_w / 2
            shadowed_text(img, (x0, y), head + " ", f_head, WHITE, anchor="lm", blur=10)
            gold_text(img, (x0 + wh, y), last, f_head, anchor="lm", glow=False)
        else:
            shadowed_text(img, (cx, y), line, f_head, WHITE, blur=10)
        y += round(f_head.size * 1.18)

    # reference pill
    f_ref = font(F_UI_MED, 32)
    ref = f"Surah {ayah.surah_name_en} · {ayah.key}"
    tw = f_ref.getlength(ref)
    y += 40
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([cx - tw / 2 - 30, y - 30, cx + tw / 2 + 30, y + 30], radius=30,
                        fill=(0, 0, 0, 150), outline=(*GOLD, 220), width=2)
    d.text((cx, y), ref, font=f_ref, fill=GOLD, anchor="mm", **EN)
    brand_mark(img, cx, H - 420, logo_size=96, text_size=36)
    if handle:
        shadowed_text(img, (cx, H - 345), handle, font(F_UI_MED, 28), MUTED, blur=4)
    img.convert("RGB").save(out, quality=92)
    return out


# ---------------------------------------------------------------- video

def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{res.stderr[-2000:]}")
    return res.stdout


def media_seconds(path: Path) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def plan_repeats(audio_len: float, min_total: float = MIN_SECONDS) -> tuple[int, float]:
    """Recite again until the reel reaches min_total. Never cut long ayahs."""
    def length(r: int) -> float:
        return LEAD_IN + r * audio_len + (r - 1) * REPEAT_GAP + TAIL
    r = 1
    while length(r) < min_total and r < MAX_REPEATS:
        r += 1
    return r, max(length(r), min_total)


def make_reel(ayah: Ayah, audio: Path, bg: Path, out: Path, *, topic: str, theme: str,
              reciter: str, handle: str = "", part: str = "",
              min_total: float = MIN_SECONDS) -> float:
    if not features.check("raqm"):
        raise SystemExit("Pillow needs libraqm for Arabic (see README 'Setup').")
    alen = media_seconds(audio)
    repeats, total = plan_repeats(alen, min_total)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        base, body_top, body_bottom = base_layer(ayah, topic, theme, reciter, handle, part)
        base.save(tmp / "base.png")
        lay = plan_layout(ayah, body_top, body_bottom)
        for i, pg in enumerate(lay.pages):
            page_layer(pg, lay).save(tmp / f"page{i}.png")

        # when each page is on screen
        windows = []                              # (page index, start, end)
        if len(lay.pages) == 1:
            windows.append((0, 0.25, total))
        else:
            t = LEAD_IN
            for r in range(repeats):
                for i, pg in enumerate(lay.pages):
                    dur = alen * pg.weight
                    start = 0.25 if (r == 0 and i == 0) else t
                    end = t + dur if not (r == repeats - 1 and i == len(lay.pages) - 1) else total
                    windows.append((i, start, end))
                    t += dur
                t += REPEAT_GAP

        inputs = ["-loop", "1", "-framerate", str(FPS), "-i", str(bg),
                  "-i", str(audio),
                  "-loop", "1", "-framerate", str(FPS), "-i", str(tmp / "base.png")]
        for i, _, _ in windows:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str(tmp / f"page{i}.png")]
        track_w = PANEL[2] - PANEL[0] - 80
        Image.new("RGBA", (track_w, 8), (0, 0, 0, 0)).save(tmp / "canvas.png")
        inputs += ["-f", "lavfi", "-i", f"color=c=0xE8C478:s={track_w}x8:r={FPS}",
                   "-loop", "1", "-framerate", str(FPS), "-i", str(tmp / "canvas.png")]
        bar_idx = 3 + len(windows)

        nframes = int(total * FPS) + 1
        f = [f"[0:v]scale=1620:2880,zoompan=z='1+0.12*on/{nframes}':"
             f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
             f"eq=saturation=1.08,format=rgba[bg]",
             "[2:v]format=rgba,fade=t=in:st=0:d=0.6:alpha=1[base]",
             "[bg][base]overlay=0:0:shortest=0[v0]"]
        last = "v0"
        for n, (i, start, end) in enumerate(windows):
            src = 3 + n
            fade_out = "" if end >= total - 0.01 else f",fade=t=out:st={end - 0.3:.3f}:d=0.3:alpha=1"
            f.append(f"[{src}:v]format=rgba,fade=t=in:st={start:.3f}:d=0.45:alpha=1{fade_out}[p{n}]")
            f.append(f"[{last}][p{n}]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'[v{n + 1}]")
            last = f"v{n + 1}"
        # progress bar slides in on its own transparent canvas, so it never leaves the track
        f.append(f"[{bar_idx + 1}:v]format=rgba[canvas];[{bar_idx}:v]format=rgba[bar];"
                 f"[canvas][bar]overlay=x='-overlay_w+overlay_w*t/{total:.3f}':y=0[prog]")
        f.append(f"[{last}][prog]overlay=x={PANEL[0] + 40}:y={PANEL[1] - 22}[vb]")
        f.append(f"[vb]crop={W}:{H}:0:0,fade=t=in:st=0:d=0.4,"
                 f"fade=t=out:st={total - 0.6:.3f}:d=0.6,format=yuv420p[v]")
        # audio: lead-in, recitation repeated with gaps, loudness normalised for phones
        splits = "".join(f"[s{k}]" for k in range(repeats))
        pads = ";".join(f"[s{k}]apad=pad_dur={REPEAT_GAP if k < repeats - 1 else 0}[q{k}]"
                        for k in range(repeats))
        qs = "".join(f"[q{k}]" for k in range(repeats))
        f.append(f"[1:a]aresample=44100,asplit={repeats}{splits};{pads};"
                 f"{qs}concat=n={repeats}:v=0:a=1,adelay={int(LEAD_IN * 1000)}:all=1,"
                 f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,apad[a]")


        _run(["ffmpeg", "-y", "-v", "error", *inputs,
              "-filter_complex", ";".join(f), "-map", "[v]", "-map", "[a]",
              "-t", f"{total:.3f}", "-r", str(FPS),
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
              "-movflags", "+faststart", str(out)])
    return total
