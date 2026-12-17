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


# ── explicit event dates stated in the article text ───────────────────────────

_MON_EN = "|".join(sorted(EN_MONTHS, key=len, reverse=True))
_MON_UR = "|".join(sorted(URDU_MONTHS, key=len, reverse=True))
_EV_EN_MD = re.compile(rf"\b({_MON_EN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.I)
_EV_EN_DM = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MON_EN})\b\.?(?:,?\s+(\d{{4}}))?", re.I)
_EV_UR = re.compile(rf"(\d{{1,2}})\s*({_MON_UR})(?:\s*[،,]?\s*(\d{{4}}))?")


def explicit_dates(text: str, language: str, publication_date: str, lead_paragraphs: int = 3):
    """All explicit day+month mentions in the first `lead_paragraphs` paragraphs, as
    [(position, raw_string, iso_date)]. A missing year is taken from the publication
    date (the previous year if the month lies after the publication month).
    Weekday-only phrases ('on Saturday') and relative dates ('yesterday') are NOT used."""
    if not isinstance(text, str) or not publication_date:
        return []
    pub = pd.Timestamp(publication_date)
    lead = " ".join([p for p in text.split("\n\n") if p.strip()][:lead_paragraphs])
    t = to_ascii_digits(lead)
    pats = [(_EV_EN_MD, 1, 0, 2), (_EV_EN_DM, 0, 1, 2)] if language == "English" else [(_EV_UR, 0, 1, 2)]
    out = []
    for rx, di, mi, yi in pats:
        for m in rx.finditer(t):
            g = m.groups()
            mnum = EN_MONTHS.get(g[mi].lower().rstrip(".")) if language == "English" else URDU_MONTHS.get(g[mi])
            if not mnum:
                continue
            year = int(g[yi]) if g[yi] else pub.year - (1 if mnum > pub.month else 0)
            iso = _safe_date(year, mnum, g[di])
            if iso:
                out.append((m.start(), m.group(0), iso))
    return sorted(out)


def event_date_from_text(text: str, language: str, publication_date: str, max_days_before: int = 14):
    """First explicit date in the lead that is on, or at most `max_days_before` days
    before, the publication date. Later dates are usually announcements of future
    events and are skipped. Returns (iso_date, raw_string) or (None, None)."""
    if not publication_date:
        return None, None
    pub = pd.Timestamp(publication_date)
    for _, raw, iso in explicit_dates(text, language, publication_date):
        lag = (pub - pd.Timestamp(iso)).days
        if 0 <= lag <= max_days_before:
            return iso, raw
    return None, None
