"""AI topic research: any topic -> verified list of relevant ayahs.

    python topic_research.py "patience"
    python topic_research.py "rights of parents" --max 25

How it avoids mistakes:
  1. Claude suggests ayah *references* and English search keywords for the topic.
  2. The keywords are also searched in the verified English translation.
  3. Every reference is checked against the verified Quran index; anything that
     does not exist is dropped.
  4. Claude then reads the REAL translation of each candidate (never its own
     memory) and keeps only those that are clearly about the topic, giving each a
     short headline and a background-photo search phrase.

The AI never writes Quran text. Output: topics/<slug>.json (same format as
topics/business.json), marked "reviewed": false.

Needs ANTHROPIC_API_KEY (in the environment or .env).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from quran_source import DEFAULT_ENGLISH_EDITION, load_edition

ROOT = Path(__file__).parent
TOPICS_DIR = ROOT / "topics"
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

PLAN_PROMPT = """You are helping build a Quran video series on the topic: "{topic}".

Return ONLY a JSON object with these keys:
- "title": a short, attractive English series title (max 6 words), e.g. "Patience in the Quran"
- "arabic": one or two Arabic words for the topic (e.g. "الصبر"), used as calligraphy on thumbnails
- "slug": lowercase-hyphenated id, e.g. "patience"
- "hashtags": 5-7 hashtags as one string, starting with #Quran
- "keywords": 6-15 lowercase English words or short phrases likely to appear in an English
  translation of ayahs about this topic (include synonyms and related words)
- "refs": up to {n_refs} Quran references "surah:ayah" that are most directly about this topic

Only include references you are confident about. They will all be checked."""

FILTER_PROMPT = """Topic: "{topic}".

Below are Quran ayahs with their verified English translation (Saheeh International).
For EACH one, judge whether the ayah itself is clearly and directly about the topic
(not just mentioning a keyword in passing).

Return ONLY a JSON array, one object per ayah, in the same order:
{{"ref": "2:153", "score": 1-5, "theme": "...", "bg": "..."}}
- score: 5 = central to the topic, 4 = clearly about it, 3 or less = weak / passing mention
- theme: a short, engaging English headline for a social video about THIS ayah, max 7 words,
  faithful to the translation, no exaggeration and no claims beyond what it says
- bg: a 2-4 word stock-photo search phrase for a calm background that matches the meaning,
  using only nature, sky, light, water, desert, mountains, mosque architecture or
  Islamic patterns. Never people, faces, animals or religious figures.

Ayahs:
{items}"""


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def ask_claude(prompt: str, max_tokens: int = 4000) -> str:
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(model=MODEL, max_tokens=max_tokens,
                                 messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def parse_json(text: str):
    """Pull the first JSON object/array out of a model reply."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ValueError(f"No JSON in reply: {text[:200]}")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start:end + 1])


def _norm_ref(ref: str) -> str | None:
    m = re.fullmatch(r"\s*(\d{1,3})\s*:\s*(\d{1,3})\s*", str(ref))
    return f"{int(m[1])}:{int(m[2])}" if m else None


def _ref_key(ref: str):
    s, a = ref.split(":")
    return int(s), int(a)


def keyword_search(index: dict[str, str], keywords: list[str]) -> list[str]:
    hits = []
    for kw in keywords:
        pat = re.compile(r"\b" + re.escape(kw.lower().strip()) + r"\w*", re.I)
        hits += [ref for ref, text in index.items() if pat.search(text)]
    return hits


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "topic"


def research(topic: str, max_verses: int = 40, min_score: int = 4, max_candidates: int = 120,
             ask=ask_claude, log=print) -> dict:
    index = load_edition(DEFAULT_ENGLISH_EDITION)

    log(f"Planning topic '{topic}' with {MODEL} ...")
    plan = parse_json(ask(PLAN_PROMPT.format(topic=topic, n_refs=max(30, max_verses))))
    ai_refs = [r for r in (_norm_ref(x) for x in plan.get("refs", [])) if r]
    valid_ai = [r for r in ai_refs if r in index]
    log(f"  AI suggested {len(ai_refs)} refs, {len(valid_ai)} exist in the Quran index")

    kw_refs = keyword_search(index, plan.get("keywords", []))
    log(f"  keyword search ({', '.join(plan.get('keywords', [])[:8])}...) found {len(set(kw_refs))}")

    # AI picks first (usually strongest), then keyword hits ranked by how many keywords match
    counts: dict[str, int] = {}
    for r in kw_refs:
        counts[r] = counts.get(r, 0) + 1
    ordered = list(dict.fromkeys(valid_ai + sorted(counts, key=lambda r: -counts[r])))
    candidates = ordered[:max_candidates]
    log(f"  checking {len(candidates)} candidates against their real translations ...")

    judged = []
    for i in range(0, len(candidates), 40):
        batch = candidates[i:i + 40]
        items = "\n".join(f"{r}: {index[r]}" for r in batch)
        reply = parse_json(ask(FILTER_PROMPT.format(topic=topic, items=items), max_tokens=6000))
        for row in reply:
            ref = _norm_ref(row.get("ref", ""))
            if ref in batch:
                judged.append({"ref": ref, "score": int(row.get("score", 0)),
                               "theme": str(row.get("theme", "")).strip(),
                               "bg": str(row.get("bg", "")).strip()})

    kept = [j for j in judged if j["score"] >= min_score and j["theme"]]
    kept.sort(key=lambda j: (-j["score"], _ref_key(j["ref"])))
    if max_verses:
        kept = kept[:max_verses]
    log(f"  kept {len(kept)} ayahs (score >= {min_score})")

    return {
        "topic": plan.get("title") or topic.title(),
        "topic_arabic": plan.get("arabic", ""),
        "slug": slugify(plan.get("slug") or topic),
        "hashtags": plan.get("hashtags", "#Quran #Islam"),
        "query": topic,
        "reviewed": False,
        "note": "Generated by AI from verified translations. Review before posting.",
        "verses": [{"ref": j["ref"], "theme": j["theme"], "bg": j["bg"], "score": j["score"]}
                   for j in kept],
    }


def save_topic(data: dict) -> Path:
    TOPICS_DIR.mkdir(exist_ok=True)
    path = TOPICS_DIR / f"{data['slug']}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("topic")
    p.add_argument("--max", type=int, default=40, help="most ayahs to keep (0 = all relevant)")
    p.add_argument("--min-score", type=int, default=4, help="relevance 1-5 needed to keep")
    a = p.parse_args(argv)
    load_env()
    data = research(a.topic, a.max, a.min_score)
    path = save_topic(data)
    print(f"\nSaved {len(data['verses'])} ayahs to {path}")
    for v in data["verses"]:
        print(f"  {v['ref']:>7}  [{v['score']}] {v['theme']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
