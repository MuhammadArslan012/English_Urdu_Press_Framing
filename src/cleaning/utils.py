"""Small shared helpers for the cleaning stage (I/O, HTML stripping, counting)."""

import hashlib
import html as _html
import re
import unicodedata

import pandas as pd

from . import config as C

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def load_csv(path) -> pd.DataFrame:
    """Read a project CSV (UTF-8 with or without BOM) keeping every column as str."""
    return pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=True)


def save_csv(df: pd.DataFrame, path) -> None:
    """Write UTF-8 *with BOM* so Urdu opens correctly in Excel."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def strip_html(s) -> str:
    if not isinstance(s, str):
        return ""
    return _WS_RE.sub(" ", _html.unescape(_TAG_RE.sub(" ", s))).strip()


def is_blank(s) -> bool:
    return not isinstance(s, str) or not s.strip()


def word_count(s) -> int:
    return len(s.split()) if isinstance(s, str) else 0


def char_count(s) -> int:
    return len(s) if isinstance(s, str) else 0


def md5_norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    s = _WS_RE.sub(" ", s).strip().lower()
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def char_ngrams(s: str, n: int = 3) -> set:
    s = _WS_RE.sub(" ", s or "").strip()
    return {s[i:i + n] for i in range(max(len(s) - n + 1, 0))}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def parse_pub_date(s) -> pd.Timestamp:
    """Parse an ISO timestamp to a tz-naive UTC Timestamp (NaT on failure)."""
    if is_blank(s):
        return pd.NaT
    ts = pd.to_datetime(s, utc=True, errors="coerce", format="ISO8601")
    return ts.tz_convert(None) if ts is not pd.NaT and not pd.isna(ts) else pd.NaT


def window_status(ts) -> str:
    if ts is None or pd.isna(ts):
        return "unknown"
    d = ts.normalize()
    return "True" if pd.Timestamp(C.WINDOW_START) <= d <= pd.Timestamp(C.WINDOW_END) else "False"
