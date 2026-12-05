"""Make a recitation video: real qari audio + Arabic text + English translation.

Examples
    python make_ayah_video.py --ayah 2:255
    python make_ayah_video.py --range 1:1-1:7                 # all of Al-Fatiha
    python make_ayah_video.py --range 112:1-112:4 --reciter ar.husary
    python make_ayah_video.py --daily --handle "@YourPage"
    python make_ayah_video.py --list-reciters

Output: output/<name>.mp4 (1080x1920, 9:16 for Reels) and a caption .txt.
Requires ffmpeg on your PATH.

The recitation is a real recording by a recognised qari, not AI-generated,
so tajweed and pronunciation are correct.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from make_ayah_image import OUT_DIR, daily_number, render
from quran_source import (DEFAULT_ENGLISH_EDITION, DEFAULT_RECITER, RECITERS, Ayah,
                          get_audio, get_ayah)

VIDEO_SIZE = (1080, 1920)
LEAD_IN = 0.6      # seconds of silence before each ayah
TAIL = 1.0         # seconds held after each ayah
FADE = 0.5


def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd[:3])} ...\n{res.stderr[-1500:]}")
    return res.stdout


def audio_seconds(path: Path) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


REPEAT_GAP = 1.2   # silence between repeats of the same ayah
MAX_REPEATS = 3


def plan_repeats(audio_len: float, min_total: float, max_total: float = 30.0) -> tuple[int, float]:
    """How many times to recite so the clip lands in [min_total, max_total].

    Repeating an ayah is a normal recitation/memorisation style; the recitation
    is never cut or sped up. If one more repeat would overshoot max_total, the
    final frame is held a little longer instead. Returns (repeats, length)."""
    def length(r: int) -> float:
        return LEAD_IN + r * audio_len + (r - 1) * REPEAT_GAP + TAIL

    r = 1
    while length(r) < min_total and r < MAX_REPEATS and length(r + 1) <= max_total:
        r += 1
    return r, max(length(r), min_total)


def make_segment(frame: Path, audio: Path, out: Path, min_total: float = 0.0,
                 max_total: float = 30.0) -> float:
    """One still frame + its recitation (repeated if needed), with fades.
    Returns the clip length in seconds."""
    alen = audio_seconds(audio)
    repeats, total = plan_repeats(alen, min_total, max_total)
    delay_ms = int(LEAD_IN * 1000)
    parts = "".join(f"[s{i}]" for i in range(repeats))
    pads = ";".join(
        f"[s{i}]apad=pad_dur={REPEAT_GAP if i < repeats - 1 else 0}[p{i}]" for i in range(repeats))
    plist = "".join(f"[p{i}]" for i in range(repeats))
    audio_chain = (f"[1:a]aresample=44100,asplit={repeats}{parts};{pads};"
                   f"{plist}concat=n={repeats}:v=0:a=1,adelay={delay_ms}:all=1,apad[a]")
    vf = (f"[0:v]fade=t=in:st=0:d={FADE},fade=t=out:st={total - FADE:.3f}:d={FADE},"
          f"format=yuv420p[v];{audio_chain}")
    _run(["ffmpeg", "-y", "-v", "error",
          "-loop", "1", "-framerate", "30", "-i", str(frame), "-i", str(audio),
          "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
          "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "20",
          "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
          "-movflags", "+faststart", str(out)])
    return total


def concat(segments: list[Path], out: Path) -> None:
    if len(segments) == 1:
        shutil.copyfile(segments[0], out)
        return
    listing = out.with_suffix(".list.txt")
    listing.write_text("".join(f"file '{s.as_posix()}'\n" for s in segments), encoding="utf-8")
    try:
        _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
              "-c", "copy", "-movflags", "+faststart", str(out)])
    finally:
        listing.unlink(missing_ok=True)


def parse_range(text: str) -> list[str]:
    m = re.fullmatch(r"\s*(\d+):(\d+)\s*-\s*(?:(\d+):)?(\d+)\s*", text)
    if not m:
        raise ValueError("Use --range like 1:1-1:7 (same surah)")
    s1, a1, s2, a2 = int(m[1]), int(m[2]), int(m[3] or m[1]), int(m[4])
    if s1 != s2 or a2 < a1:
        raise ValueError("A range must stay inside one surah, e.g. 1:1-1:7")
    if a2 - a1 >= 30:
        raise ValueError("Keep ranges to 30 ayahs or fewer per video")
    return [f"{s1}:{a}" for a in range(a1, a2 + 1)]


def video_caption(ayahs: list[Ayah], reciter_name: str, hashtags: str) -> str:
    first, last = ayahs[0], ayahs[-1]
    ref = first.key if len(ayahs) == 1 else f"{first.key}-{last.ayah}"
    parts = []
    for a in ayahs:
        num = f"({a.ayah}) " if len(ayahs) > 1 else ""
        parts.append(f"{num}{a.translation}")
    return (
        "\n".join(parts) + "\n\n"
        f"— Surah {first.surah_name_en} ({first.surah_meaning_en}) {ref}\n"
        f"Recitation: {reciter_name}\n"
        f"Translation: {first.translation_name}\n\n"
        f"{hashtags}\n"
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ayah", help="one ayah, e.g. 2:255")
    g.add_argument("--range", help="several ayahs of one surah, e.g. 1:1-1:7")
    g.add_argument("--daily", action="store_true", help="today's ayah in Quran order")
    g.add_argument("--list-reciters", action="store_true")
    p.add_argument("--start-date", default="2026-12-05", help="start of the --daily sequence")
    p.add_argument("--reciter", default=DEFAULT_RECITER, help=f"default {DEFAULT_RECITER}")
    p.add_argument("--translation", default=DEFAULT_ENGLISH_EDITION, help="default en.sahih")
    p.add_argument("--handle", default="", help="page name shown on screen, e.g. @YourPage")
    p.add_argument("--hashtags", default="#Quran #QuranRecitation #Islam #DailyAyah")
    a = p.parse_args(argv)

    if a.list_reciters:
        for k, v in RECITERS.items():
            print(f"{k:<26} {v}")
        print("\nOther alquran.cloud audio editions also work with --reciter.")
        return 0
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("ffmpeg is not installed or not on PATH (see README).")

    if a.range:
        refs = parse_range(a.range)
    elif a.daily:
        refs = [daily_number(dt.date.fromisoformat(a.start_date))]
    else:
        refs = [a.ayah]
    reciter_name = RECITERS.get(a.reciter, a.reciter)

    ayahs = [get_ayah(r, a.translation) for r in refs]
    OUT_DIR.mkdir(exist_ok=True)
    first, last = ayahs[0], ayahs[-1]
    stem = f"video_{first.surah:03d}_{first.ayah:03d}"
    if len(ayahs) > 1:
        stem += f"-{last.ayah:03d}"
    out_mp4, out_txt = OUT_DIR / f"{stem}.mp4", OUT_DIR / f"{stem}.txt"

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        segments, length = [], 0.0
        for i, ayah in enumerate(ayahs):
            print(f"[{i + 1}/{len(ayahs)}] {ayah.key}: frame + recitation")
            frame = tmp / f"frame_{i:03d}.png"
            render(ayah, a.handle, size=VIDEO_SIZE, reciter_name=reciter_name).save(frame)
            seg = tmp / f"seg_{i:03d}.mp4"
            length += make_segment(frame, get_audio(ayah.key, a.reciter), seg)
            segments.append(seg)
        concat(segments, out_mp4)

    out_txt.write_text(video_caption(ayahs, reciter_name, a.hashtags), encoding="utf-8")
    print(f"Done: {out_mp4} ({length:.1f}s)\nCaption: {out_txt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
