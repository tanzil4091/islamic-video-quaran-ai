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

## Topic series: one short video per ayah

Make a whole series on a topic, one ayah per video, sized for Reels monetization
(18–30 seconds by default):

```bash
python make_topic_videos.py topics/business.json --handle "@YourPage"
python make_topic_videos.py topics/business.json --only 4:29 62:10     # just these
python make_topic_videos.py topics/business.json --min 20 --max 45     # other limits
```

Each video shows the series title, a short headline for the ayah, the Arabic, the
English translation and the reference, with the full recitation.

- **Short ayahs** are recited 2–3 times (a normal recitation style) to reach `--min`.
  The recitation is never cut or sped up.
- **Long ayahs** (one recitation longer than `--max`, e.g. 2:282) are skipped and listed
  in the report. Add `--allow-long` to keep them anyway.
- Output: `output/business/01_002_188.mp4` + `.txt` caption per ayah, plus `report.csv`
  with each video's length and status. Re-running skips videos already built.

`topics/business.json` starts with 34 ayahs on trade, honest weights and measures,
contracts, debt and riba. **Have someone knowledgeable review the list** before posting.
To find more, search the translation:

```bash
python find_verses.py trade sell buy measure usury debt --add-to topics/business.json
```

New finds are added with theme `REVIEW` and are not built until you replace that with
a headline (or delete them). Copy the file to start another topic, e.g.
`topics/patience.json`.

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
| `make_topic_videos.py` | Builds a topic series, one 18–30s video per ayah |
| `find_verses.py` | Searches the translation to find ayahs for a topic |
| `topics/business.json` | The business & trade ayah list |
| `make_ayah_image.py` | Renders image frames and captions |
| `post_to_facebook.py` | Publishes images or videos to your Page through the Graph API |
| `fonts/` | Noto Naskh Arabic, Noto Sans, Noto Sans Bengali (SIL Open Font License, `fonts/OFL.txt`) |

## Next steps

- Highlight each word as it is recited (word-timing data from Quran.com).
- Schedule: run `--daily` from cron or GitHub Actions, posting only after review.
