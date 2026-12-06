"""TA monogram logo for Tanzil Ansari.

    python logo.py        # writes assets/logo_ta.png (transparent) and
                          # assets/logo_ta_profile.png (square, for the Page photo)

reel.py also calls make_logo() to place the badge on every reel and thumbnail.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
F_MONO = ROOT / "fonts" / "PlayfairDisplay-Bold.ttf"
F_NAME = ROOT / "fonts" / "Poppins-SemiBold.ttf"

GOLD_LIGHT = (255, 230, 165)
GOLD = (226, 186, 106)
GOLD_DEEP = (166, 120, 52)
NIGHT = (9, 22, 24)
EMERALD = (14, 52, 46)


def _gold_fill(mask: Image.Image) -> Image.Image:
    """Diagonal gold gradient shaped by `mask`."""
    w, h = mask.size
    grad = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(grad)
    for i in range(w + h):
        t = i / (w + h)
        if t < 0.5:
            c = tuple(round(a + (b - a) * t * 2) for a, b in zip(GOLD_LIGHT, GOLD))
        else:
            c = tuple(round(a + (b - a) * (t - 0.5) * 2) for a, b in zip(GOLD, GOLD_DEEP))
        d.line([(i, 0), (i - h, h)], fill=(*c, 255), width=2)
    grad.putalpha(mask)
    return grad


def make_logo(size: int = 1024) -> Image.Image:
    """Round TA badge on a transparent background."""
    s = size * 2                                     # draw large, scale down for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    c = s / 2

    # soft outer glow
    glow = Image.new("L", (s, s), 0)
    ImageDraw.Draw(glow).ellipse([s * 0.04, s * 0.04, s * 0.96, s * 0.96], fill=150)
    glow_img = Image.new("RGBA", (s, s), (*GOLD_DEEP, 0))
    glow_img.putalpha(glow.filter(ImageFilter.GaussianBlur(s * 0.025)))
    img.alpha_composite(glow_img)

    # dark disc with a subtle radial gradient
    disc = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    r0 = s * 0.44
    for k in range(60, 0, -1):
        t = k / 60
        col = tuple(round(a + (b - a) * (1 - t)) for a, b in zip(NIGHT, EMERALD))
        rr = r0 * t
        dd.ellipse([c - rr, c - rr * 1.0, c + rr, c + rr], fill=(*col, 255))
    img.alpha_composite(disc)

    # gold rings
    rings = Image.new("L", (s, s), 0)
    rd = ImageDraw.Draw(rings)
    rd.ellipse([c - s * 0.455, c - s * 0.455, c + s * 0.455, c + s * 0.455], outline=255, width=int(s * 0.022))
    rd.ellipse([c - s * 0.405, c - s * 0.405, c + s * 0.405, c + s * 0.405], outline=255, width=int(s * 0.006))

    # eight-pointed star outline behind the letters
    star_r = s * 0.36
    for rot in (0, 45):
        pts = [(c + star_r * math.cos(math.radians(rot + 90 * k + 45)),
                c + star_r * math.sin(math.radians(rot + 90 * k + 45))) for k in range(4)]
        rd.polygon(pts, outline=90, width=int(s * 0.004))

    # small diamonds at top and bottom of the inner ring
    for y in (c - s * 0.405, c + s * 0.405):
        dsz = s * 0.022
        rd.polygon([(c, y - dsz), (c + dsz, y), (c, y + dsz), (c - dsz, y)], fill=255)
    img.alpha_composite(_gold_fill(rings))

    # TA monogram
    f = ImageFont.truetype(str(F_MONO), int(s * 0.36))
    letters = Image.new("L", (s, s), 0)
    ImageDraw.Draw(letters).text((c, c + s * 0.01), "TA", font=f, fill=255, anchor="mm")
    shadow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    shadow.putalpha(letters.filter(ImageFilter.GaussianBlur(s * 0.008)).point(lambda v: int(v * 0.8)))
    img.alpha_composite(shadow, (0, int(s * 0.008)))
    img.alpha_composite(_gold_fill(letters))

    return img.resize((size, size), Image.LANCZOS)


def make_profile(size: int = 1024) -> Image.Image:
    """Square version with a background, for the Facebook Page profile photo."""
    bg = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(bg)
    for y in range(size):
        t = y / size
        d.line([(0, y), (size, y)], fill=(*tuple(round(a + (b - a) * t) for a, b in zip(EMERALD, NIGHT)), 255))
    logo = make_logo(int(size * 0.86))
    off = (size - logo.width) // 2
    bg.alpha_composite(logo, (off, off))
    return bg.convert("RGB")


def make_channel(size: int = 1024) -> Image.Image:
    """Channel / Page profile picture in the reel style: dawn sky, rising sun with
    rays, dunes, and the gold TA badge in front. Everything important sits inside
    the centre circle, so it survives the round crop on YouTube and Facebook."""
    import random

    s = size * 2
    c = s / 2
    sun = (c, s * 0.80)
    stops = [(0.00, (6, 10, 32)), (0.35, (24, 24, 66)), (0.58, (86, 50, 94)),
             (0.72, (206, 118, 86)), (0.80, (248, 186, 106)), (0.86, (110, 60, 36)),
             (1.00, (14, 8, 5))]
    img = Image.new("RGB", (s, s))
    d = ImageDraw.Draw(img)
    for y in range(s):
        t = y / (s - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0)
                d.line([(0, y), (s, y)], fill=tuple(round(a + (b - a) * k) for a, b in zip(c0, c1)))
                break
    img = img.convert("RGBA")

    rnd = random.Random(3)
    stars = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for _ in range(140):
        x, y = rnd.uniform(0, s), rnd.uniform(0, s * 0.5)
        r = rnd.choice([2, 2, 3, 4])
        sd.ellipse([x - r, y - r, x + r, y + r],
                   fill=(255, 245, 220, int(230 * (1 - y / (s * 0.5)) * rnd.uniform(0.4, 1))))
    img.alpha_composite(stars)

    # rays fanning up from the sun
    rays = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    for k in range(18):
        a0 = math.pi + math.pi * (k + 0.5) / 18
        w = math.radians(1.2 if k % 2 else 2.0)
        L = s * 1.2
        rd.polygon([sun, (sun[0] + L * math.cos(a0 - w), sun[1] + L * math.sin(a0 - w)),
                    (sun[0] + L * math.cos(a0 + w), sun[1] + L * math.sin(a0 + w))],
                   fill=(255, 214, 150, 45 if k % 2 else 70))
    rays = rays.filter(ImageFilter.GaussianBlur(s * 0.01))
    # rays fade out towards the top of the sky
    fade = Image.linear_gradient("L").resize((s, s)).point(lambda v: min(255, int(v * 1.3)))
    rays.putalpha(Image.composite(rays.getchannel("A"), Image.new("L", (s, s), 0), fade))
    img.alpha_composite(rays)

    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in ((0.42, 70), (0.28, 110), (0.16, 170), (0.08, 230)):
        rr = s * r
        gd.ellipse([sun[0] - rr, sun[1] - rr, sun[0] + rr, sun[1] + rr], fill=(255, 205, 125, a))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s * 0.05)))

    for base, amp, col, ph in ((0.86, 0.025, (72, 40, 22), 0.4), (0.91, 0.03, (40, 22, 13), 2.1),
                               (0.96, 0.025, (18, 10, 6), 4.0)):
        pts = [(x, s * base + s * amp * math.sin(ph + 2.4 * x / s * math.pi))
               for x in range(0, s + 20, 20)]
        dune = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        ImageDraw.Draw(dune).polygon(pts + [(s, s), (0, s)], fill=(*col, 255))
        img.alpha_composite(dune)

    badge = make_logo(int(s * 0.66))
    img.alpha_composite(badge, (int(c - badge.width / 2), int(s * 0.43 - badge.height / 2)))
    return img.resize((size, size), Image.LANCZOS).convert("RGB")


_cache: dict[int, Image.Image] = {}


def logo_at(size: int) -> Image.Image:
    if size not in _cache:
        _cache[size] = make_logo(max(size * 4, 256)).resize((size, size), Image.LANCZOS)
    return _cache[size]


def main() -> int:
    ASSETS.mkdir(exist_ok=True)
    make_logo(1024).save(ASSETS / "logo_ta.png")
    make_profile(1024).save(ASSETS / "logo_ta_profile.png", quality=95)
    print(f"Wrote {ASSETS / 'logo_ta.png'} and {ASSETS / 'logo_ta_profile.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
