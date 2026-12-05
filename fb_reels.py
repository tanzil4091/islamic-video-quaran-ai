"""Publish reels (with custom thumbnails) to a Facebook Page.

Uses the Page Reels publishing flow of the Graph API:
  1. start an upload session      POST /{page-id}/video_reels  upload_phase=start
  2. upload the file              POST rupload.facebook.com/video-upload/{ver}/{video-id}
  3. set the thumbnail            POST /{video-id}/thumbnails  is_preferred=true
  4. publish                      POST /{page-id}/video_reels  upload_phase=finish

Needs FB_PAGE_ID and FB_PAGE_TOKEN (Page token with pages_manage_posts,
pages_read_engagement, pages_show_list). FB_GRAPH_VERSION is optional.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com/video-upload"


class FacebookError(RuntimeError):
    pass


def _check(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except ValueError:
        raise FacebookError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    if resp.status_code >= 400 or "error" in data:
        raise FacebookError(json.dumps(data.get("error", data)))
    return data


def publish_reel(video: Path, description: str, thumbnail: Path | None = None, *,
                 page_id: str | None = None, token: str | None = None,
                 version: str | None = None, log=print) -> dict:
    page_id = page_id or os.environ["FB_PAGE_ID"]
    token = token or os.environ["FB_PAGE_TOKEN"]
    version = version or os.environ.get("FB_GRAPH_VERSION", "v23.0")
    base = f"{GRAPH}/{version}"

    start = _check(requests.post(f"{base}/{page_id}/video_reels",
                                 data={"upload_phase": "start", "access_token": token}, timeout=60))
    video_id = start["video_id"]
    log(f"    upload session {video_id}")

    size = video.stat().st_size
    with video.open("rb") as fh:
        _check(requests.post(f"{RUPLOAD}/{version}/{video_id}",
                             headers={"Authorization": f"OAuth {token}", "offset": "0",
                                      "file_size": str(size)},
                             data=fh, timeout=900))
    log(f"    uploaded {size / 1e6:.1f} MB")

    if thumbnail and thumbnail.exists():
        for attempt in range(6):                  # video may still be processing
            try:
                with thumbnail.open("rb") as fh:
                    _check(requests.post(f"{base}/{video_id}/thumbnails",
                                         data={"is_preferred": "true", "access_token": token},
                                         files={"source": (thumbnail.name, fh, "image/jpeg")},
                                         timeout=120))
                log("    thumbnail set")
                break
            except FacebookError as e:
                if attempt == 5:
                    log(f"    thumbnail not set ({e}); you can set it in Meta Business Suite")
                time.sleep(10)

    done = _check(requests.post(f"{base}/{page_id}/video_reels", data={
        "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
        "description": description, "access_token": token}, timeout=120))
    return {"video_id": video_id, **done}


# ---------------------------------------------------------------- posting queue

def load_manifest(folder: Path) -> dict:
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def save_manifest(folder: Path, manifest: dict) -> None:
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                          encoding="utf-8")


def post_next(folder: Path, count: int = 1, yes: bool = False, log=print) -> int:
    """Post the next `count` unposted reels of a series. Preview only unless yes=True."""
    manifest = load_manifest(folder)
    pending = [r for r in manifest["reels"] if r.get("status") == "ok" and not r.get("posted")]
    if not pending:
        log("Nothing left to post in this series.")
        return 0
    for reel in pending[:count]:
        caption = (folder / reel["caption"]).read_text(encoding="utf-8")
        log(f"\n{reel['ref']}  {reel['theme']}  ({reel['seconds']}s)\n  video: {folder / reel['video']}"
            f"\n  thumb: {folder / reel['thumbnail']}\n{'-' * 40}\n{caption}{'-' * 40}")
        if not yes:
            log("Preview only. Re-run with --yes to publish.")
            continue
        result = publish_reel(folder / reel["video"], caption, folder / reel["thumbnail"], log=log)
        reel["posted"] = {"at": time.strftime("%Y-%m-%d %H:%M"), **result}
        save_manifest(folder, manifest)
        log(f"  posted: video id {result['video_id']}")
    left = len(pending) - (count if yes else 0)
    log(f"\n{max(left, 0)} reels still waiting in {folder.name}")
    return 0
