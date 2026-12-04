"""
Expanded Deep Discovery Module for 1,000-Article Dataset Collection
===================================================================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

Provides large-pool candidate discovery across all four newspapers:
1. Dawn (English): RSS feeds + section landing pages + recursive story link crawler
2. The Express Tribune (English): Full category RSS feeds + posts-1.xml sitemap
3. Daily Jang (Urdu): 16 sub-category sections across latest-news & today-newspaper branches
4. Daily Express (Urdu): Category RSS feeds + section pagination + sitemap archives
"""

import re
import logging
from typing import List, Dict, Set
from collections import deque
import requests
import feedparser
from bs4 import BeautifulSoup

from .data_validator import normalize_url
from .feed_config import SOURCES

logger = logging.getLogger(__name__)


def discover_dawn_pool(session: requests.Session, seen_urls: Set[str], target_pool: int = 500) -> List[Dict]:
    """Discovers a wide candidate pool of Dawn articles via RSS, sections, and recursive graph traversal."""
    discovered = []
    found_urls = set(seen_urls)
    queue = deque()

    # 1. Feeds
    feeds = [
        "https://www.dawn.com/feeds/home",
        "https://www.dawn.com/feeds/latest-news",
        "https://www.dawn.com/feeds/pakistan",
        "https://www.dawn.com/feeds/business",
        "https://www.dawn.com/feeds/world",
        "https://www.dawn.com/feeds/sport",
        "https://www.dawn.com/feeds/newspaper",
        "https://www.dawn.com/feeds/opinion",
        "https://www.dawn.com/feeds/tech",
    ]
    for feed_url in feeds:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries:
                link = normalize_url(entry.get("link", ""))
                if not link or link in found_urls:
                    continue
                found_urls.add(link)
                queue.append(link)

                content_encoded = None
                if "content" in entry and entry.content:
                    content_encoded = entry.content[0].value
                elif "summary_detail" in entry and entry.summary_detail:
                    content_encoded = entry.summary_detail.value

                pub_date = None
                if "published_parsed" in entry and entry.published_parsed:
                    from datetime import datetime, timezone
                    pub_date = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).isoformat()

                category = "Pakistan"
                if "tags" in entry and entry.tags:
                    category = entry.tags[0].term

                discovered.append({
                    "outlet": "Dawn",
                    "language": "English",
                    "title": entry.get("title", ""),
                    "url": link,
                    "publication_date": pub_date,
                    "event_date": pub_date[:10] if pub_date else None,
                    "author": entry.get("author", None),
                    "category": category,
                    "article_type": "News Report",
                    "summary": entry.get("summary", ""),
                    "rss_content": content_encoded,
                    "collection_method": "rss_content_encoded",
                })
        except Exception as e:
            logger.warning(f"Error reading Dawn feed {feed_url}: {e}")

    # 2. Section Landing Pages
    sections = [
        "https://www.dawn.com",
        "https://www.dawn.com/latest-news",
        "https://www.dawn.com/pakistan",
        "https://www.dawn.com/business",
        "https://www.dawn.com/world",
        "https://www.dawn.com/sport",
        "https://www.dawn.com/opinion",
        "https://www.dawn.com/newspaper",
    ]
    for sec_url in sections:
        if len(discovered) >= target_pool:
            break
        try:
            resp = session.get(sec_url, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    m = re.search(r'(https://www\.dawn\.com/news/\d+)', href)
                    target = None
                    if m:
                        target = m.group(1)
                    elif href.startswith("/news/"):
                        m2 = re.search(r'(/news/\d+)', href)
                        if m2:
                            target = "https://www.dawn.com" + m2.group(1)

                    if target:
                        norm = normalize_url(target)
                        if norm not in found_urls:
                            found_urls.add(norm)
                            queue.append(norm)
                            discovered.append({
                                "outlet": "Dawn",
                                "language": "English",
                                "title": a.get_text(strip=True) if len(a.get_text(strip=True)) > 15 else "",
                                "url": norm,
                                "publication_date": None,
                                "event_date": None,
                                "author": None,
                                "category": "Pakistan",
                                "article_type": "News Report",
                                "summary": None,
                                "rss_content": None,
                                "collection_method": "dom_scrape",
                            })
        except Exception as e:
            logger.warning(f"Error reading Dawn section {sec_url}: {e}")

    # 3. Recursive In-Depth Crawler
    crawled_count = 0
    while queue and len(discovered) < target_pool and crawled_count < 100:
        story_url = queue.popleft()
        crawled_count += 1
        try:
            resp = session.get(story_url, timeout=8)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    m = re.search(r'(https://www\.dawn\.com/news/\d+)', href)
                    target = None
                    if m:
                        target = m.group(1)
                    elif href.startswith("/news/"):
                        m2 = re.search(r'(/news/\d+)', href)
                        if m2:
                            target = "https://www.dawn.com" + m2.group(1)

                    if target:
                        norm = normalize_url(target)
                        if norm not in found_urls:
                            found_urls.add(norm)
                            queue.append(norm)
                            discovered.append({
                                "outlet": "Dawn",
                                "language": "English",
                                "title": a.get_text(strip=True) if len(a.get_text(strip=True)) > 15 else "",
                                "url": norm,
                                "publication_date": None,
                                "event_date": None,
                                "author": None,
                                "category": "Pakistan",
                                "article_type": "News Report",
                                "summary": None,
                                "rss_content": None,
                                "collection_method": "dom_scrape",
                            })
        except Exception:
            pass

    return discovered


def discover_tribune_pool(session: requests.Session, seen_urls: Set[str], target_pool: int = 500) -> List[Dict]:
    """Discovers a wide candidate pool of Tribune articles via feeds, pagination, and sitemap."""
    discovered = []
    found_urls = set(seen_urls)

    # 1. Feeds
    feed_cats = [
        "latest", "pakistan", "business", "world", "sports", "opinion",
        "technology", "national", "sindh", "punjab", "balochistan", "khyber-pakhtunkhwa", "life-style"
    ]
    for cat in feed_cats:
        try:
            feed = feedparser.parse(f"https://tribune.com.pk/feed/{cat}")
            for entry in feed.entries:
                link = normalize_url(entry.get("link", ""))
                if not link or link in found_urls:
                    continue
                found_urls.add(link)

                pub_date = None
                if "published_parsed" in entry and entry.published_parsed:
                    from datetime import datetime, timezone
                    pub_date = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).isoformat()

                category = "Pakistan"
                if "tags" in entry and entry.tags:
                    category = entry.tags[0].term

                discovered.append({
                    "outlet": "The Express Tribune",
                    "language": "English",
                    "title": entry.get("title", ""),
                    "url": link,
                    "publication_date": pub_date,
                    "event_date": pub_date[:10] if pub_date else None,
                    "author": entry.get("author", None),
                    "category": category,
                    "article_type": "News Report",
                    "summary": entry.get("summary", ""),
                    "rss_content": None,
                    "collection_method": "rss_dom_scrape",
                })
        except Exception as e:
            logger.warning(f"Error reading Tribune feed {cat}: {e}")

    # 2. Section Pagination
    sections = ["pakistan", "business", "world", "sports", "national"]
    for sec in sections:
        if len(discovered) >= target_pool:
            break
        for page in range(1, 4):
            if len(discovered) >= target_pool:
                break
            url = f"https://tribune.com.pk/{sec}?page={page}"
            try:
                resp = session.get(url, timeout=8)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for a in soup.find_all("a", href=True):
                        href = a["href"]
                        if "/story/" in href:
                            norm = normalize_url(href)
                            if norm not in found_urls:
                                found_urls.add(norm)
                                discovered.append({
                                    "outlet": "The Express Tribune",
                                    "language": "English",
                                    "title": a.get_text(strip=True) if len(a.get_text(strip=True)) > 15 else "",
                                    "url": norm,
                                    "publication_date": None,
                                    "event_date": None,
                                    "author": None,
                                    "category": "Pakistan",
                                    "article_type": "News Report",
                                    "summary": None,
                                    "rss_content": None,
                                    "collection_method": "dom_scrape",
                                })
            except Exception:
                pass

    # 3. XML Sitemap fallback if needed
    if len(discovered) < target_pool:
        try:
            resp = session.get("https://tribune.com.pk/sitemap/posts-1.xml", timeout=12)
            if resp.status_code == 200:
                sitemap_links = re.findall(r'<loc>(https://tribune\.com\.pk/story/\d+/[^<]+)</loc>', resp.text)
                for link in sitemap_links:
                    if len(discovered) >= target_pool:
                        break
                    norm = normalize_url(link)
                    if norm not in found_urls:
                        found_urls.add(norm)
                        discovered.append({
                            "outlet": "The Express Tribune",
                            "language": "English",
                            "title": "",
                            "url": norm,
                            "publication_date": None,
                            "event_date": None,
                            "author": None,
                            "category": "Pakistan",
                            "article_type": "News Report",
                            "summary": None,
                            "rss_content": None,
                            "collection_method": "sitemap_dom_scrape",
                        })
        except Exception as e:
            logger.warning(f"Error reading Tribune sitemap: {e}")

    return discovered


def discover_jang_pool(session: requests.Session, seen_urls: Set[str], target_pool: int = 500) -> List[Dict]:
    """Discovers a wide candidate pool of Jang articles across subcategory branches."""
    discovered = []
    found_urls = set(seen_urls)

    sections = [
        ("https://jang.com.pk/category/latest-news", "قومی"),
        ("https://jang.com.pk/category/latest-news/national", "قومی"),
        ("https://jang.com.pk/category/latest-news/business", "معیشت"),
        ("https://jang.com.pk/category/latest-news/sports", "کھیل"),
        ("https://jang.com.pk/category/latest-news/world", "بین الاقوامی"),
        ("https://jang.com.pk/category/latest-news/entertainment", "انٹرٹینمنٹ"),
        ("https://jang.com.pk/category/latest-news/uk-europe", "بین الاقوامی"),
        ("https://jang.com.pk/category/latest-news/health-science", "صحت و سائنس"),
        ("https://jang.com.pk/category/today-newspaper", "اخبار"),
        ("https://jang.com.pk/category/today-newspaper/national", "قومی"),
        ("https://jang.com.pk/category/today-newspaper/sports", "کھیل"),
        ("https://jang.com.pk/category/today-newspaper/business", "معیشت"),
        ("https://jang.com.pk/category/today-newspaper/editorial", "اداریہ"),
        ("https://jang.com.pk/category/today-newspaper/columns", "کالم"),
    ]

    for sec_url, default_cat in sections:
        if len(discovered) >= target_pool:
            break
        try:
            resp = session.get(sec_url, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    m = re.search(r'/news/(\d+)', href)
                    if m:
                        full_url = f"https://jang.com.pk/news/{m.group(1)}"
                        norm = normalize_url(full_url)
                        if norm not in found_urls:
                            found_urls.add(norm)
                            title = a.get_text(strip=True) if len(a.get_text(strip=True)) > 10 else ""
                            discovered.append({
                                "outlet": "Jang",
                                "language": "Urdu",
                                "title": title,
                                "url": norm,
                                "publication_date": None,
                                "event_date": None,
                                "author": None,
                                "category": default_cat,
                                "article_type": "News Report",
                                "summary": None,
                                "rss_content": None,
                                "collection_method": "archive_dom_scrape",
                            })
        except Exception as e:
            logger.warning(f"Error scraping Jang section {sec_url}: {e}")

    return discovered


def discover_express_pool(session: requests.Session, seen_urls: Set[str], target_pool: int = 500) -> List[Dict]:
    """Discovers a wide candidate pool of Daily Express articles via feeds, pagination, and sitemap."""
    discovered = []
    found_urls = set(seen_urls)

    # 1. Feeds
    feed_cats = ["", "pakistan/", "business/", "world/", "sports/", "science/"]
    for cat in feed_cats:
        try:
            feed = feedparser.parse(f"https://www.express.pk/{cat}feed/")
            for entry in feed.entries:
                link = normalize_url(entry.get("link", ""))
                if not link or link in found_urls:
                    continue
                found_urls.add(link)

                pub_date = None
                if "published_parsed" in entry and entry.published_parsed:
                    from datetime import datetime, timezone
                    pub_date = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).isoformat()

                category = "پاکستان"
                if "tags" in entry and entry.tags:
                    category = entry.tags[0].term

                discovered.append({
                    "outlet": "Daily Express",
                    "language": "Urdu",
                    "title": entry.get("title", ""),
                    "url": link,
                    "publication_date": pub_date,
                    "event_date": pub_date[:10] if pub_date else None,
                    "author": entry.get("author", None),
                    "category": category,
                    "article_type": "News Report",
                    "summary": entry.get("summary", ""),
                    "rss_content": None,
                    "collection_method": "rss_with_dom_fallback",
                })
        except Exception as e:
            logger.warning(f"Error reading Express feed {cat}: {e}")

    # 2. Section Pagination
    sections = [
        "https://www.express.pk/pakistan/",
        "https://www.express.pk/business/",
        "https://www.express.pk/world/",
        "https://www.express.pk/sports/",
    ]
    for sec_url in sections:
        if len(discovered) >= target_pool:
            break
        for page in range(1, 6):
            if len(discovered) >= target_pool:
                break
            page_url = f"{sec_url}page/{page}/" if page > 1 else sec_url
            try:
                resp = session.get(page_url, timeout=8)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for a in soup.find_all("a", href=True):
                        href = a["href"]
                        if "/story/" in href:
                            norm = normalize_url(href)
                            if norm not in found_urls:
                                found_urls.add(norm)
                                discovered.append({
                                    "outlet": "Daily Express",
                                    "language": "Urdu",
                                    "title": a.get_text(strip=True) if len(a.get_text(strip=True)) > 10 else "",
                                    "url": norm,
                                    "publication_date": None,
                                    "event_date": None,
                                    "author": None,
                                    "category": "پاکستان",
                                    "article_type": "News Report",
                                    "summary": None,
                                    "rss_content": None,
                                    "collection_method": "rss_with_dom_fallback",
                                })
            except Exception:
                pass

    # 3. Posts sitemap if still under target_pool
    if len(discovered) < target_pool:
        try:
            resp = session.get("https://www.express.pk/sitemap/posts-1.xml", timeout=12)
            if resp.status_code == 200:
                sitemap_links = re.findall(r'<loc>(https://www\.express\.pk/story/\d+/[^<]+)</loc>', resp.text)
                for link in sitemap_links:
                    if len(discovered) >= target_pool:
                        break
                    norm = normalize_url(link)
                    if norm not in found_urls:
                        found_urls.add(norm)
                        discovered.append({
                            "outlet": "Daily Express",
                            "language": "Urdu",
                            "title": "",
                            "url": norm,
                            "publication_date": None,
                            "event_date": None,
                            "author": None,
                            "category": "پاکستان",
                            "article_type": "News Report",
                            "summary": None,
                            "rss_content": None,
                            "collection_method": "rss_with_dom_fallback",
                        })
        except Exception as e:
            logger.warning(f"Error reading Express sitemap: {e}")

    return discovered
