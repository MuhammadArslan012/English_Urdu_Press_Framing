"""Script / language checks."""

import re

from . import config as C

# Arabic-script blocks used by Urdu (base, supplement, presentation forms A/B)
_ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_LATIN_RE = re.compile(r"[A-Za-zÀ-ɏ]")


def script_shares(text) -> dict:
    """Return counts and the Arabic-script share among Arabic+Latin letters."""
    if not isinstance(text, str) or not text:
        return {"arabic_chars": 0, "latin_chars": 0, "arabic_share": None}
    a = len(_ARABIC_RE.findall(text))
    l = len(_LATIN_RE.findall(text))
    share = a / (a + l) if (a + l) else None
    return {"arabic_chars": a, "latin_chars": l, "arabic_share": share}


def script_matches_language(text, language: str):
    """True / False, or None when the text has no letters at all."""
    share = script_shares(text)["arabic_share"]
    if share is None:
        return None
    if language == "Urdu":
        return share >= C.URDU_MIN_ARABIC_SHARE
    if language == "English":
        return share <= C.ENGLISH_MAX_ARABIC_SHARE
    return None
