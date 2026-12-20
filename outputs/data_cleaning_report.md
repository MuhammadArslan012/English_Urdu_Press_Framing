# Data cleaning report: English vs Urdu Press Framing (data stage)

Cleaning version `v2.0` · branch `data-cleaning-phase` · run on Python 3.14.6 / Windows 11.
Every number below comes from files produced by `python -m src.cleaning.run_all`
(`outputs/audit_before.json`, `outputs/refetch_summary.json`, `outputs/cleaning_stats.json`,
`outputs/event_review_summary.json`, `data/cleaned/*.csv`). Thresholds are in `src/cleaning/config.py`.
Last full run: 2026-12-09, `python -m src.cleaning.run_all --offline --notebook` (re-fetch served from the HTML cache).

## 1. Summary

This phase fixed collection errors, cleaned the 1,000 collected articles, and prepared
event verification for human review. No new bulk scraping was done; the original CSVs were not modified.

- **Final dataset: 982 included articles, 18 rejected** (all 18 are duplicates; every rejection is
  logged in `data/cleaned/rejected_articles.csv`). All 1,000 rows remain in `articles_clean_v2.csv`
  with `collection_status = rejected` for the 18.

| Outlet | Language | Before | Rejected | Final |
|---|---|---|---|---|
| Dawn | English | 250 | 17 | 233 |
| The Express Tribune | English | 250 | 0 | 250 |
| Jang | Urdu | 250 | 1 | 249 |
| Daily Express | Urdu | 250 | 0 | 250 |
| **Total** | | **1,000** | **18** | **982** (483 English, 499 Urdu) |

- **Jang publication dates: all 250 were unreliable, not 150.** 248 were recovered from the article pages;
  2 remain unrecoverable (documented below).
- **The Jang/Daily Express length gap was ticker contamination in Jang, not Express snippets.**
  Jang mean length fell from 1,850.7 to 180.5 words over all 250 rows (180.1 for the 249 included; 90.4% of stored
  words removed on average).
  Daily Express was not truncated (0 of 30 validation articles).
- The 28 original "event" clusters are keyword topics (27 of 28 fail at least one single-event check). Their 515
  included members were re-grouped into **80 proposed events** for human review; **15** already have ≥ 2 English and
  ≥ 2 Urdu articles, 37 are cross-lingual, and 11 suggested merges could add up to 8 more. **No final event IDs were
  assigned**: that happens only after two annotators agree (`outputs/event_annotation_guidelines.md`).
- 4 Tribune ↔ Daily Express pairs (same media group) are flagged as possible translations; none was removed.

## 2. Starting state (from `outputs/audit_before.md`)

- 1,000 rows × 15 columns, all text; 0 duplicate `article_id`s or URLs; 250 per outlet; 500 English / 500 Urdu.
- Batches: 500 + 500 rows, URL overlap 0, all 1,000 batch URLs found in main, **but only 76 of 1,000
  batch `article_id`s equal main's ID for the same URL** (batch ID ranges M0001–M0725 and M0426–M1150).
- `collection_status` = `full_text` and `article_type` = `News Report` for all 1,000 rows (constant).
- Each outlet used exactly one `collection_method`, so outlet and method are fully confounded.
- Missing values: Jang `summary` 250, `author` 250, `publication_date`/`event_date` 150; Dawn `summary` 15;
  Tribune `author` 5; Express `author` 1.
- Length (words, mean / median): Dawn 520.0 / 469; Tribune 470.0 / 407; **Jang 1,850.7 / 1,787.5**;
  Daily Express 296.7 / 223.5.
- Window 2026-09-01 – 2026-11-30: out of window Tribune 44 (2020-03 to 2026-08), Daily Express 10
  (2025-03 to 2026-08); all 250 Dawn articles are dated 26–30 Nov 2026.
- Clusters: 28 clusters, 789 assignments, 526 unique articles, 179 articles in more than one cluster,
  263 extra assignments from multi-membership. Cluster date spans up to 2,347 days.
- Schema: the designed field **`sampling_role` was missing**; no other field was renamed or missing.

## 3. Problems found (with evidence)

| # | Problem | Evidence | Fix |
|---|---|---|---|
| P1 | Jang dates were collection timestamps | The 100 "dated" Jang rows share one timestamp, 2026-11-28 13:01:09.3878–.3884 UTC (1 distinct minute, microsecond spacing). `pipeline.discover_jang_articles` writes `datetime.now()` as `publication_date`. The other 150 were empty. | Re-fetched all 250 Jang pages; date recovered from the page (§4.1) |
| P2 | Jang ticker leakage | All 250 Jang texts contain repeated paragraphs; on average 62.2% of characters are in repeated paragraphs. Stored text = body run together + body as paragraphs + inline related-story cards + "… سے مزید" section header + ticker cards (each headline+lede repeated). On a live page the article body (`div.detail_view_content`) is 105 words against 1,800 stored. | Body re-extracted from `div.detail_view_content`; stored-text rules as fallback (§5.1) |
| P3 | Suspected Express snippets | 0 of 250 Express texts are near-identical to the RSS summary (char-3gram Jaccard ≥ 0.85); 18 are below 120 words. `collection_method = rss_with_dom_fallback` is the same for all 250, so it says nothing per article. | Re-fetched 18 flagged + 30 random unflagged; **0 truncated** → hypothesis rejected (§4.2) |
| P4 | Tribune widgets | 214 texts end with `COMMENTS`, 19 with `COMMENTS (1)`, others `COMMENTS (2)`/`(3)`; 15 print-edition lines; 2 op-ed social lines | Tail rules (§5.1) |
| P5 | Dawn split inline links | Link text extracted as its own paragraph, e.g. "Sindh CM Murad Ali Shah ¶ said ¶ categorically…"; 123 Dawn articles had paragraphs of ≤ 3 words | 742 breaks re-joined (§5.1) |
| P6 | Dawn web/print duplicates | Same story under a web URL and a "Newspaper" URL, e.g. M0512/M0117 ("JI's Maulana Hidayatur Rehman joins Balochistan cabinet" / "Jamaat joins Balochistan cabinet", cosine 0.998) | Near-duplicate removal (§5.4) |
| P7 | Topic-like clusters | The linker (`scripts/refine_and_link_1000_events.py`) matches any one of a few generic terms, e.g. "سعودی عرب", "فائرنگ", "ٹرین", `apple`, `pta`, on title + summary + first 1,000 characters | Proposed events (§7) |
| P8 | Inconsistent labels | 34 distinct `category` values (sections such as Pakistan/World/قومی, not domains); 16 cluster domain labels | Fixed taxonomy (§5.6) |
| P9 | Mixed scripts | 5 articles outside the script thresholds: Arabic tweets embedded in Tribune M0131, M0146, M0148, M0245; an English tweet in Express M0442 | Flagged `mixed_script`, kept |
| P10 | Out-of-window articles | 54 (above), mostly Tribune sitemap archive items | Flagged `in_window = False`, kept |
| P11 | Report inconsistency | The original collection report (`outputs/main_collection_report.md`, since removed from the repo; it remains in git history at commit 1af0bc4) said 787 assignments and a "strictly filtered" date window; the cluster file and a re-run give 789, and 54 articles are outside the window | Documented |
| P12 | Dawn `summary` = full body | Dawn summary near-identical to text in 235 of 250 rows | `summary` = first paragraph of `text_clean` (`summary_source`) |
| P13 | Tribune headline inside the body | Found by the gap check: 249 of 250 Tribune bodies began with the headline repeated as a paragraph (and 3 old archive pages with "June 28, 2020 / 1 min read / PHOTO: FILE" lines). This inflated Tribune lengths, double-counted headline words, and made Tribune headlines match their own bodies trivially. | Removed (§5.1); event proposals recomputed (§7) |
| P14 | Embedded-tweet leftovers | Found by the EDA: 62 inline `pic.twitter.com/…` links in 34 articles, 21 other URLs and 60 tweet signatures ("— Name (@handle) date") in 21 Tribune articles | Links and signatures removed, tweet text kept as a quotation (§5.1) |

## 4. Collection fixes (Phase 1, `src/cleaning/refetch.py`)

Polite fetching: per-domain random delay 1.5–3.0 s, up to 3 attempts with exponential backoff
(factor 2.0), 20 s timeout, stop an outlet after 8 consecutive failures or on HTTP 403/429/451. Jang used the
existing `ResilientTLSAdapter`. HTML is cached in `data/raw_html/` (334 HTTP attempts, 0 outlets stopped,
0 blocks). Every attempt is in `logs/refetch.log` and `data/interim/refetch_attempts.csv`.

| Outlet | Selected (reason) | Fetched | Body extracted | Failed (reason) | Date found | Stored body truncated |
|---|---|---|---|---|---|---|
| Jang | 250 (all dates unreliable) | 250 | 249 | 1 (body container missing: M0353) | 249 | 0 |
| Daily Express | 18 flagged (<120 words) + 30 validation | 48 | 48 | 0 | 48 | 0 |
| The Express Tribune | 8 flagged (<120 words) + 10 validation | 18 | 18 | 0 | 18 | 1* |
| Dawn | 8 flagged (<120 words) + 10 validation | 18 | 18 | 0 | 18 | 0 |

\*M0150: the Tribune URL now serves a different story (title similarity 0.296, "Iranian army says it shot
down 'enemy reconnaissance drone'…" vs stored "Naval blockade signals 'adversary's failure'…"), so the longer page
is not the same article; the stored text is kept.

### 4.1 Jang date recovery

Sources tried in order: `<meta article:published_time>` and other date meta tags → JSON-LD `datePublished` →
visible date element (`.detail-time`, Urdu month names and Urdu numerals) → date in the URL → `og:image`
upload folder (`/updates/YYYY-MM-DD/`, last resort only, because images are reused across stories). The
archive/section listing source was **not used**: the listings are current pages and no longer contain these
articles. Jang pages carry no date meta tags or JSON-LD.

| Method | Recovered |
|---|---|
| meta | 0 |
| JSON-LD | 0 |
| visible Urdu date | **248** |
| URL | 0 (Jang URLs are `/news/<id>`) |
| image upload path | 0 used (it disagreed with the visible date by 4 days for M0302, a reused image) |
| **still missing** | **2** |

The 2 unrecoverable: M0254 (headline rewritten since collection, title similarity 0.393) and M0353 (no article
body/headline on the page any more). A date is only taken from a page whose title matches the stored title
(difflib ratio ≥ 0.85), whose date candidates agree within 1 day and are not after 2026-11-30.
Raw strings are kept in `date_raw` (e.g. `30 نومبر ، 2026`).

Sanity check: 100 Jang articles had been collected on 2026-11-28 13:01 UTC, so none can be published later.
Their recovered dates are 2026-11-27 (34) and 2026-11-28 (65), with 1 unrecoverable; **0 are later than the collection day**.
All 248 recovered Jang dates fall in November 2026.

### 4.2 Daily Express snippet check

Detector: text near-identical to the RSS summary (char-3gram Jaccard ≥ 0.85) or under 120 words.
It flagged 18 articles (all for length). Those 18 and 30 random unflagged articles (seed 42) were re-fetched
and their full body extracted from `div.mainstorycontent-parent`:
**0 of 30 validation articles and 0 of 18 flagged articles were truncated** (truncated = re-fetched body ≥
1.25 × stored words and ≥ 25 more words). Per the agreed rule, the remaining 202 were not re-fetched.
All 48 page dates (`article:published_time`) agree with the stored RSS date within 1 day; mean title
similarity 0.992. The short Express articles are genuinely short; `is_snippet` is False for all 1,000 rows.

## 5. Cleaning steps (Phase 2)

### 5.1 Boilerplate rules (`src/cleaning/boilerplate.py`; examples in `outputs/cleaning_examples.md`)

| Rule | Outlet | Fired |
|---|---|---|
| Re-extracted Jang body used (`text_source = refetched`) | Jang | 248 articles |
| Stored-text fallback: cut at "… سے مزید" section marker | Jang | 2 |
| … ticker paragraphs removed by the fallback | Jang | 98 |
| … inline related-story card paragraphs removed | Jang | 4 |
| … run-on first paragraph removed | Jang | 2 |
| Photo caption ("— فائل فوٹو") removed | Jang | 1 |
| `COMMENTS (n)` widget | Tribune | 239 |
| "Published in The Express Tribune, …" | Tribune | 15 |
| "Like Opinion & Editorial on Facebook…" | Tribune | 2 |
| Split inline links re-joined | Dawn | 742 |
| "Published in Dawn, …" | Dawn | 160 |
| "Also read / Read more / یہ بھی پڑھیں" lines (≤ 30 words) | all | 42 |
| Lone punctuation lines | all | 14 |
| Social "follow us" lines | all | 1 |
| First paragraph repeating the headline | all (Tribune 249 of 250) | 252 |
| Archive header lines (date, "N min read", "PHOTO: …") | Tribune | 7 |
| Inline `pic.twitter.com/…` links | all | 62 |
| Tweet signatures "— Name (@handle) date" | all | 60 |
| Other inline URLs | all | 21 |

Daily Express: no outlet-specific boilerplate was found (no repeated lines across articles; endings are article text).

**Validation of the Jang fallback rules.** The stored-text rules were applied to all 249 Jang articles with a
re-fetched body and compared with that body: char-trigram Jaccard mean 0.984, median 1.000, 98.8% ≥ 0.9.
Jang `text_clean` therefore comes from the re-fetched page for 248 articles (title and date checks passed) and
from the stored text (fallback) for 2. Words removed per Jang article vs stored `text`: mean 1,670.2, median
1,653 (mean share removed 90.3%), the size of the ticker contamination.

### 5.2 Normalisation (`src/cleaning/normalize.py`)

All text: NFC; remove U+200B, U+200D, U+200E, U+200F, U+2060, U+FEFF; ZWNJ between letters → space, else removed;
Unicode spaces → space; every line break → paragraph break.
Urdu only: presentation forms → base letters; ي/ى → ی; ك → ک; ه → ہ (ه + ٔ → ۂ); ھ (do-chashmi) untouched;
tatweel removed; diacritics (U+064B–U+0652, U+0656–U+065F, U+0670, U+06D6–U+06ED) stripped
(`URDU_STRIP_DIACRITICS = True`); hamza above/below kept; "۔" kept as the sentence boundary.
The original `text` is untouched; normalisation applies only to `text_clean`.

### 5.3 Language and relevance checks (`src/cleaning/language.py`)

- Script: Arabic-script share of letters in `text_clean`. Urdu ≥ 0.70 and English ≤ 0.05 → `ok`; between those and
  0.5 → `mixed_script` (kept); beyond 0.5 → `wrong_language` (rejected). Result: 995 ok, **5 mixed_script**
  (the embedded tweets in P9), 0 wrong language.
- Non-article rules (prayer/Namaz or Sehr-Iftar timings with ≥ 5 clock times; timetables with ≥ 8; ad/notice titles;
  headline-only; body < 40 words): **0 rejections.** The minimum was first 60 words; that rejected 11 items of
  43–57 words, all genuine short news (e.g. Dawn business briefs "Deep breath" on the Sanofi–Insmed deal, "Frozen
  assets" on Binance; "State Bank of Pakistan's reserves up $8m"), so it was lowered to 40.
  Titles that mention prayer or adverts (e.g. Express M0492 on a Fajr-prayer campaign, M0926 on a removed TV advert)
  are news and were not rejected.

### 5.4 Duplicates (`src/cleaning/dedup.py`)

Within each language: exact (MD5 of normalised lower-cased text) and near duplicates (char_wb 3–5-gram TF-IDF
cosine ≥ 0.90). Exact and near edges form one graph; per connected group one copy survives (in-window first,
then longer, then lower ID); the others are rejected with `duplicate_of`.

| | English | Urdu |
|---|---|---|
| Exact duplicates rejected | 2 | 0 |
| Near-duplicates rejected | 15 | 1 |
| of which across outlets | 3 | 1 |

- Same-outlet (14): Dawn web and print ("Newspaper") versions of one story, plus one running-story
  update (M0024 "Man buried under rubble rescued alive…" superseded by M0003 "Death toll … rises to 12";
  23 of 35 paragraphs identical).
- **Cross-outlet (4): the same wire story run by two outlets**, e.g. M0565 (Dawn) / M0626 (Tribune) "Como punish
  Juventus…", M0008 (Dawn) / M0142 (Tribune) "US military says cyber systems secure…", M0297 (Jang) / M0958
  (Express) Australia–NZ squad announcement. These follow the agreed within-language rule (one copy kept),
  but each removes one outlet's version; they can be restored from `rejected_articles.csv` if outlet-level
  wire-copy framing is wanted.
- The audit found 87 Urdu near-duplicate pairs before cleaning; they came from the shared Jang ticker text and
  disappeared after cleaning.

### 5.5 Dates

`publication_date` is an ISO date in Pakistan time (Asia/Karachi): Jang from the page, the others from the
stored RSS timestamp converted from UTC. `in_window` ∈ True/False/unknown. Out-of-window articles are kept and
flagged. `event_date` is left **empty** for all rows: the stored values were copies of the publication date.
An extraction of explicit dates was added (§5.9), but it is only 68% accurate, so its output is kept as unverified
`event_date_candidate` values and `event_date` is filled only after human confirmation.

| Final rows | in window | out of window | unknown |
|---|---|---|---|
| Dawn | 233 | 0 | 0 |
| The Express Tribune | 206 | 44 | 0 |
| Jang | 247 | 0 | 2 |
| Daily Express | 240 | 10 | 0 |

### 5.6 Domain taxonomy (`src/cleaning/taxonomy.py`)

Fixed list: Politics & Government, Diplomacy & Foreign Affairs, Defence & Security, Courts & Crime,
Business & Economy, Science & Technology, Health & Education, Sports, Entertainment & Culture,
Environment & Disaster (+ Unassigned). `domain_original` keeps the outlet label.

| Original label(s) | Mapping |
|---|---|
| Business, بزنس, معیشت | Business & Economy (label map) |
| Sport, Sports, کھیل | Sports |
| Tech, Technology, سائنس/ٹیکنالوجی | Science & Technology |
| Entertainment, انٹرٹینمنٹ, لائف اسٹائل | Entertainment & Culture |
| صحت | Health & Education |
| Section-only labels: Pakistan, World, Newspaper, Prism, Balochistan, K-P, Khyber Pakhtunkhwa, Punjab, Sindh, Editorial, Opinion, انٹر نیشنل, پاکستان, قومی, کراچی, لاہور, بلاگ, خاص خبریں, دلچسپ و عجیب, ٹاپ ٹرینڈ, فیکٹ چیک | bilingual keyword rules on title (×2) + first 200 words; assigned only if best score ≥ 2 and strictly ahead of the runner-up, else Unassigned |

Cluster labels (16 variants) map one-to-one, e.g. "Politics and government / Diplomacy" and
"… / Foreign Affairs" → Diplomacy & Foreign Affairs; "Crime and courts / National Security" → Defence & Security;
"Crime and courts / Disaster" → Environment & Disaster (full table in `taxonomy.CLUSTER_LABEL_MAP`).

Result (final rows): label_map 275, keyword_rules 539, **unassigned 168**.
`article_type`: 22 set to `opinion` (Tribune Editorial/Opinion 21, Express بلاگ 1).

| Domain | English | Urdu |
|---|---|---|
| Business & Economy | 85 | 79 |
| Courts & Crime | 38 | 78 |
| Defence & Security | 31 | 25 |
| Diplomacy & Foreign Affairs | 7 | 12 |
| Entertainment & Culture | 5 | 25 |
| Environment & Disaster | 14 | 12 |
| Health & Education | 33 | 24 |
| Politics & Government | 70 | 67 |
| Science & Technology | 30 | 42 |
| Sports | 82 | 55 |
| Unassigned | 88 | 80 |

### 5.7 Length flags

Per outlet, IQR fences (×1.5) on log(word_count) of included rows:

| Outlet | low fence (words) | high fence | too_short | too_long |
|---|---|---|---|---|
| Dawn | 108.9 | 1,912.5 | 6 | 1 |
| The Express Tribune | 80.7 | 1,914.0 | 2 | 1 |
| Jang | 31.7 | 734.5 | 0 | 1 |
| Daily Express | 54.3 | 973.3 | 0 | 5 |

### 5.8 Headline-vs-body check (`src/cleaning/headline_check.py`; flags only)

Each headline (`query: `) is compared with its own body without the headline (`passage: `, first 300 words) using
multilingual-e5, and the own body is ranked among all bodies of the same language. An article is flagged when its own
body ranks outside the top 10 **and** its cosine is below the 99th percentile of mismatched headline–body pairs.

| | English | Urdu |
|---|---|---|
| Own body is the single best match | 75.8% | 87.0% |
| Own body in the top 10 | 96.9% | 99.8% |
| Median cosine: own pair / mismatched pairs | 0.857 / 0.738 | 0.867 / 0.755 |
| Flagged | 12 | 1 |

All 13 flagged articles were read: **every one has the correct body.** The flags come from figurative headlines
("Deep breath", "Loose talk", "Beyond the classroom"), Dawn multi-story columns ("DATA POINTS", "COMPANY NEWS", which
bundle several items in one row), and headlines that pick one angle of a broad story. Conclusion: no headline–body
mismatches in the corpus. The columns `headline_body_cosine`, `headline_body_rank` and `headline_body_flag` are kept.

### 5.9 Event-date candidates (`src/cleaning/dates.py`)

The lead (first 3 paragraphs) is searched for an explicit day and month (e.g. "Nov 26", "22 نومبر"; Urdu digits
handled) that is 0–14 days before publication; a missing year is taken from the publication date. Weekday-only and
relative dates are ignored, and later dates are skipped as announcements. **47 of 982** articles contain such a date.
A manual check of all 47 found **32 (68%)** to be the date of the article's main occurrence; the other 15 are
background dates (e.g. M0005: the cable fault was *reported* on 18 Nov, the article is about it being *fixed*).
The values are stored as `event_date_candidate` / `event_date_candidate_raw` for the reviewers; `event_date` stays empty.

## 6. Rejection summary

| Stage | Reason | Dawn | Tribune | Jang | Express | Total |
|---|---|---|---|---|---|---|
| deduplication | exact_duplicate | 2 | 0 | 0 | 0 | 2 |
| deduplication | near_duplicate | 15 | 0 | 1 | 0 | 16 |
| relevance_check | any | 0 | 0 | 0 | 0 | 0 |
| language_check | any | 0 | 0 | 0 | 0 | 0 |
| **Total** | | **17** | **0** | **1** | **0** | **18** |

## 7. Event verification support (Phase 3, `src/cleaning/event_review.py`)

Everything in this section is a **proposal**. `event_id` stays empty for all rows until the team's review
(`outputs/event_annotation_guidelines.md`, then `src/cleaning/compute_agreement.py`).

### 7.1 The 28 original clusters are candidates, not events

The clusters come from `scripts/refine_and_link_1000_events.py`, which links an article when it contains any one of a
few generic terms (P7). Each cluster was scored (`outputs/event_cluster_review.csv`) against five single-event checks:

| Check (topic-like if…) | Threshold | Clusters failing |
|---|---|---|
| publication dates span more than | 3 days | 21 |
| mean pairwise e5 cosine (cross-lingual calibrated, §7.2) below | 0.85 | 21 |
| mean pairwise Jaccard of specific anchors (names + numbers) below | 0.10 | 18 |
| more members than | 20 | 16 |
| share of members also in another cluster above | 0.40 | 16 |

**27 of 28 clusters fail at least one check.** The only one that passes all five is EVT_16 (Netflix ban on a
Pakistani drama series in India: 9 included articles, 6 English / 3 Urdu, 2-day span). Cluster sizes reach 72 included
articles and date spans reach 2,347 days. So the clusters were used only as a **candidate pool**: their 515 included
members (526 unique cluster articles minus 11 rejected in cleaning).

### 7.2 Proposed events

Two candidate articles are **linked** only if their publication dates are ≤ 2 days apart **and** either
(≥ 2 shared specific anchors and e5 cosine ≥ 0.84) or (≥ 1 shared anchor and cosine ≥ 0.88). Specific anchors are
gazetteer entities that are not corpus-wide generic names (e.g. Pakistan's main cities, parties and leaders), plus
numbers. Embedding similarity and anchor overlap are separate signals and both are required. Groups are formed by
average-linkage clustering on the 0/1 link matrix (merge while mean link ≥ 0.5), which avoids chaining.

**Cross-lingual calibration.** e5 cosines between an English and an Urdu article are systematically lower than
between two articles in the same language: median 0.7392 for all English–Urdu pairs against 0.7782 for same-language
pairs, and the shift holds across the distribution. With one threshold,
cross-lingual reports of one story were split; e.g. the Karachi building collapse had English–English cosine 0.902 but
English–Urdu 0.79–0.85. The measured gap (**0.039**, computed at run time from all pairs, not tuned) is added to
English–Urdu cosines before the thresholds (`CROSS_LINGUAL_CALIBRATION` in `config.py`; raw cosines are still
reported). When it was introduced (on the earlier cleaning output) it changed proposed events 87 → 85, cross-lingual
16 → 40 and balanced proposals 2 → 15.

| | Result |
|---|---|
| Proposed events | **80** (330 articles; mean 4.12, max 18) |
| Cross-lingual (≥ 1 English and ≥ 1 Urdu) | 37 |
| Meet the balance rule (≥ 2 English and ≥ 2 Urdu) | **15** (126 articles) |
| Cross-lingual but one side short | 22 (80 articles) |
| English only / Urdu only | 17 (53) / 26 (71) |
| Candidates not placed in any proposal | 185 (listed in the review sheet as `different_events` under the most similar proposal) |
| Suggested merges of language-split proposals | 11 (8 would meet the balance rule if merged) |

The 15 balanced proposals include the Pakistani astronaut's space-station mission (7 EN / 11 UR), the Asia Cup Rising
Stars final (4 / 6), the Afghan school blast (5 / 2), ADB's $468m loan (2 / 2), the PTA submarine-cable repair (2 / 2), the
PM's Russia visit (2 / 2) and Israel's approval of a Gaza stabilisation force (2 / 2); the full list is in
`outputs/event_balance_report.md`. Two are broader than one occurrence (PE_004 new-provinces referendum debate, PE_016 PM
speeches) and need a team decision (guidelines §5).

**Split stories.** Some stories were proposed as separate one-language events, most importantly the Karachi Baloch
Colony collapse (PE_009: 6 EN / 1 UR; PE_044: 0 EN / 3 UR). Row-level review cannot join them, so
`data/cleaned/proposed_event_merges.csv` lists pairs of proposals whose union has both languages, whose dates are within
2 days, whose mean calibrated cosine is ≥ 0.84 and whose key anchors share a named entity or ≥ 2 anchors. The team
decides each (`merge` / `keep_separate`); `compute_agreement.py --merges` applies agreed merges before the balance rule.

### 7.3 Review sheet and pair sample

- `data/cleaned/event_review_sheet.csv`: 515 rows (one per proposed event × candidate article) with evidence
  (shared anchors, mean cosine to the event, original clusters). Machine guess `proposed_status`: 153
  `confirmed_same_event` (mean calibrated cosine ≥ 0.88 and ≥ 2 shared key anchors), 177 `uncertain_needs_review`,
  185 `different_events`. `proposed_by = auto_e5_anchors` (automatic; no LLM). `review_priority` = 1 for the 300 rows in
  the 37 proposals that can still meet the balance rule (alone or through a merge), 2 for the other 215.
- `data/cleaned/event_pair_sample.csv`: **150** English–Urdu pairs for Cohen's kappa, stratified: A proposed match 60,
  B same original cluster but different proposal (hard negative) 45, C high similarity but not linked 22, D random 23
  (a stratum's unfilled quota passes to the next; at most 3 pairs per article; 105 English and 107 Urdu articles).
  Median raw cosine: A 0.830, B 0.763, C 0.838, D 0.743, so similarity alone cannot separate A from C.
  Annotators label the **blind copy** `event_pair_sample_blind.csv` (no stratum, proposal or scores).
- `sampling_role` (included rows): `event_candidate` 330 (166 English / 164 Urdu), `control` 76 (articles used only as
  different-event comparisons in the pair sample), `background` 576; empty for the 18 rejected rows.

### 7.4 After review

`compute_agreement.py` reports kappa for both annotation tasks, writes `review_disagreements.csv` for adjudication, and
writes `verified_events.csv` with final IDs `EV_###` only for proposals whose members both annotators (or the
adjudication) confirm and that meet the balance rule; those articles become `event_verified`, the other proposed members
return to `background`.

## 8. Media-group note (Tribune ↔ Daily Express)

The Express Tribune and Daily Express belong to the Express Media Group, so some Urdu articles may be translations of
Tribune articles. For every Tribune article the 3 most similar Express articles were scored (750 pairs,
`data/cleaned/translation_candidates.csv`). A pair is flagged when **all** hold: publication dates ≤ 1 day apart; raw e5
cosine ≥ 0.88; ≥ 2 shared numbers (or, when neither article has 2 numbers, entity Jaccard ≥ 0.5); and each is the
other's best match.

**4 pairs are flagged** and recorded in `possible_translation_of` / `translation_cosine` (both directions):

| Tribune | Daily Express | Cosine | Day gap | Shared numbers | Story |
|---|---|---|---|---|---|
| M0131 | M0414 | 0.937 | 0 | 24, 400, 7.9 | PM and CDF speak to astronaut Zeeshan Ali |
| M0167 | M0450 | 0.888 | 1 | 208, 260, 468 | ADB approves $468m |
| M0631 | M0907 | 0.885 | 1 | 150 (+ entities) | Balochistan heart hospital completed |
| M0684 | M0962 | 0.886 | 0 | 10, 100, 15, 78, 90 | Arthur on Babar Azam |

They are **kept**: each is a separate publication by its outlet, and translation choices are themselves framing
evidence. Analyses that need independent coverage can drop one side using these columns. For a typical Tribune article
the best Express match has cosine 0.813 (median); 6 of 250 reach 0.88 and 2 of those fail the date or number checks.

## 9. Final dataset statistics (before → after)

| | Before | After (included) |
|---|---|---|
| Rows | 1,000 | 982 |
| English / Urdu | 500 / 500 | 483 / 499 |
| Jang articles with a reliable date | 0 | 247 (+ 2 unknown) |
| Rows with missing `publication_date` | 150 | 2 |
| Mean words: Dawn / Tribune / Jang / Express | 520.0 / 470.0 / 1,850.7 / 296.7 | 507.6 / 455.9 / 180.1 / 296.6 |
| Median words: Dawn / Tribune / Jang / Express | 469 / 407 / 1,787.5 / 223.5 | 462 / 394.5 / 148 / 223.5 |
| Jang ÷ Express mean length | 6.24 | 0.61 |
| Mixed-script articles | n/a | 5 (flagged) |
| `sampling_role` | missing | event_candidate 330, control 76, background 576 (rejected: empty) |
| Proposed events (not verified) | 28 keyword clusters | 80 proposals, 15 meeting the balance rule |
| Possible Tribune ↔ Express translations | n/a | 4 pairs (flagged, kept) |
| Headline–body mismatches | not checked | 0 (13 flagged, all read and correct) |
| Event-date candidates | n/a | 47 (68% correct on a full check; unverified) |

## 10. Known limitations

- **Short time slice.** Despite the Sept–Nov window, 856 of the 982 included articles were published 24–30 Nov
  2026 (898 in November, 16 in October, 12 in September, 54 outside the window; see the EDA timeline), so
  cross-lingual event overlap is effectively a one-week sample.
- **Jang bodies come from pages re-fetched on 2026-12-08**, ten days after collection. Pages can be edited;
  the title check (≥ 0.85) catches rewritten headlines (2 cases), but silent body edits cannot be detected.
- **2 Jang dates unrecoverable** (M0254, M0353); `in_window = unknown`.
- **Domain labels for 539 articles come from keyword rules** and 168 are Unassigned. These are heuristic and
  were not hand-checked; use `domain_source` to filter.
- **Entity overlap uses a curated bilingual gazetteer** (`src/cleaning/entities.py`) built from the most frequent
  English entities in this corpus; entities outside it are invisible to the anchor signal.
- `event_date` is empty for every row; 47 unverified candidates (68% correct) are in `event_date_candidate`.
- Two Dawn rows (M0592 "DATA POINTS", M0597 "COMPANY NEWS") are multi-story columns: one row holds several unrelated items.
- 4 cross-outlet wire copies were rejected as duplicates (see §5.4); the choice is reversible from the log.
- Dawn's 250 articles all come from 26–30 Nov 2026 RSS; Tribune's 44 out-of-window items are archive pieces
  that are unlikely to match any current event.
- `scripts/refine_and_link_1000_events.py` still overwrites `data/` when executed; it was not run.
- **Event proposals come only from the 515 members of the original clusters.** The other 467 included articles were
  never proposed; events that the keyword linker missed are not in the review sheet.
- **Cross-lingual calibration is a single global shift** (0.039). It is measured, not tuned, but it assumes the
  language gap is the same for related and unrelated pairs.
- The anchor signal and topic-like checks depend on the curated gazetteer; the 0/1 thresholds (0.84 / 0.88, 2 days,
  2 anchors) were set by inspection of this corpus, not learned. The pair sample's kappa and proposal accuracy will
  show how well they work.
- Only 15 proposals meet the balance rule before review. The number of verified events may be lower after review, which
  limits the event-level framing comparison to a small set of late-November stories.

## 11. How to reproduce

```bash
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
# model weights: embeddings/models/multilingual-e5-base/ (gitignored) or downloaded from the Hugging Face Hub
python -m src.cleaning.run_all --offline --notebook   # cache only; drop --offline to fetch missing pages
python -m pytest -q                                    # 73 tests
```

Key configuration (`src/cleaning/config.py`): window 2026-09-01 – 2026-11-30; RANDOM_SEED 42;
URDU_MIN_ARABIC_SHARE 0.70; ENGLISH_MAX_ARABIC_SHARE 0.05; SNIPPET_MAX_WORDS 120;
SNIPPET_SUMMARY_SIMILARITY 0.85; MIN_BODY_WORDS 40; IQR_MULTIPLIER 1.5; NEAR_DUP_COSINE 0.90; CHAR_NGRAM_RANGE (3, 5);
TITLE_MATCH_MIN 0.85; DATE_CONSISTENCY_MAX_DAYS 1; TRUNCATION_RATIO 1.25; TRUNCATION_MIN_EXTRA_WORDS 25;
EXPRESS_VALIDATION_SAMPLE 30; REFETCH_DELAY_RANGE (1.5, 3.0).
Event review: TOPIC_MAX_DATE_SPAN_DAYS 3; TOPIC_MAX_ARTICLES 20; TOPIC_MIN_MEAN_ENTITY_JACCARD 0.10;
TOPIC_MAX_MULTI_CLUSTER_SHARE 0.40; TOPIC_MIN_MEAN_COSINE 0.85; SUBEVENT_MAX_DAY_GAP 2; SUBEVENT_MIN_SHARED_ANCHORS 2;
SUBEVENT_MIN_COSINE 0.84; SUBEVENT_STRONG_COSINE 0.88; SUBEVENT_LINK_THRESHOLD 0.5; CONFIRM_MIN_COSINE 0.88;
CONFIRM_MIN_ANCHORS 2; BALANCE_MIN_ENGLISH 2; BALANCE_MIN_URDU 2; PAIR_SAMPLE_SIZE 150; CROSS_LINGUAL_CALIBRATION True.
Translation flags: TRANSLATION_MAX_DAY_GAP 1; TRANSLATION_MIN_SHARED_NUMBERS 2; TRANSLATION_MIN_COSINE 0.88;
TRANSLATION_MIN_ENTITY_JACCARD 0.5.
Headline check and dates: HEADLINE_BODY_WORDS 300; HEADLINE_BODY_MAX_RANK 10; EVENT_DATE_LEAD_PARAGRAPHS 3;
EVENT_DATE_MAX_DAYS_BEFORE 14.
Versions: pandas 3.0.3, numpy 2.4.6, scikit-learn 1.9.0, torch 2.15.0+cpu, sentence-transformers 6.3.0,
transformers 5.27.0, model `intfloat/multilingual-e5-base` (input prefix `passage: `).
