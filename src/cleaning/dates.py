"""Date extraction and parsing (English + Urdu) for publication-date recovery."""

import json
import re
from datetime import date

import pandas as pd

URDU_MONTHS = {
    "جنوری": 1, "فروری": 2, "مارچ": 3, "اپریل": 4, "اپریل": 4, "مئی": 5, "مئ": 5,
    "جون": 6, "جولائی": 7, "جولائ": 7, "اگست": 8, "ستمبر": 9, "اکتوبر": 10,
    "نومبر": 11, "دسمبر": 12,
}
EN_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
EN_MONTHS.update({k[:3]: v for k, v in list(EN_MONTHS.items())})

# Extended Arabic-Indic (Urdu) ۰-۹ and Arabic-Indic ٠-٩ -> ASCII
_DIGITS = {ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})


def to_ascii_digits(s: str) -> str:
    return s.translate(_DIGITS) if isinstance(s, str) else s


def _safe_date(y, m, d):
    try:
        return date(int(y), int(m), int(d)).isoformat()
    except (ValueError, TypeError):
        return None


def parse_iso_like(s):
    """'2026-11-28T18:45:47+05:00' -> '2026-11-28' using the *local* calendar date
    stated in the string (the newsroom's own date), not the UTC-converted one."""
    if not isinstance(s, str):
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    return _safe_date(*m.groups()) if m else None


def parse_urdu_date(s):
    """Parse visible Urdu dates such as '30 نومبر ، 2026' or '۳۰ نومبر ۲۰۲۶'."""
    if not isinstance(s, str):
        return None
    t = to_ascii_digits(s)
    months = "|".join(sorted(URDU_MONTHS, key=len, reverse=True))
    m = re.search(rf"(\d{{1,2}})\s*({months})\s*[،,]?\s*(\d{{4}})", t)
    if m:
        return _safe_date(m.group(3), URDU_MONTHS[m.group(2)], m.group(1))
    return None


def parse_english_date(s):
    """Parse 'November 30, 2026', '30 Nov 2026', 'Nov 30, 2026'."""
    if not isinstance(s, str):
        return None
    t = s.lower()
    mon = "|".join(sorted(EN_MONTHS, key=len, reverse=True))
    m = re.search(rf"\b({mon})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})", t)
    if m:
        return _safe_date(m.group(3), EN_MONTHS[m.group(1)], m.group(2))
    m = re.search(rf"\b(\d{{1,2}})\s+({mon})\.?,?\s+(\d{{4}})", t)
    if m:
        return _safe_date(m.group(3), EN_MONTHS[m.group(2)], m.group(1))
    return None


def parse_any(s):
    return parse_iso_like(s) or parse_urdu_date(s) or parse_english_date(s)


def date_from_url(url):
    """Date patterns in a URL path: /2026/11/30/ or /2026-11-30/."""
    if not isinstance(url, str):
        return None, None
    m = re.search(r"/(20\d{2})[/-](\d{1,2})[/-](\d{1,2})(?:/|_|$)", url)
    if m:
        return _safe_date(*m.groups()), m.group(0)
    return None, None


# ── HTML date candidates, in the priority order required by the task ──────────

META_DATE_KEYS = [
    ("property", "article:published_time"), ("name", "article:published_time"),
    ("itemprop", "datePublished"), ("name", "pubdate"), ("name", "publishdate"),
    ("name", "date"), ("property", "og:published_time"), ("name", "dc.date"),
]


def extract_date_candidates(soup, url: str, visible_selectors=()) -> list:
    """Return [(source, raw_string, iso_date)] in priority order:
    meta -> json_ld -> visible -> url -> image_path."""
    out = []
    for attr, key in META_DATE_KEYS:
        for tag in soup.find_all("meta", attrs={attr: key}):
            raw = tag.get("content")
            iso = parse_iso_like(raw)
            if iso:
                out.append(("meta", raw, iso))
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(sc.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop(0)
            if isinstance(d, dict):
                if "datePublished" in d:
                    iso = parse_iso_like(str(d["datePublished"]))
                    if iso:
                        out.append(("json_ld", str(d["datePublished"]), iso))
                stack.extend(v for v in d.values() if isinstance(v, (dict, list)))
            elif isinstance(d, list):
                stack.extend(d)
    for sel in visible_selectors:
        for el in soup.select(sel):
            raw = el.get_text(" ", strip=True)
            iso = parse_urdu_date(raw) or parse_english_date(raw)
            if iso:
                out.append(("visible", raw, iso))
    iso, raw = date_from_url(url)
    if iso:
        out.append(("url", raw, iso))
    og = soup.find("meta", attrs={"property": "og:image"})
    if og and og.get("content"):
        m = re.search(r"/(20\d{2})-(\d{2})-(\d{2})/", og["content"])
        if m:
            out.append(("image_path", og["content"], _safe_date(*m.groups())))
    return out


def days_between(a, b):
    if not a or not b:
        return None
    return abs((pd.Timestamp(a) - pd.Timestamp(b)).days)
