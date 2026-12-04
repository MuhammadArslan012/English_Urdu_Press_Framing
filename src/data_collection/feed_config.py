"""
Feed and Source Configuration for English-Urdu News Collection Pipeline
========================================================================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

This module provides production-grade configuration for four Pakistani newspapers:
1. Dawn (English)
2. The Express Tribune (English)
3. Daily Jang (Urdu)
4. Daily Express (Urdu)

Includes validated endpoints, request parameters, selector rules, and retry policies.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class SourceConfig:
    """Configuration for a newspaper source or feed."""
    outlet: str                     # Newspaper name ('Dawn', 'The Express Tribune', 'Daily Jang', 'Daily Express')
    language: str                   # 'English' or 'Urdu'
    primary_method: str             # 'rss_content_encoded', 'rss_dom_scrape', 'archive_dom_scrape', 'rss_with_dom_fallback'
    base_url: str                   # Base website URL
    feed_urls: List[str]            # List of RSS/Atom feed URLs
    section_urls: List[str]         # List of section / archive URLs (for web discovery)
    active: bool = True             # Whether source is enabled
    notes: str = ""                 # Source-specific operational notes


# ── Global Pipeline Configuration ─────────────────────────────────────────────

PIPELINE_CONFIG = {
    "USER_AGENT": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36 (Research Project: English vs Urdu Press Framing)"
    ),
    "REQUEST_TIMEOUT": 15,          # Seconds per HTTP request
    "CONNECT_TIMEOUT": 8,           # Seconds for TCP connection handshake
    "MAX_RETRIES": 3,               # Max retries on transient connection failure
    "RETRY_BACKOFF_FACTOR": 1.5,    # Exponential backoff multiplier
    "REQUEST_DELAY": 1.0,           # Polite rate-limiting delay between requests (seconds)
    "MIN_ARTICLE_WORDS": 40,        # Minimum words for an article body to be considered non-trivial
    "MIN_HEADLINE_OVERLAP": 0.15,   # Minimum lexical token overlap between headline and extracted body
}

# ── Source Configurations ─────────────────────────────────────────────────────

SOURCES: Dict[str, SourceConfig] = {
    "Dawn": SourceConfig(
        outlet="Dawn",
        language="English",
        primary_method="rss_content_encoded",
        base_url="https://www.dawn.com",
        feed_urls=[
            "https://www.dawn.com/feeds/home",
            "https://www.dawn.com/feeds/pakistan",
            "https://www.dawn.com/feeds/business",
            "https://www.dawn.com/feeds/world",
            "https://www.dawn.com/feeds/sport",
        ],
        section_urls=[
            "https://www.dawn.com/pakistan",
            "https://www.dawn.com/business",
            "https://www.dawn.com/world",
        ],
        notes="High-capacity XML feeds embed full text in <content:encoded>. Zero page scraping required when tag is present."
    ),

    "The Express Tribune": SourceConfig(
        outlet="The Express Tribune",
        language="English",
        primary_method="rss_dom_scrape",
        base_url="https://tribune.com.pk",
        feed_urls=[
            "https://tribune.com.pk/feed/latest",
            "https://tribune.com.pk/feed/pakistan",
            "https://tribune.com.pk/feed/business",
            "https://tribune.com.pk/feed/world",
            "https://tribune.com.pk/feed/sports",
        ],
        section_urls=[
            "https://tribune.com.pk/pakistan",
            "https://tribune.com.pk/business",
            "https://tribune.com.pk/sports",
        ],
        notes="RSS provides fast discovery. Page scraping requires strict boilerplate stripping (comments policy & trending stories widget)."
    ),

    "Jang": SourceConfig(
        outlet="Jang",
        language="Urdu",
        primary_method="archive_dom_scrape",
        base_url="https://jang.com.pk",
        feed_urls=[],  # Official RSS redirects to The News International (English)
        section_urls=[
            "https://jang.com.pk/latest-news",
            "https://jang.com.pk/category/national",
            "https://jang.com.pk/category/sports",
            "https://jang.com.pk/category/business",
            "https://jang.com.pk/category/world",
        ],
        notes="Direct section archive scraping. Requires isolating article narrative from bottom 'Latest News' ticker stream."
    ),

    "Daily Express": SourceConfig(
        outlet="Daily Express",
        language="Urdu",
        primary_method="rss_with_dom_fallback",
        base_url="https://www.express.pk",
        feed_urls=[
            "https://www.express.pk/feed/",
            "https://www.express.pk/pakistan/feed/",
            "https://www.express.pk/business/feed/",
            "https://www.express.pk/world/feed/",
            "https://www.express.pk/science/feed/",
            "https://www.express.pk/sports/feed/",
        ],
        section_urls=[
            "https://www.express.pk/pakistan/",
            "https://www.express.pk/business/",
        ],
        notes="RSS provides immediate headline and lead summary. Full page scraping targets div.mainstorycontent-parent with fallback to lead snippet."
    ),
}

# Standard 15-column schema required for dataset deliverables
DATASET_SCHEMA = [
    "article_id",
    "title",
    "text",
    "summary",
    "language",
    "outlet",
    "publication_date",
    "event_date",
    "url",
    "author",
    "category",
    "article_type",
    "collection_method",
    "collection_status",
    "event_id",
]

