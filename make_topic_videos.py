"""Make one short recitation video per ayah for a whole topic.

    python make_topic_videos.py topics/business.json
    python make_topic_videos.py topics/business.json --only 4:29 62:10
    python make_topic_videos.py topics/business.json --reciter ar.husary --handle "@YourPage"
    python make_topic_videos.py topics/business.json --allow-long

Each video holds one ayah: real recitation + Arabic + English translation,
1080x1920, between --min and --max seconds (default 18-30):
  * short ayahs are recited 2-3 times (never cut or sped up) to reach --min
  * ayahs whose single recitation is longer than --max are skipped and listed,
    unless you pass --allow-long

Output: output/<slug>/NN_S_A.mp4 + .txt caption per ayah, and report.csv.
Already-built videos are skipped, so you can stop and re-run any time.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path

from make_ayah_image import OUT_DIR, render
from make_ayah_video import LEAD_IN, TAIL, audio_seconds, make_segment
from quran_source import (DEFAULT_ENGLISH_EDITION, DEFAULT_RECITER, RECITERS, get_audio,
                          get_ayah)


def topic_caption(ayah, theme: str, topic: str, reciter_name: str, hashtags: str) -> str:
    return (
        f"{theme}\n\n"
        f"\"{ayah.translation}\"\n\n"
        f"— Surah {ayah.surah_name_en} ({ayah.surah_meaning_en}) {ayah.key}\n"
        f"Recitation: {reciter_name} · Translation: {ayah.translation_name}\n\n"
        f"Series: {topic}\n{hashtags}\n"
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("topic_file", type=Path)
    p.add_argument("--only", nargs="+", metavar="S:A", help="build just these refs")
    p.add_argument("--reciter", default=DEFAULT_RECITER)
    p.add_argument("--translation", default=DEFAULT_ENGLISH_EDITION)
    p.add_argument("--handle", default="", help="page name on screen, e.g. @YourPage")
    p.add_argument("--min", type=float, default=18.0, help="minimum seconds (default 18)")
    p.add_argument("--max", type=float, default=30.0, help="maximum seconds (default 30)")
    p.add_argument("--allow-long", action="store_true", help="keep ayahs longer than --max")
    p.add_argument("--force", action="store_true", help="rebuild videos that already exist")
    a = p.parse_args(argv)

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed or not on PATH (see README).")
    topic = json.loads(a.topic_file.read_text(encoding="utf-8"))
    verses = topic["verses"]
    if a.only:
        verses = [v for v in verses if v["ref"] in set(a.only)]
    verses = [v for v in verses if v.get("theme") != "REVIEW"]   # unreviewed finds
    reciter_name = RECITERS.get(a.reciter, a.reciter)
    hashtags = topic.get("hashtags", "#Quran #Islam")

    out_dir = OUT_DIR / topic.get("slug", a.topic_file.stem)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []

    for i, v in enumerate(verses, 1):
        ref, theme = v["ref"], v.get("theme", "")
        s, n = ref.split(":")
        stem = f"{i:02d}_{int(s):03d}_{int(n):03d}"
        mp4, txt = out_dir / f"{stem}.mp4", out_dir / f"{stem}.txt"
        row = {"no": i, "ref": ref, "theme": theme, "file": mp4.name, "seconds": "", "status": ""}
        print(f"[{i}/{len(verses)}] {ref}  {theme}")
        try:
            if mp4.exists() and not a.force:
                row.update(seconds=f"{audio_seconds(mp4):.1f}", status="exists")
                rows.append(row)
                continue
            ayah = get_ayah(ref, a.translation)
            audio = get_audio(ref, a.reciter)
            single = LEAD_IN + audio_seconds(audio) + TAIL
            if single > a.max and not a.allow_long:
                row.update(seconds=f"{single:.1f}", status=f"skipped: longer than {a.max:g}s")
                print(f"    skipped ({single:.1f}s > {a.max:g}s)")
                rows.append(row)
                continue
            with tempfile.TemporaryDirectory() as tmp:
                frame = Path(tmp) / "frame.png"
                render(ayah, a.handle, size=(1080, 1920), reciter_name=reciter_name,
                       topic=topic["topic"], theme=theme).save(frame)
                length = make_segment(frame, audio, mp4, min_total=a.min, max_total=a.max)
            txt.write_text(topic_caption(ayah, theme, topic["topic"], reciter_name, hashtags),
                           encoding="utf-8")
            row.update(seconds=f"{length:.1f}", status="ok")
            print(f"    {length:.1f}s -> {mp4}")
        except Exception as e:                       # keep going with the rest
            row["status"] = f"error: {e}"
            print(f"    ERROR: {e}")
        rows.append(row)

    report = out_dir / "report.csv"
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["no"])
        w.writeheader()
        w.writerows(rows)
    ok = sum(r["status"] in ("ok", "exists") for r in rows)
    print(f"\n{ok}/{len(rows)} videos ready in {out_dir}\nReport: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
