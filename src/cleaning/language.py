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


# ── relevance: is this a news article at all? ─────────────────────────────────

_PRAYER = re.compile(r"(prayer tim(es|ings)|namaz timings?|اوقات نماز|نماز کے اوقات|سحر و افطار|سحری و افطاری|اوقاتِ سحر)", re.I)
_TIMETABLE = re.compile(r"(time ?table|ٹائم ٹیبل|نظام الاوقات|schedule announced|شیڈول جاری)", re.I)
_AD_NOTICE = re.compile(r"^\s*(advertisement|sponsored|sponsored content|public notice|tender notice|"
                        r"اشتہار\s*[:：]|ٹینڈر نوٹس|اطلاع عام|ضرورت ہے)", re.I)
_CLOCK = re.compile(r"\b\d{1,2}[:.]\d{2}\b")


def non_article_reason(title: str, text: str, min_words: int):
    """Return a rejection reason string, or None if the item looks like a news article.

    Rules (checked in order):
      prayer_or_namaz_timings  title mentions prayer/sehr-iftar timings AND the body has >= 5 clock times
      timetable_or_schedule    title says timetable/schedule AND the body has >= 8 clock times
      advertisement_or_notice  title starts like an ad / public / tender notice
      headline_only            body has no more words than the title, or equals the title
      too_short_body           body below `min_words` words (config MIN_BODY_WORDS)
    """
    title = title or ""
    text = text or ""
    clocks = len(_CLOCK.findall(text))
    words = len(text.split())
    if _PRAYER.search(title) and clocks >= 5:
        return "prayer_or_namaz_timings"
    if _TIMETABLE.search(title) and clocks >= 8:
        return "timetable_or_schedule"
    if _AD_NOTICE.search(title):
        return "advertisement_or_notice"
    if words <= len(title.split()) or text.strip() == title.strip():
        return "headline_only"
    if words < min_words:
        return "too_short_body"
    return None


def script_status(text: str, language: str) -> str:
    """ok | mixed_script (embedded quotes/tweets, kept) | wrong_language (rejected) | no_letters."""
    share = script_shares(text)["arabic_share"]
    if share is None:
        return "no_letters"
    if language == "Urdu":
        if share >= C.URDU_MIN_ARABIC_SHARE:
            return "ok"
        return "mixed_script" if share >= 0.5 else "wrong_language"
    if share <= C.ENGLISH_MAX_ARABIC_SHARE:
        return "ok"
    return "mixed_script" if share <= 0.5 else "wrong_language"
