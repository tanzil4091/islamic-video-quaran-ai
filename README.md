# islamic-video-quaran-ai

A Quran content agent for a Facebook page. It makes:

- **Recitation videos** (1080×1920, for Reels): a real qari's recitation, the Arabic
  (Uthmani) text and the English translation on screen.
- **Daily ayah images** (1080×1350): Arabic + English (or Bangla) translation.

Each one comes with a ready-to-post caption.

Every word of Quran text comes from a verified source
([AlQuran.cloud](https://alquran.cloud/api), which serves the Tanzil-verified text and
published translations). The recitation is a **real recording** by a recognised qari, not
an AI voice, so tajweed and pronunciation are correct. The AI only writes the code and
does the layout.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

You also need **ffmpeg** for videos: `brew install ffmpeg` (macOS),
`sudo apt install ffmpeg` (Ubuntu/Debian), or download it from ffmpeg.org (Windows).

Arabic needs Pillow's **libraqm** support to join letters correctly. Check it:

```bash
python -c "from PIL import features; print(features.check('raqm'))"   # must print True
```

If it prints `False`, install libraqm (`brew install libraqm` on macOS,
`sudo apt install libraqm0` on Ubuntu/Debian) and reinstall Pillow.

## Make a recitation video

```bash
python make_ayah_video.py --ayah 2:255                       # Ayat al-Kursi
python make_ayah_video.py --range 1:1-1:7                    # all of Al-Fatiha
python make_ayah_video.py --range 112:1-112:4 --reciter ar.husary
python make_ayah_video.py --daily --handle "@YourPage"       # today's ayah in Quran order
python make_ayah_video.py --list-reciters
```

Output: `output/video_001_001-007.mp4` plus `output/video_001_001-007.txt` (caption).
Each ayah gets its own slide, timed to the recitation, with fades between them.

Reciters: Mishary Alafasy (default), Abdul Basit, Al-Husary, Al-Minshawi, Maher
Al-Muaiqly, As-Sudais. Any alquran.cloud audio edition id works with `--reciter`.

## Make an image

```bash
python make_ayah_image.py --ayah 2:255                         # English (default)
python make_ayah_image.py --ayah 2:255 --translation bn.bengali  # Bangla
python make_ayah_image.py --daily --handle "@YourPage"
python make_ayah_image.py --list-translations en
```

`--daily` starts at 1:1 on `--start-date` (default 2026-12-05) and moves one ayah per day.
Ayahs too long for one frame (for example 2:282) stop with a clear message.

## Post to Facebook

1. Create an app at developers.facebook.com and get a **Page access token** with
   `pages_manage_posts`.
2. Copy `.env.example` to `.env` and fill in `FB_PAGE_ID` and `FB_PAGE_TOKEN`.
3. Review, then publish:

```bash
python post_to_facebook.py output/video_001_001-007.mp4         # preview only
python post_to_facebook.py output/video_001_001-007.mp4 --yes   # publish video
python post_to_facebook.py output/ayah_002_255.png --yes        # publish image
```

Nothing is posted without `--yes`. Have someone knowledgeable check each post first.

## Files

| File | What it does |
|---|---|
| `quran_source.py` | Fetches and caches verified text, translations and recitation audio |
| `make_ayah_video.py` | Builds the recitation video with ffmpeg |
| `make_ayah_image.py` | Renders image frames and captions |
| `post_to_facebook.py` | Publishes images or videos to your Page through the Graph API |
| `fonts/` | Noto Naskh Arabic, Noto Sans, Noto Sans Bengali (SIL Open Font License, `fonts/OFL.txt`) |

## Next steps

- Highlight each word as it is recited (word-timing data from Quran.com).
- Schedule: run `--daily` from cron or GitHub Actions, posting only after review.
