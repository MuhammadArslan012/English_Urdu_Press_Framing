"""
Repeatable News Data Collection Pipeline
=========================================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

This module coordinates:
1. Article discovery (RSS parsing + section archive crawling)
2. Source-specific content extraction
3. Real-time data quality validation and deduplication
4. Structured error and operational logging
5. Standardized CSV output adhering to the 15-column project schema
"""

import os
import sys
import json
import time
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib3.util.ssl_ import create_urllib3_context
import feedparser
from bs4 import BeautifulSoup
import pandas as pd

from .feed_config import PIPELINE_CONFIG, SOURCES, DATASET_SCHEMA, SourceConfig
from .article_extractor import extract_article
from .data_validator import validate_article_record, normalize_url

logger = logging.getLogger(__name__)


class ResilientTLSAdapter(HTTPAdapter):
    """
    Custom HTTPAdapter that sets TLS security level to 1 and allows legacy server connect,
    resolving handshake and EOF issues with Pakistani news servers (e.g. Jang).
    """
    def init_poolmanager(self, *args, **kwargs):
        ctx = create_urllib3_context()
        try:
            ctx.set_ciphers("DEFAULT@SECLEVEL=1")
            ctx.options |= 0x4  # OP_LEGACY_SERVER_CONNECT
        except Exception:
            pass
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)


class NewsCollectionPipeline:
    """
    Production-ready orchestrator for collecting and validating newspaper articles.
    """

    def __init__(
        self,
        config: Optional[Dict] = None,
        output_dir: str = "data",
        log_dir: str = "logs",
    ):
        self.config = config or PIPELINE_CONFIG
        self.output_dir = output_dir
        self.log_dir = log_dir
        os.makedirs(output_dir, exist_ok=True)
        os.makedirs(log_dir, exist_ok=True)

        self.seen_urls: Set[str] = set()
        self.seen_hashes: Set[str] = set()
        self.collected_articles: List[Dict] = []
        self.error_records: List[Dict] = []

        # Setup resilient HTTP session
        self.session = self._create_resilient_session()

    def _create_resilient_session(self) -> requests.Session:
        """Configures requests.Session with connection pooling and exponential retries."""
        session = requests.Session()
        retries = Retry(
            total=self.config.get("MAX_RETRIES", 3),
            backoff_factor=self.config.get("RETRY_BACKOFF_FACTOR", 1.5),
            status_forcelist=[429, 500, 502, 503, 504],
            raise_on_status=False,
        )
        adapter = ResilientTLSAdapter(max_retries=retries, pool_connections=15, pool_maxsize=15)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update({
            "User-Agent": self.config.get("USER_AGENT"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,ur;q=0.8",
        })
        return session

    def fetch_page(self, url: str) -> Optional[str]:
        """Safely fetches a webpage with timeout and rate limiting."""
        delay = self.config.get("REQUEST_DELAY", 1.0)
        if delay > 0:
            time.sleep(delay)

        try:
            resp = self.session.get(
                url,
                timeout=self.config.get("REQUEST_TIMEOUT", 15),
                allow_redirects=True,
            )
            if resp.status_code == 200:
                resp.encoding = resp.apparent_encoding or "utf-8"
                return resp.text
            else:
                logger.warning(f"HTTP {resp.status_code} fetching: {url}")
                return None
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request failed for {url}: {e}")
            return None

    def discover_dawn_articles(self, limit_per_feed: int = 50) -> List[Dict]:
        """Discovers articles from Dawn's official RSS feeds."""
        items = []
        source = SOURCES["Dawn"]
        for feed_url in source.feed_urls:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:limit_per_feed]:
                    link = normalize_url(entry.get("link", ""))
                    if not link or link in self.seen_urls:
                        continue

                    # Extract content:encoded if available
                    content_encoded = None
                    if "content" in entry and entry.content:
                        content_encoded = entry.content[0].value
                    elif "summary_detail" in entry and entry.summary_detail:
                        content_encoded = entry.summary_detail.value

                    # Parse publication date
                    pub_date = None
                    if "published_parsed" in entry and entry.published_parsed:
                        dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                        pub_date = dt.isoformat()

                    category = "National"
                    if "tags" in entry and entry.tags:
                        category = entry.tags[0].term

                    items.append({
                        "outlet": "Dawn",
                        "language": "English",
                        "title": entry.get("title", ""),
                        "url": link,
                        "publication_date": pub_date,
                        "event_date": pub_date[:10] if pub_date else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                        "author": entry.get("author", None),
                        "category": category,
                        "article_type": "News Report",
                        "summary": entry.get("summary", ""),
                        "rss_content": content_encoded,
                        "collection_method": "rss_content_encoded",
                    })
            except Exception as e:
                logger.error(f"Error parsing Dawn feed {feed_url}: {e}")
        return items

    def discover_tribune_articles(self, limit_per_feed: int = 50) -> List[Dict]:
        """Discovers articles from The Express Tribune's official RSS feeds."""
        items = []
        source = SOURCES["The Express Tribune"]
        for feed_url in source.feed_urls:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:limit_per_feed]:
                    link = normalize_url(entry.get("link", ""))
                    if not link or link in self.seen_urls:
                        continue

                    pub_date = None
                    if "published_parsed" in entry and entry.published_parsed:
                        dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                        pub_date = dt.isoformat()

                    category = "Pakistan"
                    if "tags" in entry and entry.tags:
                        category = entry.tags[0].term

                    items.append({
                        "outlet": "The Express Tribune",
                        "language": "English",
                        "title": entry.get("title", ""),
                        "url": link,
                        "publication_date": pub_date,
                        "event_date": pub_date[:10] if pub_date else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                        "author": entry.get("author", None),
                        "category": category,
                        "article_type": "News Report",
                        "summary": entry.get("summary", ""),
                        "rss_content": None,
                        "collection_method": "rss_dom_scrape",
                    })
            except Exception as e:
                logger.error(f"Error parsing Tribune feed {feed_url}: {e}")
        return items

    def discover_jang_articles(self, limit_per_section: int = 50) -> List[Dict]:
        """Discovers articles by crawling Daily Jang's section archives."""
        items = []
        source = SOURCES["Jang"]
        for section_url in source.section_urls:
            html = self.fetch_page(section_url)
            if not html:
                continue

            soup = BeautifulSoup(html, "html.parser")
            # Discover story links (/news/123456)
            story_links = []
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if "/news/" in href and not any(skip in href for skip in ["video", "live", "gallery"]):
                    import re
                    match = re.search(r'/news/(\d+)', href)
                    if match:
                        full_url = f"https://jang.com.pk/news/{match.group(1)}"
                        norm = normalize_url(full_url)
                        if norm not in self.seen_urls and norm not in story_links:
                            story_links.append(norm)

            for link in story_links[:limit_per_section]:
                # Category inference
                cat = "قومی"
                if "sports" in section_url:
                    cat = "کھیل"
                elif "business" in section_url:
                    cat = "معیشت"
                elif "world" in section_url:
                    cat = "بین الاقوامی"

                now_iso = datetime.now(timezone.utc).isoformat()
                items.append({
                    "outlet": "Jang",
                    "language": "Urdu",
                    "title": "",  # Will be extracted from story page
                    "url": link,
                    "publication_date": now_iso,
                    "event_date": now_iso[:10],
                    "author": None,
                    "category": cat,
                    "article_type": "News Report",
                    "summary": None,
                    "rss_content": None,
                    "collection_method": "archive_dom_scrape",
                })
        return items

    def discover_express_articles(self, limit_per_feed: int = 50) -> List[Dict]:
        """Discovers articles from Daily Express's official RSS feeds."""
        items = []
        source = SOURCES["Daily Express"]
        for feed_url in source.feed_urls:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:limit_per_feed]:
                    link = normalize_url(entry.get("link", ""))
                    if not link or link in self.seen_urls:
                        continue

                    pub_date = None
                    if "published_parsed" in entry and entry.published_parsed:
                        dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                        pub_date = dt.isoformat()

                    category = "پاکستان"
                    if "tags" in entry and entry.tags:
                        category = entry.tags[0].term

                    items.append({
                        "outlet": "Daily Express",
                        "language": "Urdu",
                        "title": entry.get("title", ""),
                        "url": link,
                        "publication_date": pub_date,
                        "event_date": pub_date[:10] if pub_date else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                        "author": entry.get("author", None),
                        "category": category,
                        "article_type": "News Report",
                        "summary": entry.get("summary", ""),
                        "rss_content": None,
                        "collection_method": "rss_with_dom_fallback",
                    })
            except Exception as e:
                logger.error(f"Error parsing Express feed {feed_url}: {e}")
        return items

    def process_article(self, item: Dict) -> Dict:
        """Fetches page, applies outlet-specific extraction, and returns complete record."""
        outlet = item["outlet"]
        url = item["url"]
        rss_content = item.get("rss_content")
        rss_summary = item.get("summary")

        html = None
        # Only fetch HTML if not already satisfied by Dawn's full RSS content
        if not (outlet == "Dawn" and rss_content and len(rss_content) > 300):
            html = self.fetch_page(url)

        # Extract title from HTML if missing (e.g. for Jang crawl)
        if not item.get("title") and html:
            soup = BeautifulSoup(html, "html.parser")
            h1 = soup.find("h1")
            if h1:
                item["title"] = h1.get_text(strip=True)
            elif soup.title:
                item["title"] = soup.title.get_text(strip=True).split("-")[0].strip()

        # Execute source-specific extraction
        extracted = extract_article(
            html=html,
            outlet=outlet,
            url=url,
            rss_content=rss_content,
            rss_summary=rss_summary,
        )

        item["text"] = extracted["text"]
        item["collection_status"] = extracted["collection_status"]
        item["extraction_notes"] = extracted["extraction_notes"]
        return item

    def run_collection(
        self,
        targets: Optional[Dict[str, int]] = None,
        id_prefix: str = "T",
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Executes an end-to-end collection run across all four outlets.
        
        targets: dict mapping outlet name to max target articles
                 e.g. {'Dawn': 3, 'The Express Tribune': 3, 'Jang': 3, 'Daily Express': 3}
        Returns: (df_valid, df_errors)
        """
        if targets is None:
            targets = {"Dawn": 3, "The Express Tribune": 3, "Jang": 3, "Daily Express": 3}

        logger.info(f"Starting news collection run with targets: {targets}")
        print("\n" + "=" * 65)
        print("STARTING NEWS COLLECTION & EXTRACTION PIPELINE")
        print("=" * 65)

        discovered: List[Dict] = []
        if targets.get("Dawn", 0) > 0:
            print("[1/4] Discovering Dawn articles via RSS feeds...")
            dawn_items = self.discover_dawn_articles(limit_per_feed=targets["Dawn"] + 2)
            discovered.extend(dawn_items[:targets["Dawn"]])

        if targets.get("The Express Tribune", 0) > 0:
            print("[2/4] Discovering The Express Tribune articles via RSS feeds...")
            trib_items = self.discover_tribune_articles(limit_per_feed=targets["The Express Tribune"] + 2)
            discovered.extend(trib_items[:targets["The Express Tribune"]])

        if targets.get("Jang", 0) > 0:
            print("[3/4] Discovering Daily Jang articles via section archives...")
            jang_items = self.discover_jang_articles(limit_per_section=targets["Jang"] + 2)
            discovered.extend(jang_items[:targets["Jang"]])

        if targets.get("Daily Express", 0) > 0:
            print("[4/4] Discovering Daily Express articles via RSS feeds...")
            exp_items = self.discover_express_articles(limit_per_feed=targets["Daily Express"] + 2)
            discovered.extend(exp_items[:targets["Daily Express"]])

        print(f"\nDiscovered {len(discovered)} raw candidate items across outlets.")
        print("-" * 65)

        valid_records: List[Dict] = []
        error_records: List[Dict] = []

        article_counter = 1
        for idx, item in enumerate(discovered, start=1):
            outlet = item["outlet"]
            url = item["url"]
            print(f"[{idx}/{len(discovered)}] Extracting: {outlet} | {url[:60]}...")

            processed = self.process_article(item)

            # Run strict validation
            is_valid, errors, validated_record = validate_article_record(
                processed,
                self.seen_urls,
                self.seen_hashes,
            )

            # Build record conforming to schema
            final_record = {
                "article_id": f"{id_prefix}{article_counter:03d}",
                "title": validated_record.get("title", ""),
                "text": validated_record.get("text", ""),
                "summary": validated_record.get("summary", ""),
                "language": validated_record.get("language", ""),
                "outlet": validated_record.get("outlet", ""),
                "publication_date": validated_record.get("publication_date", ""),
                "event_date": validated_record.get("event_date", ""),
                "url": validated_record.get("url", ""),
                "author": validated_record.get("author", None),
                "category": validated_record.get("category", "General"),
                "article_type": validated_record.get("article_type", "News Report"),
                "collection_method": validated_record.get("collection_method", "rss"),
                "collection_status": validated_record.get("collection_status", "full_text"),
                "event_id": None,  # Reserved for human validation
            }

            if is_valid and final_record["collection_status"] in ("full_text", "partial"):
                valid_records.append(final_record)
                article_counter += 1
                print(f"       -> Validated ({final_record['collection_status']}) | {len(final_record['text'])} chars")
            else:
                final_record["errors"] = "; ".join(errors)
                final_record["extraction_notes"] = processed.get("extraction_notes", "")
                error_records.append(final_record)
                print(f"       -> Quality Flagged ({final_record['collection_status']}): {'; '.join(errors)}")

        df_valid = pd.DataFrame(valid_records, columns=DATASET_SCHEMA)
        df_errors = pd.DataFrame(error_records)

        # Write error log
        if not df_errors.empty:
            error_log_path = os.path.join(self.log_dir, "collection_errors.csv")
            df_errors.to_csv(error_log_path, index=False, encoding="utf-8-sig")
            print(f"\n[LOG] Saved {len(df_errors)} flagged/failed items to {error_log_path}")

        print("=" * 65)
        print(f"COLLECTION SUMMARY: {len(df_valid)} Valid Records | {len(df_errors)} Error/Flagged Records")
        print("=" * 65)
        return df_valid, df_errors
