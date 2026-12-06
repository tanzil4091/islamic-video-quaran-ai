"""Fetch verified Quran text and translations.

Source: AlQuran.cloud API (https://alquran.cloud/api), which serves the
Tanzil-verified Uthmani text and published translations. The AI never
writes or "remembers" verses - every word comes from this API.

Responses are cached in ./cache so each ayah is downloaded only once.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path

import requests

API = "https://api.alquran.cloud/v1"
CACHE_DIR = Path(__file__).parent / "cache"
TOTAL_AYAHS = 6236

# Edition identifiers on alquran.cloud
ARABIC_EDITION = "quran-uthmani"           # Tanzil Uthmani text
DEFAULT_BANGLA_EDITION = "bn.bengali"      # Muhiuddin Khan
DEFAULT_ENGLISH_EDITION = "en.sahih"       # Saheeh International


@dataclass
class Ayah:
    number: int              # 1..6236 across the whole Quran
    surah: int
    ayah: int                # number inside the surah
    surah_name_en: str       # e.g. "Al-Baqara"
    surah_name_ar: str
    surah_meaning_en: str    # e.g. "The Cow"
    arabic: str
    translation: str
    translation_edition: str
    translation_name: str

    @property
    def key(self) -> str:
        return f"{self.surah}:{self.ayah}"


_BISMILLAH_LETTERS = "بسماللهالرحمنالرحيم"


def _letters_only(text: str) -> str:
    """Strip harakat and Quranic marks so words can be compared."""
    out = []
    for ch in unicodedata.normalize("NFKD", text):
        if unicodedata.category(ch) == "Mn":
            continue
        if ch == "ٱ":          # alif wasla -> alif
            ch = "ا"
        if "ء" <= ch <= "ي":
            out.append(ch)
    return "".join(out)


def _strip_leading_bismillah(arabic: str, surah: int, ayah: int) -> str:
    """The Tanzil text prefixes ayah 1 of every surah (except 1 and 9) with
    the Bismillah, which is not part of that ayah. Remove it."""
    if ayah != 1 or surah in (1, 9):
        return arabic
    words = arabic.split()
    if len(words) > 4 and _letters_only(" ".join(words[:4])) == _BISMILLAH_LETTERS:
        return " ".join(words[4:])
    return arabic


def _parse_ref(ref: str | int) -> str:
    """Accept 'surah:ayah' like '2:255', or a whole-Quran number 1..6236."""
    if isinstance(ref, int) or str(ref).isdigit():
        n = int(ref)
        if not 1 <= n <= TOTAL_AYAHS:
            raise ValueError(f"Ayah number must be 1..{TOTAL_AYAHS}, got {n}")
        return str(n)
    m = re.fullmatch(r"\s*(\d{1,3})\s*:\s*(\d{1,3})\s*", str(ref))
    if not m:
        raise ValueError(f"Use 'surah:ayah' like 2:255, got {ref!r}")
    return f"{int(m.group(1))}:{int(m.group(2))}"


def get_ayah(ref: str | int, translation_edition: str = DEFAULT_BANGLA_EDITION,
             timeout: int = 30) -> Ayah:
    ref = _parse_ref(ref)
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / f"{ref.replace(':', '_')}__{translation_edition}.json"
    if cache_file.exists():
        return Ayah(**json.loads(cache_file.read_text(encoding="utf-8")))

    url = f"{API}/ayah/{ref}/editions/{ARABIC_EDITION},{translation_edition}"
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != 200:
        raise RuntimeError(f"API error for {ref}: {payload.get('data')}")
    ar, tr = payload["data"]
    surah = ar["surah"]

    result = Ayah(
        number=ar["number"],
        surah=surah["number"],
        ayah=ar["numberInSurah"],
        surah_name_en=surah["englishName"],
        surah_name_ar=surah["name"],
        surah_meaning_en=surah["englishNameTranslation"],
        arabic=_strip_leading_bismillah(ar["text"].strip(), surah["number"], ar["numberInSurah"]),
        translation=tr["text"].strip(),
        translation_edition=tr["edition"]["identifier"],
        translation_name=tr["edition"]["englishName"],
    )
    cache_file.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def list_editions(language: str = "bn") -> list[dict]:
    """List available translations for a language code, e.g. 'bn' or 'en'."""
    resp = requests.get(f"{API}/edition", params={"language": language, "type": "translation"}, timeout=30)
    resp.raise_for_status()
    return resp.json()["data"]


# ---------------------------------------------------------------- recitation audio

# Real recorded recitations by recognised qaris (alquran.cloud audio editions).
RECITERS = {
    "ar.alafasy": "Mishary Rashid Alafasy",
    "ar.abdulbasitmurattal": "Abdul Basit (Murattal)",
    "ar.husary": "Mahmoud Khalil Al-Husary",
    "ar.minshawi": "Mohamed Siddiq Al-Minshawi",
    "ar.mahermuaiqly": "Maher Al-Muaiqly",
    "ar.abdurrahmaansudais": "Abdurrahmaan As-Sudais",
}
DEFAULT_RECITER = "ar.husary"   # Alafasy recordings get copyright-matched on Facebook


def get_audio(ref: str | int, reciter: str = DEFAULT_RECITER, timeout: int = 60) -> Path:
    """Download (once) the recitation MP3 for one ayah and return its path."""
    ref = _parse_ref(ref)
    audio_dir = CACHE_DIR / "audio" / reciter
    audio_dir.mkdir(parents=True, exist_ok=True)
    out = audio_dir / f"{ref.replace(':', '_')}.mp3"
    if out.exists() and out.stat().st_size > 0:
        return out

    resp = requests.get(f"{API}/ayah/{ref}/{reciter}", timeout=timeout)
    resp.raise_for_status()
    data = resp.json()["data"]
    urls = [data.get("audio")] + list(data.get("audioSecondary") or [])
    last_err = None
    for url in filter(None, urls):
        try:
            r = requests.get(url, timeout=timeout)
            r.raise_for_status()
            if len(r.content) < 1000:
                raise RuntimeError("audio file looks empty")
            out.write_bytes(r.content)
            return out
        except Exception as e:      # try the next mirror
            last_err = e
    raise RuntimeError(f"Could not download recitation for {ref} ({reciter}): {last_err}")


# ---------------------------------------------------------------- whole-Quran index

def load_edition(edition: str = DEFAULT_ENGLISH_EDITION, timeout: int = 120) -> dict[str, str]:
    """Return {'2:255': text, ...} for a whole edition (downloaded once, cached).
    Used to validate references and to show real translations to the topic AI."""
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / f"edition__{edition}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))
    resp = requests.get(f"{API}/quran/{edition}", timeout=timeout)
    resp.raise_for_status()
    index = {
        f"{s['number']}:{a['numberInSurah']}": a["text"].strip()
        for s in resp.json()["data"]["surahs"] for a in s["ayahs"]
    }
    if len(index) != TOTAL_AYAHS:
        raise RuntimeError(f"Edition {edition} has {len(index)} ayahs, expected {TOTAL_AYAHS}")
    cache_file.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index
