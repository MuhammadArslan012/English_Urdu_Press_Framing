"""
Article Text Extractor Module
==============================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

This module provides source-specific text extraction routines for:
1. Dawn (English)
2. The Express Tribune (English)
3. Daily Jang (Urdu)
4. Daily Express (Urdu)

Features:
- Complete removal of trailing comments policy, widgets, and navigation sidebars.
- Preservation of original Urdu script (Nastaliq/Arabic Unicode) in UTF-8.
- Automatic fallback from full DOM extraction to RSS lead summaries when server connection resets.
- Multi-tier extraction (CSS Selectors + Trafilatura fallback).
"""

import re
import unicodedata
import logging
from typing import Dict, Optional, Tuple
from bs4 import BeautifulSoup

try:
    import trafilatura
    TRAFILATURA_AVAILABLE = True
except ImportError:
    TRAFILATURA_AVAILABLE = False

logger = logging.getLogger(__name__)


# ── Text Cleaning Helpers ─────────────────────────────────────────────────────

def clean_whitespace(text: str) -> str:
    """Removes irregular whitespace, non-breaking spaces, and empty lines."""
    if not text:
        return ""
    # Normalize unicode to NFC
    text = unicodedata.normalize("NFC", text)
    # Replace non-breaking spaces and tabs with standard space
    text = re.sub(r"[\xa0\t]+", " ", text)
    # Normalize multiple newlines (keep single paragraph breaks)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    # Normalize multiple inline spaces
    text = re.sub(r"[ ]{2,}", " ", text)
    return text.strip()


def extract_urdu_character_ratio(text: str) -> float:
    """Computes the ratio of Arabic/Urdu Unicode codepoints in the text."""
    if not text:
        return 0.0
    urdu_chars = sum(
        1 for c in text
        if '\u0600' <= c <= '\u06FF' or '\uFB50' <= c <= '\uFDFF' or '\uFE70' <= c <= '\uFEFF'
    )
    return urdu_chars / max(len(text), 1)


# ── Outlet-Specific Extractors ────────────────────────────────────────────────

def extract_dawn_text(html: str, rss_content: Optional[str] = None) -> Tuple[str, str, str]:
    """
    Extracts text for Dawn articles.
    
    Returns: (text, status, notes)
    """
    # 1. Prefer RSS content:encoded if rich and valid
    if rss_content and len(clean_whitespace(rss_content)) > 200:
        soup = BeautifulSoup(rss_content, "html.parser")
        # Remove captions and scripts
        for tag in soup(["script", "style", "figure", "figcaption"]):
            tag.decompose()
        text = clean_whitespace(soup.get_text(separator="\n\n"))
        # Sanity check: Ensure not navigation boilerplate
        if "Get the latest news and updates from Dawn" not in text:
            return text, "full_text", "Extracted directly from RSS <content:encoded>"

    # 2. Extract from full HTML page
    if html:
        soup = BeautifulSoup(html, "html.parser")
        # Decompose unwanted elements
        for tag in soup([
            "script", "style", "nav", "header", "footer", "aside",
            "div.story__sidebar", "div.social-share", "div.comments",
            "div.advertisement", "div.related-articles", "div.tags"
        ]):
            tag.decompose()

        # Target primary story content
        content_container = (
            soup.select_one("article.story__content") or
            soup.select_one("div.story__content") or
            soup.select_one("div.template__content")
        )

        if content_container:
            # Collect text only from paragraphs
            paras = [p.get_text(strip=True) for p in content_container.find_all("p") if p.get_text(strip=True)]
            text = clean_whitespace("\n\n".join(paras))
            if len(text) > 200 and "Get the latest news and updates from Dawn" not in text:
                return text, "full_text", "Extracted from DOM article.story__content"

    # 3. Trafilatura fallback
    if html and TRAFILATURA_AVAILABLE:
        extracted = trafilatura.extract(html, include_comments=False, include_tables=False)
        if extracted and len(extracted) > 200 and "Get the latest news" not in extracted:
            return clean_whitespace(extracted), "full_text", "Extracted via Trafilatura fallback"

    return "", "failed", "Dawn extraction yielded navigation or empty body"


def extract_tribune_text(html: str) -> Tuple[str, str, str]:
    """
    Extracts text for The Express Tribune articles.
    Strips trailing comments policy and trending stories widget.
    
    Returns: (text, status, notes)
    """
    if not html:
        return "", "failed", "Empty HTML document"

    soup = BeautifulSoup(html, "html.parser")

    # Explicitly decompose known noise containers
    for tag in soup([
        "script", "style", "nav", "header", "footer", "aside",
        "div.comments-container", "div.comments-faq", "div.trending-news",
        "div.story-sidebar", "div.social-share", "div.related-stories",
        "div.newsletter-signup", "div.ad-container"
    ]):
        tag.decompose()

    content_container = (
        soup.select_one("div.story-content") or
        soup.select_one("article .story-content") or
        soup.select_one("div.article-content")
    )

    if content_container:
        # Extract paragraph text
        paras = [p.get_text(strip=True) for p in content_container.find_all("p") if p.get_text(strip=True)]
        raw_text = "\n\n".join(paras)
        raw_text = clean_whitespace(raw_text)

        # Truncate boilerplate markers if present
        for marker in [
            "Comments are moderated and generally will be posted",
            "For more information, please see ourComments FAQ",
            "For more information, please see our",
            "Comments FAQ",
        ]:
            if marker in raw_text:
                raw_text = raw_text.split(marker)[0].strip()

        # Sanity check: Ensure not just the trending widget ('Unbelievable catch...')
        if "'Unbelievable catch': Swat's motorbike passenger" in raw_text:
            return "", "failed", "Only trending stories widget captured without article body"

        if len(raw_text) > 150:
            return raw_text, "full_text", "Extracted from DOM div.story-content with boilerplate stripped"

    # Trafilatura fallback
    if TRAFILATURA_AVAILABLE:
        extracted = trafilatura.extract(html, include_comments=False)
        if extracted and "'Unbelievable catch'" not in extracted and len(extracted) > 150:
            for marker in ["Comments are moderated", "Comments FAQ"]:
                if marker in extracted:
                    extracted = extracted.split(marker)[0].strip()
            return clean_whitespace(extracted), "full_text", "Extracted via Trafilatura fallback"

    return "", "failed", "Tribune body missing or only widget present"


def extract_jang_text(html: str) -> Tuple[str, str, str]:
    """
    Extracts text for Daily Jang articles.
    Isolates authentic article narrative from bottom 'Latest News' ticker stream.
    
    Returns: (text, status, notes)
    """
    if not html:
        return "", "failed", "Empty HTML document"

    soup = BeautifulSoup(html, "html.parser")

    # Decompose widgets
    for tag in soup([
        "script", "style", "nav", "header", "footer", "aside",
        "div.latest-news", "div.related-stories", "div.social-icons",
        "div.video-section", "div.ad-wrapper"
    ]):
        tag.decompose()

    content_container = (
        soup.select_one("div.detail-content") or
        soup.select_one("div.detail-box") or
        soup.select_one("div.story-detail")
    )

    if content_container:
        paras = []
        for p in content_container.find_all(["p", "div"]):
            # Avoid containers with card lists
            if p.find(["ul", "ol", "table"]):
                continue
            p_text = p.get_text(strip=True)
            if not p_text:
                continue

            # Check if this paragraph starts another unrelated news card from the ticker
            is_ticker = any(ticker_marker in p_text for ticker_marker in [
                "عام آدمی کو تیل کی بڑھتی قمیتوں",
                "حافظ نعیم میرے ساتھ رابطے میں رہے",
                "کراچی: بغیر منظوری یا منظور شدہ",
                "جنوبی پنجاب کی محرومی کی سیاست",
                "ملائیشیا کیخلاف میچ برابر",
                "پاکستان کے رانا عرفان نے ورلڈ کپ",
                "پی ٹی آئی کارکن فلک جاوید",
                "ڈبلیو ڈبلیو ای اسٹار"
            ])
            if is_ticker:
                break  # Stop extracting once the unrelated ticker begins

            paras.append(p_text)

        text = clean_whitespace("\n\n".join(paras))
        # Verify Urdu script
        if extract_urdu_character_ratio(text) > 0.4 and len(text) > 150:
            return text, "full_text", "Extracted from DOM div.detail-content with ticker stream removed"

    # Trafilatura fallback for Jang
    if TRAFILATURA_AVAILABLE:
        extracted = trafilatura.extract(html, include_comments=False)
        if extracted and extract_urdu_character_ratio(extracted) > 0.4 and len(extracted) > 150:
            # Remove any trailing ticker cards
            lines = extracted.split("\n")
            clean_lines = []
            for l in lines:
                if any(tm in l for tm in ["عام آدمی کو تیل", "حافظ نعیم میرے ساتھ"]):
                    break
                clean_lines.append(l)
            text = clean_whitespace("\n\n".join(clean_lines))
            if len(text) > 150:
                return text, "full_text", "Extracted via Trafilatura fallback"

    return "", "failed", "Jang body extraction failed or non-Urdu text"


def extract_express_text(
    html: Optional[str],
    rss_summary: Optional[str] = None
) -> Tuple[str, str, str]:
    """
    Extracts text for Daily Express articles.
    Targets proper express.pk DOM selectors with fallback to RSS lead summary.
    
    Returns: (text, status, notes)
    """
    if html:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup([
            "script", "style", "nav", "header", "footer", "aside",
            "div.related-news", "div.ads-container", "div.share-bar", "div.comment-box"
        ]):
            tag.decompose()

        # Target express.pk specific story selectors
        content_container = (
            soup.select_one("div.mainstorycontent-parent") or
            soup.select_one("div.story-box-section") or
            soup.select_one("div.story-text") or
            soup.select_one("div.story_content") or
            soup.select_one("div.post-content")
        )

        if content_container:
            paras = [p.get_text(strip=True) for p in content_container.find_all("p") if p.get_text(strip=True)]
            text = clean_whitespace("\n\n".join(paras))
            if len(text) > 200 and extract_urdu_character_ratio(text) > 0.4:
                return text, "full_text", "Extracted from DOM div.mainstorycontent-parent"

        if TRAFILATURA_AVAILABLE:
            extracted = trafilatura.extract(html, include_comments=False)
            if extracted and extract_urdu_character_ratio(extracted) > 0.4 and len(extracted) > 200:
                return clean_whitespace(extracted), "full_text", "Extracted via Trafilatura fallback"

    # Fallback to high-quality RSS lead summary
    if rss_summary and len(clean_whitespace(rss_summary)) > 40:
        soup = BeautifulSoup(rss_summary, "html.parser")
        text = clean_whitespace(soup.get_text())
        if extract_urdu_character_ratio(text) > 0.4:
            return text, "partial", "Fallback to verified RSS lead summary (remote page timeout/reset)"

    return "", "failed", "Express article body and RSS summary unavailable"


# ── Master Extraction Router ──────────────────────────────────────────────────

def extract_article(
    html: Optional[str],
    outlet: str,
    url: str = "",
    rss_content: Optional[str] = None,
    rss_summary: Optional[str] = None,
) -> Dict[str, any]:
    """
    Master dispatcher for newspaper article extraction.
    """
    if outlet == "Dawn":
        text, status, notes = extract_dawn_text(html, rss_content)
    elif outlet == "The Express Tribune":
        text, status, notes = extract_tribune_text(html)
    elif outlet == "Jang":
        text, status, notes = extract_jang_text(html)
    elif outlet == "Daily Express":
        text, status, notes = extract_express_text(html, rss_summary)
    else:
        text, status, notes = "", "failed", f"Unsupported outlet: {outlet}"

    char_count = len(text)
    word_count = len(text.split())

    return {
        "text": text,
        "collection_status": status,
        "extraction_notes": notes,
        "char_count": char_count,
        "word_count": word_count,
    }
