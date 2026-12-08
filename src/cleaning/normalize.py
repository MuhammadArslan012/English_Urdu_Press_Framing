"""
Text normalisation for `text_clean`. The original `text` column is never modified.

All languages:
  * Unicode NFC
  * zero-width / bidi control characters removed (U+200B, U+200D, U+200E, U+200F,
    U+2060, U+FEFF). ZWNJ (U+200C) is replaced by a space when it sits between
    two words and dropped otherwise (Urdu sometimes uses it as a soft word break).
  * non-breaking and other Unicode spaces -> ' '; runs of spaces collapsed;
    every line break normalised to a paragraph break (one blank line).

Urdu only (applied to `text_clean`, never to `text`):
  * Arabic presentation forms (U+FB50–U+FDFF, U+FE70–U+FEFF) -> base letters (NFKC on those chars only)
  * ي (U+064A Arabic yeh) and ى (U+0649 alef maksura) -> ی (U+06CC Farsi/Urdu yeh)
  * ك (U+0643 Arabic kaf) -> ک (U+06A9 keheh)
  * ه (U+0647 Arabic heh) -> ہ (U+06C1 heh goal); ه + ٔ (U+0654) -> ۂ (U+06C2)
    (Urdu uses heh goal for the ordinary 'h'; do-chashmi ھ U+06BE is left untouched)
  * tatweel ـ (U+0640) removed
  * optional (config URDU_STRIP_DIACRITICS): harakat U+064B–U+0652, U+0656–U+065F,
    superscript alef U+0670 and Quranic marks U+06D6–U+06ED removed.
    Hamza above/below (U+0654/U+0655) are kept because they form letters.
  * '۔' (U+06D4) is kept as the sentence boundary; nothing is converted to '.'.
"""

import re
import unicodedata

from . import config as C

_ZW_DROP = dict.fromkeys(map(ord, "​‍‎‏⁠﻿"), None)
_SPACES = re.compile(r"[  -   　\t]")
_PRES_FORMS = re.compile(r"[ﭐ-﷿ﹰ-﻾]")
_DIACRITICS = re.compile(r"[ً-ْٖ-ٰٟۖ-ۭ]")

URDU_CHAR_MAP = {
    "ي": "ی",  # ي -> ی
    "ى": "ی",  # ى -> ی
    "ك": "ک",  # ك -> ک
    "ـ": "",        # tatweel
}


def normalize_common(text: str) -> str:
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFC", text)
    t = t.translate(_ZW_DROP)
    t = re.sub(r"(?<=\w)‌(?=\w)", " ", t)
    t = t.replace("‌", "")
    t = _SPACES.sub(" ", t)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ ]{2,}", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{2,}", "\n\n", t)
    # single newlines inside a paragraph become spaces
    t = re.sub(r"(?<!\n)\n(?!\n)", " ", t)
    return t.strip()


def normalize_urdu(text: str, strip_diacritics: bool | None = None) -> str:
    if strip_diacritics is None:
        strip_diacritics = C.URDU_STRIP_DIACRITICS
    t = normalize_common(text)
    t = _PRES_FORMS.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), t)
    t = t.replace("هٔ", "ۂ")
    for a, b in URDU_CHAR_MAP.items():
        t = t.replace(a, b)
    t = t.replace("ه", "ہ")
    if strip_diacritics:
        t = _DIACRITICS.sub("", t)
    t = unicodedata.normalize("NFC", t)
    return re.sub(r"[ ]{2,}", " ", t).strip()


def normalize_text(text: str, language: str) -> str:
    return normalize_urdu(text) if language == "Urdu" else normalize_common(text)
