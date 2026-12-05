"""Find more candidate ayahs for a topic by searching the English translation.

    python find_verses.py trade sell buy measure weigh usury debt contract
    python find_verses.py trade --add-to topics/business.json

Prints every match (reference + translation) so a person can decide which ones
really fit the topic. With --add-to, new references are appended to the topic
file with theme "REVIEW" so you can label or delete them.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests

from quran_source import API, DEFAULT_ENGLISH_EDITION


def search(keyword: str, edition: str = DEFAULT_ENGLISH_EDITION) -> list[dict]:
    resp = requests.get(f"{API}/search/{keyword}/all/{edition}", timeout=60)
    if resp.status_code == 404:          # no matches
        return []
    resp.raise_for_status()
    data = resp.json().get("data") or {}
    return [
        {"ref": f"{m['surah']['number']}:{m['numberInSurah']}", "text": m["text"]}
        for m in data.get("matches", [])
    ]


def _sort_key(ref: str):
    s, a = ref.split(":")
    return int(s), int(a)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("keywords", nargs="+")
    p.add_argument("--edition", default=DEFAULT_ENGLISH_EDITION)
    p.add_argument("--add-to", type=Path, help="topic JSON file to append new refs to")
    a = p.parse_args(argv)

    found: dict[str, str] = {}
    for kw in a.keywords:
        hits = search(kw, a.edition)
        print(f"'{kw}': {len(hits)} matches")
        for h in hits:
            found.setdefault(h["ref"], h["text"])

    print()
    for ref in sorted(found, key=_sort_key):
        print(f"{ref:>8}  {found[ref]}")

    if a.add_to:
        topic = json.loads(a.add_to.read_text(encoding="utf-8"))
        have = {v["ref"] for v in topic["verses"]}
        new = [r for r in sorted(found, key=_sort_key) if r not in have]
        topic["verses"] += [{"ref": r, "theme": "REVIEW"} for r in new]
        a.add_to.write_text(json.dumps(topic, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nAdded {len(new)} new refs to {a.add_to} (theme 'REVIEW'). Check them before use.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
