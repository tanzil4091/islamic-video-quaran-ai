# islamic-video-quaran-ai

A Quran content agent for a Facebook page. Step 1: a **daily ayah image**
with the Arabic (Uthmani) text and a Bangla translation, plus a ready-to-post caption.

Every word of Quran text comes from a verified source
([AlQuran.cloud](https://alquran.cloud/api), which serves the Tanzil-verified text and
published translations). The AI only writes the code and does the layout. It never
writes or "remembers" verses itself.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Arabic and Bangla need Pillow's **libraqm** support to join letters correctly. Check it:

```bash
python -c "from PIL import features; print(features.check('raqm'))"   # must print True
```

If it prints `False`, install libraqm (`brew install libraqm` on macOS,
`sudo apt install libraqm0` on Ubuntu/Debian) and reinstall Pillow.

## Make an image

```bash
python make_ayah_image.py --ayah 2:255                    # a specific ayah
python make_ayah_image.py --daily                         # today's ayah, in Quran order
python make_ayah_image.py --ayah 94:5 --handle "@YourPage"
python make_ayah_image.py --list-translations bn          # other Bangla translations
python make_ayah_image.py --ayah 2:255 --translation en.sahih   # English instead
```

Output lands in `output/`: `ayah_002_255.png` (1080×1350) and `ayah_002_255.txt` (caption).

`--daily` starts at 1:1 on `--start-date` (default 2026-12-05) and moves one ayah per day.
Ayahs too long for one image (for example 2:282) stop with a clear message; pick another
or split them into a carousel.

## Post to Facebook

1. Create an app at developers.facebook.com and get a **Page access token** with
   `pages_manage_posts`.
2. Copy `.env.example` to `.env` and fill in `FB_PAGE_ID` and `FB_PAGE_TOKEN`.
3. Review, then publish:

```bash
python post_to_facebook.py output/ayah_002_255.png         # preview only
python post_to_facebook.py output/ayah_002_255.png --yes   # publish
```

Nothing is posted without `--yes`. Have someone knowledgeable check each post first.

## Files

| File | What it does |
|---|---|
| `quran_source.py` | Fetches and caches verified Arabic text + translation |
| `make_ayah_image.py` | Renders the image and caption |
| `post_to_facebook.py` | Publishes to your Page through the Graph API |
| `fonts/` | Noto Naskh Arabic and Noto Sans Bengali (SIL Open Font License, see `fonts/OFL.txt`) |

## Next steps

- Recitation video: add audio from a recognised qari (e.g. everyayah.com) with FFmpeg.
- Schedule: run `--daily` from cron or GitHub Actions, posting only after review.
