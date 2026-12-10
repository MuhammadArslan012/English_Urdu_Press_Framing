"""
Phase 1: targeted collection fixes (no new bulk scraping).

* Jang: all 250 articles are re-fetched; the publication date is recovered
  (meta -> JSON-LD -> visible Urdu date -> URL -> og:image upload path) and the
  article body is taken from div.detail_view_content into `text_refetched`.
* Daily Express: articles flagged by the snippet detector plus a fixed-seed
  validation sample of unflagged ones. If the sample shows truncation, all 250
  are re-fetched.
* Dawn / Tribune: "clearly broken" bodies plus a small validation sample.

Politeness: 1.5–3 s per-domain delay, retries with exponential backoff, raw HTML
cached in data/raw_html/ (never fetched twice). An outlet that blocks (HTTP
403/429) or fails repeatedly is stopped and logged; blocks are not circumvented.

Outputs:
    data/interim/refetch_results.csv   one row per re-fetched article
    data/interim/refetch_attempts.csv  one row per HTTP attempt
    outputs/refetch_summary.json / .md
    logs/refetch.log
"""

import difflib
import hashlib
import json
import logging
import random
import re
import time
import unicodedata
from collections import Counter
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.data_collection.feed_config import PIPELINE_CONFIG
from src.data_collection.pipeline import ResilientTLSAdapter

from . import config as C
from .dates import days_between, extract_date_candidates
from .utils import char_ngrams, jaccard, load_csv, save_csv, strip_html

log = logging.getLogger("refetch")


def setup_logging():
    C.LOGS_DIR.mkdir(exist_ok=True)
    if not log.handlers:
        fh = logging.FileHandler(C.LOGS_DIR / "refetch.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        log.addHandler(fh)
        log.setLevel(logging.INFO)


# ── polite fetcher ────────────────────────────────────────────────────────────

class PoliteFetcher:
    BLOCK_CODES = {403, 429, 451}

    def __init__(self, seed=C.RANDOM_SEED, offline=False):
        self.rng = random.Random(seed)
        self.offline = offline
        self.session = requests.Session()
        adapter = ResilientTLSAdapter(max_retries=0)  # retries handled below, with logging
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({
            "User-Agent": PIPELINE_CONFIG["USER_AGENT"],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,ur;q=0.8",
        })
        self.last_hit = {}
        self.consecutive_failures = Counter()
        self.stopped = {}
        self.attempts = []
        C.RAW_HTML_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def cache_path(url):
        return C.RAW_HTML_DIR / (hashlib.md5(url.encode("utf-8")).hexdigest() + ".html")

    def _wait(self, domain):
        delay = self.rng.uniform(*C.REFETCH_DELAY_RANGE)
        elapsed = time.time() - self.last_hit.get(domain, 0)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self.last_hit[domain] = time.time()

    def get(self, url, outlet, article_id):
        """Return (html or None, status) where status is 'cache', 'ok' or a failure reason."""
        cp = self.cache_path(url)
        if cp.exists():
            self.attempts.append(dict(article_id=article_id, outlet=outlet, url=url, attempt=0,
                                      result="cache_hit", http_status=None, seconds=0))
            return cp.read_text(encoding="utf-8"), "cache"
        if self.offline:
            return None, "offline_no_cache"
        if outlet in self.stopped:
            return None, "outlet_stopped"
        domain = urlparse(url).netloc
        reason = "unknown"
        for attempt in range(1, C.REFETCH_MAX_RETRIES + 1):
            self._wait(domain)
            t0 = time.time()
            try:
                resp = self.session.get(url, timeout=C.REFETCH_TIMEOUT, allow_redirects=True)
                code = resp.status_code
                secs = round(time.time() - t0, 2)
                self.attempts.append(dict(article_id=article_id, outlet=outlet, url=url, attempt=attempt,
                                          result=f"http_{code}", http_status=code, seconds=secs))
                if code == 200:
                    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                        resp.encoding = "utf-8"
                    html = resp.text
                    cp.write_text(html, encoding="utf-8")
                    self.consecutive_failures[outlet] = 0
                    log.info(f"OK {outlet} {article_id} {url} ({secs}s, attempt {attempt})")
                    return html, "ok"
                if code in self.BLOCK_CODES:
                    reason = f"blocked_http_{code}"
                    self.stopped[outlet] = reason
                    log.error(f"BLOCKED {outlet} {article_id} {url}: HTTP {code}. Stopping outlet, not retrying.")
                    return None, reason
                if code == 404 or code == 410:
                    reason = f"http_{code}"
                    log.warning(f"GONE {outlet} {article_id} {url}: HTTP {code}")
                    break
                reason = f"http_{code}"
                log.warning(f"RETRY {outlet} {article_id} {url}: HTTP {code} (attempt {attempt})")
            except requests.exceptions.RequestException as e:
                reason = type(e).__name__
                self.attempts.append(dict(article_id=article_id, outlet=outlet, url=url, attempt=attempt,
                                          result=reason, http_status=None, seconds=round(time.time() - t0, 2)))
                log.warning(f"RETRY {outlet} {article_id} {url}: {reason}: {e} (attempt {attempt})")
            time.sleep(C.REFETCH_BACKOFF ** attempt)
        self.consecutive_failures[outlet] += 1
        if self.consecutive_failures[outlet] >= C.REFETCH_MAX_CONSECUTIVE_FAILURES:
            self.stopped[outlet] = f"{C.REFETCH_MAX_CONSECUTIVE_FAILURES}_consecutive_failures"
            log.error(f"STOP {outlet}: {self.stopped[outlet]}")
        log.warning(f"FAIL {outlet} {article_id} {url}: {reason}")
        return None, reason


# ── outlet parsers ────────────────────────────────────────────────────────────

def _paras(container, tags=("p",)):
    if container is None:
        return []
    ps = [p.get_text(" ", strip=True) for p in container.find_all(list(tags))]
    ps = [re.sub(r"\s+", " ", p).strip() for p in ps if p and p.strip()]
    if not ps:  # container without <p>: fall back to line breaks
        ps = [re.sub(r"\s+", " ", l).strip() for l in container.get_text("\n", strip=True).split("\n")]
        ps = [p for p in ps if p]
    return ps


def _title(soup):
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(" ", strip=True)
    og = soup.find("meta", attrs={"property": "og:title"})
    return og.get("content", "").strip() if og else ""


def _remove(soup, selectors):
    for sel in selectors:
        for el in soup.select(sel):
            el.decompose()


def parse_jang(html, url):
    soup = BeautifulSoup(html, "html.parser")
    dates = extract_date_candidates(soup, url, visible_selectors=(".detail-time",))
    body = soup.select_one("div.detail_view_content")
    if body is not None:
        _remove(body, ["script", "style", "figure", "figcaption", ".content-area-ads"])
    return {"title": _title(soup), "paragraphs": _paras(body, ("p",)), "container": "div.detail_view_content" if body else None,
            "dates": dates}


def parse_express(html, url):
    soup = BeautifulSoup(html, "html.parser")
    dates = extract_date_candidates(soup, url)
    body = soup.select_one("div.mainstorycontent-parent") or soup.select_one("div.story-box-section")
    if body is not None:
        _remove(body, ["script", "style", "figure", "figcaption", ".related-news", ".ads-container", ".share-bar"])
    return {"title": _title(soup), "paragraphs": _paras(body), "container": "div.mainstorycontent-parent" if body else None,
            "dates": dates}


def parse_dawn(html, url):
    soup = BeautifulSoup(html, "html.parser")
    dates = extract_date_candidates(soup, url)
    body = soup.select_one("div.story__content") or soup.select_one("article .story__content")
    if body is not None:
        _remove(body, ["script", "style", "figure", "figcaption"])
    return {"title": _title(soup), "paragraphs": _paras(body), "container": "div.story__content" if body else None,
            "dates": dates}


def parse_tribune(html, url):
    soup = BeautifulSoup(html, "html.parser")
    dates = extract_date_candidates(soup, url)
    body = soup.select_one("span.story-text") or soup.select_one("div.story-text") or soup.select_one("div.story-content")
    if body is not None:
        _remove(body, ["script", "style", "figure", "figcaption"])
    return {"title": _title(soup), "paragraphs": _paras(body), "container": body.name + ".story" if body else None,
            "dates": dates}


PARSERS = {"Jang": parse_jang, "Daily Express": parse_express, "Dawn": parse_dawn,
           "The Express Tribune": parse_tribune}


# ── comparisons ───────────────────────────────────────────────────────────────

def norm_title(t):
    t = unicodedata.normalize("NFKC", t or "")
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def title_similarity(a, b):
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def choose_date(cands):
    """First candidate in priority order + agreement check across candidates.

    `image_path` (the og:image upload folder) is a last-resort source only: images
    are often reused from earlier stories, so it neither overrides nor vetoes a
    date the page states itself (meta / JSON-LD / visible / URL)."""
    if not cands:
        return None, None, None, None
    primary = [c for c in cands if c[0] != "image_path"]
    pool = primary or cands
    src, raw, iso = pool[0]
    spread = max(days_between(iso, c[2]) or 0 for c in pool)
    return src, raw, iso, spread


# ── selection of what to re-fetch ─────────────────────────────────────────────

def snippet_flags(df):
    """Snippet detector: text ≈ RSS summary or body below SNIPPET_MAX_WORDS words.
    (collection_method is 'rss_with_dom_fallback' for *every* Express row, so it
    carries no per-article signal and is not used.)"""
    summ = df["summary"].map(strip_html)
    sim = [jaccard(char_ngrams(t or ""), char_ngrams(s)) if s else 0.0 for t, s in zip(df["text"], summ)]
    words = df["text"].fillna("").str.split().str.len()
    reason = np.where(np.array(sim) >= C.SNIPPET_SUMMARY_SIMILARITY, "near_identical_to_summary",
                      np.where(words < C.SNIPPET_MAX_WORDS, f"below_{C.SNIPPET_MAX_WORDS}_words", ""))
    return pd.Series(reason, index=df.index)


def broken_english_flags(df):
    words = df["text"].fillna("").str.split().str.len()
    return pd.Series(np.where(words < C.SNIPPET_MAX_WORDS, f"below_{C.SNIPPET_MAX_WORDS}_words", ""), index=df.index)


# ── main ──────────────────────────────────────────────────────────────────────

def refetch_one(fetcher, row, selection_reason):
    rec = dict(article_id=row["article_id"], outlet=row["outlet"], url=row["url"],
               selection_reason=selection_reason, fetch_status=None, fail_reason=None,
               refetched_title=None, title_similarity=None, container=None,
               text_refetched=None, refetched_words=None, stored_words=len(str(row["text"]).split()),
               date_source=None, date_raw=None, date_recovered=None, date_candidates=None,
               date_candidate_spread_days=None)
    html, status = fetcher.get(row["url"], row["outlet"], row["article_id"])
    if html is None:
        rec.update(fetch_status="failed", fail_reason=status)
        return rec
    rec["fetch_status"] = "ok" if status == "ok" else "cache"
    p = PARSERS[row["outlet"]](html, row["url"])
    rec["refetched_title"] = p["title"]
    rec["title_similarity"] = round(title_similarity(row["title"], p["title"]), 3)
    rec["container"] = p["container"]
    if p["paragraphs"]:
        rec["text_refetched"] = "\n\n".join(p["paragraphs"])
        rec["refetched_words"] = len(rec["text_refetched"].split())
    src, raw, iso, spread = choose_date(p["dates"])
    rec.update(date_source=src, date_raw=raw, date_recovered=iso, date_candidate_spread_days=spread,
               date_candidates=json.dumps([list(c) for c in p["dates"]], ensure_ascii=False))
    if not p["paragraphs"]:
        rec["fail_reason"] = "body_container_not_found"
    return rec


def run_batch(fetcher, rows, reason_map, label):
    out = []
    n = len(rows)
    for i, (_, row) in enumerate(rows.iterrows(), 1):
        out.append(refetch_one(fetcher, row, reason_map.get(row["article_id"], "")))
        if i % 10 == 0 or i == n:
            print(f"  [{label}] {i}/{n}", flush=True)
    return out


def main(offline=False, outlets=None):
    setup_logging()
    C.INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df = load_csv(C.MAIN_CSV)
    fetcher = PoliteFetcher(offline=offline)
    outlets = outlets or ["Jang", "Daily Express", "The Express Tribune", "Dawn"]
    results, summary = [], {"config": {k: getattr(C, k) for k in [
        "REFETCH_DELAY_RANGE", "REFETCH_MAX_RETRIES", "REFETCH_BACKOFF", "REFETCH_TIMEOUT",
        "REFETCH_MAX_CONSECUTIVE_FAILURES", "SNIPPET_MAX_WORDS", "SNIPPET_SUMMARY_SIMILARITY",
        "EXPRESS_VALIDATION_SAMPLE", "REFETCH_SAMPLE_PER_ENGLISH_OUTLET", "TRUNCATION_RATIO",
        "TRUNCATION_MIN_EXTRA_WORDS", "TITLE_MATCH_MIN", "DATE_CONSISTENCY_MAX_DAYS", "RANDOM_SEED"]}}
    log.info(f"=== refetch run start, outlets={outlets}, offline={offline} ===")

    if "Jang" in outlets:
        j = df[df["outlet"] == "Jang"]
        print(f"Jang: re-fetching {len(j)} articles (dates unreliable for all 250)")
        results += run_batch(fetcher, j, {a: "jang_all_dates_unreliable" for a in j["article_id"]}, "Jang")

    if "Daily Express" in outlets:
        e = df[df["outlet"] == "Daily Express"]
        flags = snippet_flags(e)
        flagged = e[flags != ""]
        unflagged = e[flags == ""].sample(n=C.EXPRESS_VALIDATION_SAMPLE, random_state=C.RANDOM_SEED)
        rmap = {a: f"snippet_flag:{flags[i]}" for i, a in flagged["article_id"].items()}
        rmap.update({a: "validation_sample_unflagged" for a in unflagged["article_id"]})
        print(f"Daily Express: {len(flagged)} flagged + {len(unflagged)} validation sample")
        ex = run_batch(fetcher, pd.concat([flagged, unflagged]), rmap, "Express")
        val = pd.DataFrame([r for r in ex if r["selection_reason"] == "validation_sample_unflagged"])
        val_trunc = val[(val["refetched_words"].notna()) &
                        (val["refetched_words"] >= C.TRUNCATION_RATIO * val["stored_words"]) &
                        (val["refetched_words"] - val["stored_words"] >= C.TRUNCATION_MIN_EXTRA_WORDS)]
        summary["express_validation"] = {
            "sample_size": len(val), "fetched": int(val["text_refetched"].notna().sum()),
            "truncated_in_sample": int(len(val_trunc)), "truncated_ids": val_trunc["article_id"].tolist(),
            "decision": "refetch_all_250" if len(val_trunc) else "stop: no truncation in validation sample",
        }
        if len(val_trunc):
            rest = e[~e["article_id"].isin([r["article_id"] for r in ex])]
            print(f"Daily Express: truncation found in sample -> re-fetching remaining {len(rest)}")
            ex += run_batch(fetcher, rest, {a: "refetch_all_after_validation" for a in rest["article_id"]}, "Express-all")
        results += ex

    for outlet in [o for o in ["The Express Tribune", "Dawn"] if o in outlets]:
        g = df[df["outlet"] == outlet]
        flags = broken_english_flags(g)
        broken = g[flags != ""]
        sample = g[flags == ""].sample(n=C.REFETCH_SAMPLE_PER_ENGLISH_OUTLET, random_state=C.RANDOM_SEED)
        rmap = {a: f"broken_flag:{flags[i]}" for i, a in broken["article_id"].items()}
        rmap.update({a: "validation_sample_unflagged" for a in sample["article_id"]})
        print(f"{outlet}: {len(broken)} flagged + {len(sample)} validation sample")
        results += run_batch(fetcher, pd.concat([broken, sample]), rmap, outlet)

    res = pd.DataFrame(results)
    stored = df.set_index("article_id")
    res["stored_publication_date"] = res["article_id"].map(stored["publication_date"])
    # truncation flag for every re-fetched row
    res["stored_truncated"] = ((res["refetched_words"].fillna(0) >= C.TRUNCATION_RATIO * res["stored_words"]) &
                               (res["refetched_words"].fillna(0) - res["stored_words"] >= C.TRUNCATION_MIN_EXTRA_WORDS))
    save_csv(res, C.INTERIM_DIR / "refetch_results.csv")
    att = pd.DataFrame(fetcher.attempts)
    save_csv(att, C.INTERIM_DIR / "refetch_attempts.csv")

    # summary table per outlet
    tab = []
    for o, g in res.groupby("outlet"):
        ok = g["fetch_status"].isin(["ok", "cache"])
        body = g["text_refetched"].notna()
        fails = Counter(g.loc[~ok, "fail_reason"]) + Counter(g.loc[ok & ~body, "fail_reason"].fillna("no_body"))
        tab.append({"outlet": o, "attempted": len(g), "fetched": int(ok.sum()), "body_extracted": int(body.sum()),
                    "failed": int((~ok | ~body).sum()), "failure_reasons": dict(fails),
                    "date_recovered": int(g["date_recovered"].notna().sum()),
                    "stored_truncated": int(g["stored_truncated"].sum())})
    summary["per_outlet"] = tab
    summary["stopped_outlets"] = fetcher.stopped
    summary["http_attempts"] = int((att["attempt"] > 0).sum()) if len(att) else 0
    summary["cache_hits"] = int((att["result"] == "cache_hit").sum()) if len(att) else 0
    # offline (cache-only) runs must not overwrite the record of the live fetch in outputs/
    summary_path = (C.INTERIM_DIR / "refetch_summary_offline.json") if offline else (C.OUTPUTS_DIR / "refetch_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    log.info(f"=== refetch run end: {json.dumps(tab, default=str)} stopped={fetcher.stopped} ===")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    return res, summary


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use only cached HTML")
    ap.add_argument("--outlets", nargs="*")
    a = ap.parse_args()
    main(offline=a.offline, outlets=a.outlets)
