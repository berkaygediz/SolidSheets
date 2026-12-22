"""Locale loader.

Diller `locales/<tag>.json` dosyalarinda tutulur. Eksik anahtar Ingilizce
degerine duser; boylece bir dil yarim ceviri olsa bile arayuz bos kalmaz.
"""

from __future__ import annotations

import json
from functools import cache, lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).parent
FALLBACK_TAG = "en"

# BCP 47 tag -> Windows LCID (QSettings uyumu icin)
TAG_TO_LCID = {
    "en": "1252",
    "tr": "1055",
    "de": "1031",
    "es": "1034",
    "fr": "1036",
    "ar": "1025",
    "ja": "1041",
    "ko": "1042",
    "pt_BR": "1046",
    "ru": "1049",
    "zh_CN": "2052",
    "az": "1068",
    "el": "1032",
    "rw": "1159",
    "he": "1037",
}

LCID_TO_TAG = {value: key for key, value in TAG_TO_LCID.items()}


@lru_cache(maxsize=1)
def available_tags() -> tuple[str, ...]:
    """All locale tags that ship with the app, English first."""
    tags = sorted(p.stem for p in LOCALES_DIR.glob("*.json") if not p.stem.startswith("_"))
    if FALLBACK_TAG in tags:
        tags.remove(FALLBACK_TAG)
        tags.insert(0, FALLBACK_TAG)
    return tuple(tags)


@cache
def load_locale(tag: str) -> dict[str, str]:
    """Load one locale file as a flat dict, falling back to English per key."""
    base = _read_json(FALLBACK_TAG)
    if tag == FALLBACK_TAG:
        return base
    merged = dict(base)
    merged.update(_read_json(tag))
    return merged


@lru_cache(maxsize=1)
def language_names() -> dict[str, str]:
    """Display name per locale tag, used by the language combo box."""
    data = _read_json("_languages")
    return {tag: str(name) for tag, name in data.items()}


def _read_json(tag: str) -> dict:
    path = LOCALES_DIR / f"{tag}.json"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def tr(tag: str, key: str) -> str:
    """Translate one key for a locale tag."""
    return load_locale(tag).get(key, key)


def lcid_for(tag: str) -> str:
    return TAG_TO_LCID.get(tag, TAG_TO_LCID[FALLBACK_TAG])


def tag_for_lcid(lcid: object) -> str:
    return LCID_TO_TAG.get(str(lcid), FALLBACK_TAG)


def is_rtl(tag: str) -> bool:
    """Return True for right-to-left locales (Arabic, Hebrew)."""
    return tag in {"ar", "he"}
