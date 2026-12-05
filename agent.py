"""Quran Reels agent: tell it a topic, it does the rest.

    python agent.py run "patience"                 # research + build all reels
    python agent.py run "patience" --post 1 --yes  # ...and publish the first one
    python agent.py post patience --count 1 --yes  # publish the next unposted reel
    python agent.py status patience                # what is built / posted

Steps it runs:
  research  Claude finds ayahs for the topic, checked against the verified Quran
            text (topics/<slug>.json). Skipped if that file already exists,
            so you can edit/review it and re-run.
  build     For each ayah: verified Arabic + English, real recitation, matching
            background photo, animated 9:16 reel, thumbnail and caption
            (output/<slug>/). Reels under 18 s repeat the recitation; long ayahs
            are kept in full.
  post      Publishes reels one by one with their thumbnails, oldest first.

Keys go in .env: ANTHROPIC_API_KEY, PEXELS_API_KEY (optional), FB_PAGE_ID, FB_PAGE_TOKEN.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import backgrounds
import fb_reels
import reel
from quran_source import (DEFAULT_ENGLISH_EDITION, DEFAULT_RECITER, RECITERS, get_audio,
                          get_ayah)
from topic_research import TOPICS_DIR, load_env, research, save_topic, slugify

ROOT = Path(__file__).parent
OUTPUT = ROOT / "output"


def topic_file_for(name: str) -> Path:
    p = Path(name)
    if p.suffix == ".json" and p.exists():
        return p
    return TOPICS_DIR / f"{slugify(name)}.json"


def ensure_topic(name: str, max_verses: int, refresh: bool) -> Path:
    path = topic_file_for(name)
    if path.exists() and not refresh:
        print(f"Using existing topic file {path} (pass --refresh to research again)")
        return path
    data = research(name, max_verses=max_verses)
    if not data["verses"]:
        sys.exit("No relevant ayahs found. Try wording the topic differently.")
    path = save_topic(data)
    print(f"Saved {len(data['verses'])} ayahs to {path}")
    return path


def caption_for(ayah, verse: dict, topic: dict, reciter_name: str, credit: str, part: str) -> str:
    lines = [
        verse.get("theme", ""), "",
        ayah.arabic, "",
        f"\"{ayah.translation}\"", "",
        f"— Surah {ayah.surah_name_en} ({ayah.surah_meaning_en}) {ayah.key}",
        f"Recitation: {reciter_name} · Translation: {ayah.translation_name}",
        f"{topic['topic']} · {part}",
    ]
    if credit:
        lines.append(credit)
    lines += ["", topic.get("hashtags", "#Quran #Islam")]
    return "\n".join(lines) + "\n"


def build(topic_path: Path, *, reciter: str, handle: str, min_seconds: float,
          only: list[str] | None = None, force: bool = False) -> Path:
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed or not on PATH (see README).")
    topic = json.loads(topic_path.read_text(encoding="utf-8"))
    slug = topic.get("slug") or topic_path.stem
    folder = OUTPUT / slug
    folder.mkdir(parents=True, exist_ok=True)
    reciter_name = RECITERS.get(reciter, reciter)

    manifest_path = folder / "manifest.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    old_by_ref = {r["ref"]: r for r in old.get("reels", [])}
    used_bg: set[str] = {r.get("background", "") for r in old_by_ref.values()}

    verses = [v for v in topic["verses"] if v.get("theme") and v.get("theme") != "REVIEW"]
    if only:
        verses = [v for v in verses if v["ref"] in set(only)]
    reels = []
    for i, v in enumerate(verses, 1):
        ref = v["ref"]
        s, n = ref.split(":")
        stem = f"{i:02d}_{int(s):03d}_{int(n):03d}"
        part = f"Part {i}"
        prev = old_by_ref.get(ref, {})
        entry = {"no": i, "ref": ref, "theme": v["theme"], "video": f"{stem}.mp4",
                 "thumbnail": f"{stem}_thumb.jpg", "caption": f"{stem}.txt",
                 "posted": prev.get("posted")}
        print(f"[{i}/{len(verses)}] {ref}  {v['theme']}")
        if (folder / entry["video"]).exists() and prev.get("status") == "ok" and not force:
            entry.update({k: prev[k] for k in ("seconds", "status", "background") if k in prev})
            print("    already built")
            reels.append(entry)
            continue
        try:
            ayah = get_ayah(ref, DEFAULT_ENGLISH_EDITION)
            audio = get_audio(ref, reciter)
            bg, credit = backgrounds.pick_background(v.get("bg") or v["theme"], slug, used_bg,
                                                     seed=f"{slug}|{ref}")
            secs = reel.make_reel(ayah, audio, bg, folder / entry["video"], topic=topic["topic"],
                                  theme=v["theme"], reciter=reciter_name, handle=handle,
                                  min_total=min_seconds)
            reel.thumbnail(bg, ayah, topic["topic"], topic.get("topic_arabic", ""), v["theme"],
                           handle, part, folder / entry["thumbnail"])
            (folder / entry["caption"]).write_text(
                caption_for(ayah, v, topic, reciter_name, credit, part), encoding="utf-8")
            entry.update(seconds=round(secs, 1), status="ok", background=bg.stem)
            print(f"    {secs:.1f}s  bg={bg.stem}")
        except Exception as e:                              # keep going
            entry["status"] = f"error: {e}"
            print(f"    ERROR: {e}")
        reels.append(entry)
        fb_reels.save_manifest(folder, {"topic": topic["topic"], "slug": slug, "reels": reels})

    fb_reels.save_manifest(folder, {"topic": topic["topic"], "slug": slug, "reels": reels})
    ok = sum(r.get("status") == "ok" for r in reels)
    print(f"\n{ok}/{len(reels)} reels ready in {folder}")
    return folder


def status(slug: str) -> None:
    folder = OUTPUT / slugify(slug)
    m = fb_reels.load_manifest(folder)
    for r in m["reels"]:
        posted = "posted " + r["posted"]["at"] if r.get("posted") else ""
        print(f"{r['no']:>3} {r['ref']:>7} {str(r.get('seconds', '')):>6}s  {r.get('status', ''):<10} "
              f"{posted:<24} {r['theme']}")


def main(argv=None) -> int:
    load_env()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def build_opts(sp):
        sp.add_argument("--reciter", default=DEFAULT_RECITER, help=f"default {DEFAULT_RECITER}")
        sp.add_argument("--handle", default="", help="your page name shown on reels, e.g. @YourPage")
        sp.add_argument("--min-seconds", type=float, default=reel.MIN_SECONDS)
        sp.add_argument("--only", nargs="+", metavar="S:A", help="build just these refs")
        sp.add_argument("--force", action="store_true", help="rebuild reels that already exist")

    r = sub.add_parser("research", help="find ayahs for a topic")
    r.add_argument("topic")
    r.add_argument("--max", type=int, default=40)

    b = sub.add_parser("build", help="make reels from a topic file or name")
    b.add_argument("topic")
    build_opts(b)

    run = sub.add_parser("run", help="research (if needed) + build (+ post)")
    run.add_argument("topic")
    run.add_argument("--max", type=int, default=40, help="most ayahs to use (0 = all)")
    run.add_argument("--refresh", action="store_true", help="research again even if file exists")
    run.add_argument("--post", type=int, default=0, metavar="N", help="publish N reels after building")
    run.add_argument("--yes", action="store_true", help="really publish (otherwise preview)")
    build_opts(run)

    po = sub.add_parser("post", help="publish the next reels of a series")
    po.add_argument("slug")
    po.add_argument("--count", type=int, default=1)
    po.add_argument("--yes", action="store_true")

    st = sub.add_parser("status", help="show built/posted reels")
    st.add_argument("slug")

    a = p.parse_args(argv)
    if a.cmd == "research":
        ensure_topic(a.topic, a.max, refresh=True)
    elif a.cmd == "build":
        path = topic_file_for(a.topic)
        if not path.exists():
            sys.exit(f"No topic file {path}. Run: python agent.py research \"{a.topic}\"")
        build(path, reciter=a.reciter, handle=a.handle, min_seconds=a.min_seconds,
              only=a.only, force=a.force)
    elif a.cmd == "run":
        path = ensure_topic(a.topic, a.max, a.refresh)
        folder = build(path, reciter=a.reciter, handle=a.handle, min_seconds=a.min_seconds,
                       only=a.only, force=a.force)
        if a.post:
            fb_reels.post_next(folder, a.post, a.yes)
    elif a.cmd == "post":
        fb_reels.post_next(OUTPUT / slugify(a.slug), a.count, a.yes)
    elif a.cmd == "status":
        status(a.slug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
