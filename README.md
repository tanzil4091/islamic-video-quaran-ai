# islamic-video-quaran-ai

An AI agent for a Quran Reels page. **Tell it a topic, and it does the rest:**

```bash
python agent.py run "patience" --handle "@YourPage"
```

1. **Finds the ayahs.** Claude suggests references and search words for the topic. Every
   reference is checked against the verified Quran text, then Claude reads the *real*
   translation of each candidate and keeps only the ones clearly about the topic.
   The AI never writes Quran text.
2. **Makes a reel per ayah** (1080×1920): background photo matched to the ayah's meaning
   with a slow zoom, glass panel, Amiri Quran Arabic, Playfair headings, Open Sans translation, animated
   text and a gold progress bar, plus the full recitation by a real qari.
   - Under 18 seconds? The recitation is repeated until it reaches 18 s.
   - Long ayah? Kept in full, never cut. Text too long for one screen is shown as
     pages timed to the recitation.
   Each reel is branded **By Tanzil Ansari** with the TA logo. Only the surah and ayah
   number are shown as the reference (no reciter, translator or photo names).
3. **Makes a thumbnail per reel:** the topic in Arabic calligraphy, the ayah's
   headline and its reference, on the same background.
4. **Posts to Facebook Reels** with the thumbnail, one or a few at a time.

Text and translation come from [AlQuran.cloud](https://alquran.cloud/api) (Tanzil-verified
text, Saheeh International translation). Recitations are real recordings.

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

## Branding

`python logo.py` writes the TA logo to `assets/logo_ta.png` (transparent) and
`assets/logo_ta_profile.png` (square, for your Facebook Page profile photo). To change the
name shown on reels, set `BRAND_NAME` in `.env`.

Each reel and thumbnail opens with the hook **"Do you know what Allah said?"** above the
topic title. Change it with `HOOK_TEXT` in `.env`, or set it empty to turn it off.

## Keys

Copy `.env.example` to `.env` and fill in:

| Key | What for | Where |
|---|---|---|
| `ANTHROPIC_API_KEY` | topic research | console.anthropic.com |
| `PEXELS_API_KEY` | background photos (optional) | pexels.com/api (free) |
| `FB_PAGE_ID`, `FB_PAGE_TOKEN` | posting | developers.facebook.com, Page token with `pages_manage_posts`, `pages_read_engagement`, `pages_show_list` |

Without a Pexels key the agent uses generated Islamic geometric backgrounds. You can also
drop your own photos into `backgrounds/<topic-slug>/` or `backgrounds/`.

## The agent

```bash
python agent.py run "patience" --handle "@YourPage"     # research + build every reel
python agent.py run "rights of parents" --max 20        # cap the number of ayahs
python agent.py status patience                         # what is built / posted
python agent.py post patience --count 1                 # preview the next reel
python agent.py post patience --count 1 --yes           # publish it
python agent.py run "patience" --post 1 --yes           # build, then publish one
```

- Research is saved to `topics/<slug>.json`. **Open it and check it**: remove ayahs you
  don't want, edit headlines (`theme`) or photo searches (`bg`). Re-running `run` uses
  your edited file; add `--refresh` to research again.
- Output goes to `output/<slug>/`: `NN_S_A.mp4`, `NN_S_A_thumb.jpg`, `NN_S_A.txt`
  (caption) and `manifest.json` (lengths, status, what's posted). Re-running skips reels
  already built.
- `post` only publishes reels not posted yet, in order. Post one or two a day (for example
  with cron: `0 18 * * * cd /path && .venv/bin/python agent.py post patience --yes`)
  rather than all at once.
- Other options: `--reciter ar.husary`, `--min-seconds 20`, `--only 2:153 2:155`, `--force`.

## Older single-purpose scripts

The scripts below still work for one-off images and videos.

### Make a recitation video

```bash
python make_ayah_video.py --ayah 2:255                       # Ayat al-Kursi
python make_ayah_video.py --range 1:1-1:7                    # all of Al-Fatiha
python make_ayah_video.py --range 112:1-112:4 --reciter ar.husary
python make_ayah_video.py --daily --handle "@YourPage"       # today's ayah in Quran order
python make_ayah_video.py --list-reciters
```

Output: `output/video_001_001-007.mp4` plus `output/video_001_001-007.txt` (caption).
Each ayah gets its own slide, timed to the recitation, with fades between them.

Reciters: Al-Husary (default; Alafasy recordings get copyright-matched on Facebook), Mishary Alafasy, Abdul Basit, Al-Minshawi, Maher
Al-Muaiqly, As-Sudais. Any alquran.cloud audio edition id works with `--reciter`.

### Topic series (fixed list)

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

### Make an image

```bash
python make_ayah_image.py --ayah 2:255                         # English (default)
python make_ayah_image.py --ayah 2:255 --translation bn.bengali  # Bangla
python make_ayah_image.py --daily --handle "@YourPage"
python make_ayah_image.py --list-translations en
```

`--daily` starts at 1:1 on `--start-date` (default 2026-12-05) and moves one ayah per day.
Ayahs too long for one frame (for example 2:282) stop with a clear message.

### Post to Facebook (images and plain videos)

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
| `make_surah_reel.py` | Reels in the "Opening" dawn design: a whole surah (`--surah 1`) or one reel per topic ayah (`--topic topics/business.json --count 5 --post`). Skips ayahs already posted; `--post` publishes 5 min apart |
| `fb_connect.py` | One-time Facebook Page connection: saves a never-expiring Page token to `.env` |
| `gallery.py` | Local web page (http://localhost:8000) to watch everything in `output/` with thumbnails and captions |
| `agent.py` | The agent: research, build, post, status |
| `topic_research.py` | Claude + verified index: topic to checked ayah list |
| `reel.py` | Animated reel renderer and thumbnails |
| `backgrounds.py` | Pexels photos, your photos, or generated patterns |
| `logo.py` | TA logo and profile picture |
| `fb_reels.py` | Facebook Reels upload with thumbnail, posting queue |
| `quran_source.py` | Fetches and caches verified text, translations and recitation audio |
| `make_ayah_video.py` | Builds the recitation video with ffmpeg |
| `make_topic_videos.py` | Builds a topic series, one 18–30s video per ayah |
| `find_verses.py` | Searches the translation to find ayahs for a topic |
| `topics/business.json` | The business & trade ayah list |
| `make_ayah_image.py` | Renders image frames and captions |
| `post_to_facebook.py` | Publishes images or videos to your Page through the Graph API |
| `fonts/` | Amiri Quran, Reem Kufi, Playfair Display, Open Sans, Lora, Poppins, Noto (all SIL Open Font License) |

## Next steps

- Highlight each word as it is recited (word-timing data from Quran.com).
- Add Instagram Reels posting with the same files.
