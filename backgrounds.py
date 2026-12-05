"""Background images for reels.

Order of preference for each ayah:
  1. Pexels photo matching the ayah's background phrase (needs PEXELS_API_KEY,
     free at pexels.com/api). Portrait, no repeats within a series.
  2. Your own images in backgrounds/<topic-slug>/ or backgrounds/ (jpg/png).
  3. A generated Islamic geometric-pattern background (always works offline).

Every result is cropped to 1080x1920 and cached in cache/bg/.
"""

from __future__ import annotations

import hashlib
import math
import os
import random
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).parent
CACHE = ROOT / "cache" / "bg"
USER_BG = ROOT / "backgrounds"
SIZE = (1080, 1920)

# Palettes for generated backgrounds: (top, bottom, line/accent)
PALETTES = [
    ((10, 46, 52), (3, 14, 20), (201, 168, 92)),     # teal night + gold
    ((26, 22, 58), (6, 6, 20), (214, 180, 110)),     # indigo + gold
    ((52, 30, 14), (14, 8, 4), (230, 190, 120)),     # desert dusk
    ((8, 48, 30), (2, 14, 9), (210, 180, 100)),      # emerald
    ((40, 14, 30), (10, 3, 9), (220, 170, 120)),     # maroon
]


def cover(img: Image.Image, size=SIZE) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), size, Image.LANCZOS, centering=(0.5, 0.45))


# ---------------------------------------------------------------- 1. Pexels

def pexels_search(query: str, key: str, per_page: int = 15) -> list[dict]:
    r = requests.get("https://api.pexels.com/v1/search",
                     params={"query": query, "orientation": "portrait", "per_page": per_page},
                     headers={"Authorization": key}, timeout=30)
    r.raise_for_status()
    return r.json().get("photos", [])


def from_pexels(query: str, used: set[str]) -> tuple[Path, str] | None:
    key = os.environ.get("PEXELS_API_KEY")
    if not key or not query:
        return None
    for q in (query, " ".join(query.split()[:2]) + " nature"):
        for photo in pexels_search(q, key):
            pid = f"pexels-{photo['id']}"
            if pid in used:
                continue
            out = CACHE / f"{pid}.jpg"
            if not out.exists():
                src = photo["src"].get("large2x") or photo["src"]["original"]
                data = requests.get(src, timeout=60).content
                CACHE.mkdir(parents=True, exist_ok=True)
                tmp = out.with_suffix(".raw")
                tmp.write_bytes(data)
                cover(Image.open(tmp)).save(out, quality=92)
                tmp.unlink()
            credit = f"Photo: {photo.get('photographer', 'Pexels')} / Pexels"
            return out, credit
    return None


# ---------------------------------------------------------------- 2. your own images

def from_folder(slug: str, used: set[str]) -> tuple[Path, str] | None:
    for folder in (USER_BG / slug, USER_BG):
        if not folder.is_dir():
            continue
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        for f in files:
            pid = f"local-{f.name}"
            if pid in used:
                continue
            out = CACHE / f"{pid}.jpg"
            if not out.exists():
                CACHE.mkdir(parents=True, exist_ok=True)
                cover(Image.open(f)).save(out, quality=92)
            return out, ""
    return None


# ---------------------------------------------------------------- 3. generated pattern

def _star(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color, width: int):
    """Eight-pointed star (two overlapping squares) - a classic Islamic motif."""
    for rot in (0, 45):
        pts = [(cx + r * math.cos(math.radians(rot + 90 * k + 45)),
                cy + r * math.sin(math.radians(rot + 90 * k + 45))) for k in range(4)]
        d.polygon(pts, outline=color, width=width)
    d.ellipse([cx - r * 0.38, cy - r * 0.38, cx + r * 0.38, cy + r * 0.38], outline=color, width=width)


def generated(seed: str) -> tuple[Path, str]:
    out = CACHE / f"gen-{hashlib.md5(seed.encode()).hexdigest()[:10]}.jpg"
    if out.exists():
        return out, ""
    rnd = random.Random(seed)
    top, bottom, accent = rnd.choice(PALETTES)
    w, h = SIZE
    img = Image.new("RGB", SIZE)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))

    # soft light from above
    glow = Image.new("L", SIZE, 0)
    ImageDraw.Draw(glow).ellipse([w * 0.05, -h * 0.25, w * 0.95, h * 0.45], fill=110)
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.composite(Image.new("RGB", SIZE, tuple(min(255, c + 60) for c in top)), img, glow)

    # tiled star pattern
    pattern = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pattern)
    step = rnd.choice([150, 180, 216])
    for row, y in enumerate(range(-step, h + step, step)):
        off = step / 2 if row % 2 else 0
        for x in range(-step, w + step, step):
            _star(pd, x + off, y, step * 0.42, (*accent, 34), 2)
    img = Image.alpha_composite(img.convert("RGBA"), pattern)

    # floating light specks (bokeh)
    bokeh = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    bd = ImageDraw.Draw(bokeh)
    for _ in range(26):
        x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(8, 46)
        bd.ellipse([x - r, y - r, x + r, y + r], fill=(*accent, rnd.randint(14, 40)))
    bokeh = bokeh.filter(ImageFilter.GaussianBlur(6))
    img = Image.alpha_composite(img, bokeh).convert("RGB")

    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    return out, ""


def pick_background(query: str, slug: str, used: set[str], seed: str) -> tuple[Path, str]:
    """Return (image path, credit line). Adds the chosen id to `used`."""
    for finder in (lambda: from_pexels(query, used), lambda: from_folder(slug, used)):
        try:
            found = finder()
        except Exception as e:                # network/API trouble: fall through
            print(f"    background lookup failed ({e}); trying next source")
            found = None
        if found:
            used.add(found[0].stem)
            return found
    return generated(seed)
