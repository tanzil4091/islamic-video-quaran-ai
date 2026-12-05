"""Post a generated ayah image or video + caption to your Facebook Page.

Safety: nothing is posted unless you pass --yes. Without it the script only
shows what it would post, so a person can review every ayah first.

    python post_to_facebook.py output/ayah_002_255.png            # preview
    python post_to_facebook.py output/ayah_002_255.png --yes      # publish
    python post_to_facebook.py output/video_001_001-007.mp4 --yes # video

Needs FB_PAGE_ID and FB_PAGE_TOKEN (a Page access token with
pages_manage_posts) in the environment or in a .env file next to this script.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).parent


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def post_photo(image: Path, caption: str, page_id: str, token: str, version: str) -> dict:
    url = f"https://graph.facebook.com/{version}/{page_id}/photos"
    with image.open("rb") as fh:
        resp = requests.post(url, data={"caption": caption, "access_token": token},
                             files={"source": (image.name, fh, "image/png")}, timeout=120)
    data = resp.json()
    if resp.status_code != 200 or "error" in data:
        raise RuntimeError(f"Facebook API error: {data.get('error', data)}")
    return data


def post_video(video: Path, description: str, page_id: str, token: str, version: str) -> dict:
    url = f"https://graph-video.facebook.com/{version}/{page_id}/videos"
    with video.open("rb") as fh:
        resp = requests.post(url, data={"description": description, "access_token": token},
                             files={"source": (video.name, fh, "video/mp4")}, timeout=600)
    data = resp.json()
    if resp.status_code != 200 or "error" in data:
        raise RuntimeError(f"Facebook API error: {data.get('error', data)}")
    return data


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", type=Path, help="PNG or MP4 made by make_ayah_image.py / make_ayah_video.py")
    p.add_argument("--caption-file", type=Path, help="defaults to the .txt next to the image")
    p.add_argument("--yes", action="store_true", help="actually publish (after you have reviewed it)")
    a = p.parse_args(argv)

    load_env()
    cap_file = a.caption_file or a.image.with_suffix(".txt")
    if not a.image.exists() or not cap_file.exists():
        sys.exit(f"Missing {a.image} or {cap_file}. Run make_ayah_image.py or make_ayah_video.py first.")
    caption = cap_file.read_text(encoding="utf-8")

    print(f"File:    {a.image}\nCaption:\n{'-' * 40}\n{caption}{'-' * 40}")
    if not a.yes:
        print("Preview only. Check the image and caption, then re-run with --yes to publish.")
        return 0

    page_id, token = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
    if not page_id or not token:
        sys.exit("Set FB_PAGE_ID and FB_PAGE_TOKEN (see .env.example).")
    version = os.environ.get("FB_GRAPH_VERSION", "v23.0")
    if a.image.suffix.lower() == ".mp4":
        result = post_video(a.image, caption, page_id, token, version)
    else:
        result = post_photo(a.image, caption, page_id, token, version)
    print(f"Posted. id: {result.get('id')}  post id: {result.get('post_id', '-')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
