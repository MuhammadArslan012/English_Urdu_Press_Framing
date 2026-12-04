"""
Data Validator Module
=====================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

This module provides data-quality assurance before records enter the dataset.
Checks:
- URL structure & domain consistency.
- Headline & body text presence.
- Language identification & Urdu script density verification.
- Headline-to-body lexical congruence (detects mismatched articles).
- Deduplication (exact URL and content hashing).
- ISO 8601 publication date validation.
- Error logging without silent discarding.
"""

import re
import hashlib
import unicodedata
import logging
from typing import Dict, List, Tuple, Set, Optional
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode
from datetime import datetime

logger = logging.getLogger(__name__)

# Expected domain map
OUTLET_DOMAINS = {
    "Dawn": ["dawn.com", "www.dawn.com"],
    "The Express Tribune": ["tribune.com.pk", "www.tribune.com.pk"],
    "Jang": ["jang.com.pk", "www.jang.com.pk"],
    "Daily Express": ["express.pk", "www.express.pk"],
}


def normalize_url(url: str) -> str:
    """Normalizes URL by stripping query tracking parameters, anchors, and trailing slashes."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        scheme = "https" if parsed.scheme in ("http", "https") else parsed.scheme
        netloc = parsed.netloc.lower()

        tracking_params = {
            "utm_source", "utm_medium", "utm_campaign", "utm_content",
            "utm_term", "fbclid", "gclid", "ref", "source", "amp",
        }
        clean_query = ""
        if parsed.query:
            query_dict = parse_qs(parsed.query, keep_blank_values=True)
            filtered = {k: v for k, v in query_dict.items() if k.lower() not in tracking_params}
            clean_query = urlencode(filtered, doseq=True)

        path = parsed.path.rstrip("/") if parsed.path != "/" else "/"
        return urlunparse((scheme, netloc, path, parsed.params, clean_query, ""))
    except Exception:
        return url.strip()


def compute_content_hash(title: str, text: str) -> str:
    """Generates an MD5 signature of normalized headline and first 200 characters of text."""
    norm_title = re.sub(r"\s+", " ", title.strip().lower())
    norm_snippet = re.sub(r"\s+", " ", text[:200].strip().lower())
    payload = f"{norm_title}::{norm_snippet}"
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def extract_urdu_ratio(text: str) -> float:
    """Calculates density of Arabic/Urdu Unicode codepoints."""
    if not text:
        return 0.0
    urdu_chars = sum(
        1 for c in text
        if '\u0600' <= c <= '\u06FF' or '\uFB50' <= c <= '\uFDFF' or '\uFE70' <= c <= '\uFEFF'
    )
    return urdu_chars / max(len(text), 1)


def compute_headline_overlap(headline: str, text: str) -> float:
    """Computes ratio of significant headline tokens found in article text."""
    if not headline or not text:
        return 0.0
    # Extract significant tokens (> 2 characters)
    tokens = [w.lower() for w in re.findall(r'\w+', headline) if len(w) > 2]
    if not tokens:
        return 1.0  # Cannot evaluate; do not penalize
    text_lower = text.lower()
    matches = sum(1 for token in tokens if token in text_lower)
    return matches / len(tokens)


def validate_article_record(
    record: Dict[str, any],
    seen_urls: Set[str],
    seen_hashes: Set[str],
) -> Tuple[bool, List[str], Dict[str, any]]:
    """
    Validates an extracted article record against quality criteria.
    
    Returns: (is_valid, error_list, cleaned_record)
    """
    errors = []
    cleaned = record.copy()

    # 1. URL validation
    url = normalize_url(cleaned.get("url", ""))
    cleaned["url"] = url
    if not url:
        errors.append("Empty URL")
    else:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors.append(f"Invalid URL structure: {url}")
        else:
            # Domain check
            outlet = cleaned.get("outlet", "")
            allowed_domains = OUTLET_DOMAINS.get(outlet, [])
            if allowed_domains and not any(d in parsed.netloc for d in allowed_domains):
                errors.append(f"URL domain '{parsed.netloc}' does not match outlet '{outlet}'")

    # 2. Duplicate checks
    if url:
        if url in seen_urls:
            errors.append(f"Duplicate URL: {url}")
        seen_urls.add(url)

    title = unicodedata.normalize("NFC", cleaned.get("title", "")).strip()
    cleaned["title"] = title
    if not title:
        errors.append("Empty article title")

    text = unicodedata.normalize("NFC", cleaned.get("text", "")).strip()
    cleaned["text"] = text

    # Content duplicate check
    if title and text:
        chash = compute_content_hash(title, text)
        if chash in seen_hashes:
            errors.append("Duplicate article content (identical headline + body snippet)")
        seen_hashes.add(chash)

    # 3. Language & Script Validation
    lang = cleaned.get("language", "")
    if lang not in ("English", "Urdu"):
        errors.append(f"Invalid language label: '{lang}'")
    else:
        if text:
            ur_ratio = extract_urdu_ratio(text)
            if lang == "Urdu" and ur_ratio < 0.35:
                errors.append(f"Urdu language mismatch: Urdu character density is only {ur_ratio:.2f}")
            elif lang == "English" and ur_ratio > 0.15:
                errors.append(f"English language mismatch: High Urdu character density ({ur_ratio:.2f})")

    # 4. Text Content Quality & Headline Congruence
    status = cleaned.get("collection_status", "full_text")
    if not text:
        errors.append("Empty article text")
        cleaned["collection_status"] = "failed"
    elif status == "full_text":
        if len(text) < 150:
            errors.append(f"Text too short for full_text ({len(text)} chars)")
            cleaned["collection_status"] = "partial"
        else:
            # Check lexical overlap with headline
            overlap = compute_headline_overlap(title, text)
            if overlap < 0.15 and len(title.split()) >= 4:
                errors.append(f"Low headline-body overlap ({overlap*100:.0f}%); possible mismatched text")
                cleaned["collection_status"] = "failed"

    # 5. Date validation
    pub_date = cleaned.get("publication_date")
    if pub_date:
        try:
            # Check ISO format
            if isinstance(pub_date, str):
                dt = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
                cleaned["publication_date"] = dt.isoformat()
        except Exception:
            errors.append(f"Malformed publication date string: '{pub_date}'")

    # 6. Ensure event_id is not assigned prematurely
    cleaned["event_id"] = None

    is_valid = len(errors) == 0
    return is_valid, errors, cleaned
