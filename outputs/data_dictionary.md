# Data dictionary: `data/cleaned/articles_clean_v2.csv`

Generated from `src/cleaning/schema.py` (cleaning version v2.0). The first 16 columns are the designed schema; the rest were added in the cleaning phase. The same columns are in `articles_clean_v2.parquet`.

Rows: every one of the 1,000 original articles is present. Rows with `collection_status = rejected` are excluded from analysis; their reasons are in `data/cleaned/rejected_articles.csv`.

| # | column | type | description | allowed values | source |
|---|---|---|---|---|---|
| 1 | `article_id` | str | Persistent article ID from data/main_1000_articles.csv. NOTE: batch files use different IDs for the same URL; always join on `url`. | M0001–M1000 | original |
| 2 | `title` | str | Headline in original script (NFC). | free text | original |
| 3 | `text` | str | Original stored body, byte-for-byte as collected (never modified). | free text | original |
| 4 | `summary` | str | Lead/summary with HTML stripped. Dawn's stored summary was the full body, and Jang had none; in both cases the first paragraph of text_clean is used (see summary_source). | free text or empty | derived (cleaning) |
| 5 | `language` | str | Language of the outlet. | English | Urdu | original |
| 6 | `outlet` | str | Newspaper. | Dawn | The Express Tribune | Jang | Daily Express | original |
| 7 | `publication_date` | str (YYYY-MM-DD) | Publication date in Pakistan time (Asia/Karachi). Jang: recovered from the article page (see date_source); others: RSS timestamp converted from UTC. Empty when unrecoverable. | ISO date or empty | derived (refetch / original) |
| 8 | `event_date` | str (YYYY-MM-DD) | Date of the reported occurrence. Left EMPTY: it is filled only from a date the text states explicitly AND that a human has confirmed. Automatic candidates are in event_date_candidate. | empty (until confirmed) | human review |
| 9 | `url` | str | Canonical article URL. | URL | original |
| 10 | `author` | str | Byline as stored; the placeholder e-mail 'none@none.com' is removed (e.g. 'none@none.com (AFP)' -> 'AFP'). | free text or empty | original (light cleanup) |
| 11 | `category` | str | Outlet section label as stored (same as domain_original). | free text | original |
| 12 | `article_type` | str | Original value ('News Report') unless: 'snippet' (body could not be confirmed complete) or 'opinion' (category Opinion/Editorial/بلاگ). | News Report | opinion | snippet | derived (cleaning) |
| 13 | `collection_method` | str | Collection channel as stored. | rss_content_encoded | rss_dom_scrape | archive_dom_scrape | rss_with_dom_fallback | original |
| 14 | `collection_status` | str | complete = usable full body; partial = body could not be confirmed complete (is_snippet); rejected = excluded, reason in data/cleaned/rejected_articles.csv. | complete | partial | rejected | derived (cleaning) |
| 15 | `sampling_role` | str | event_candidate = member of a proposed (not yet human-verified) event, single- or cross-lingual; background = not linked to any proposed event; control = selected as a different-event comparison (negative) in event_pair_sample.csv; event_verified = confirmed member after human review (set only by compute_agreement.py). Empty for rejected rows. | event_candidate | background | control | event_verified | empty | derived (event_review / compute_agreement) |
| 16 | `event_id` | str | FINAL verified event ID. Empty until the team's review is processed by compute_agreement.py; never assigned automatically. | EV_### or empty | human verification |
| 17 | `text_clean` | str | Cleaned body: boilerplate removed (src/cleaning/boilerplate.py) and normalised (src/cleaning/normalize.py). Paragraphs separated by a blank line. | free text | derived (cleaning) |
| 18 | `text_source` | str | Which body text_clean was built from. | refetched | stored_cleaned | derived (cleaning) |
| 19 | `summary_source` | str | Where `summary` came from. | rss_summary_html_stripped | first_paragraph_of_text_clean | derived (cleaning) |
| 20 | `text_refetched` | str | Body extracted from the page re-fetched in Phase 1 (empty if not re-fetched / failed). | free text or empty | refetch |
| 21 | `refetch_status` | str | Outcome of the Phase-1 re-fetch for this article. | not_refetched | accepted | title_mismatch | date_inconsistent | fetch_failed | no_body | not_needed | refetch |
| 22 | `words_removed_vs_stored` | int | word count of `text` minus word count of text_clean (evidence of boilerplate/ticker contamination). | >= 0 (can be negative if refetched body is longer) | derived |
| 23 | `word_count` | int | Whitespace tokens in text_clean. | >= 0 | derived |
| 24 | `char_count` | int | Characters in text_clean. | >= 0 | derived |
| 25 | `length_flag` | str | Per-outlet IQR fences on log(word_count) of included rows (multiplier 1.5). | normal | too_short | too_long | empty for rejected | derived |
| 26 | `date_source` | str | Where publication_date came from. | meta | json_ld | visible | url | image_path | rss_pubdate | unrecoverable | derived (refetch) |
| 27 | `date_raw` | str | The raw date string exactly as found at date_source. | free text | derived (refetch) |
| 28 | `publication_date_original` | str | publication_date as stored in the original CSV (for Jang this was the collection timestamp, not a publication date). | ISO timestamp or empty | original |
| 29 | `event_date_candidate` | str (YYYY-MM-DD) | UNVERIFIED candidate event date: the first explicit day+month in the lead (first 3 paragraphs) that is 0–14 days before publication; year from the publication date when not written. Weekday-only and relative dates are not used. A full manual check of all 47 hits found 32 (68%) to be the date of the article's main occurrence; the other 15 are background dates (e.g. when a fault was first reported rather than fixed). Confirm before use. | ISO date or empty | derived (dates.event_date_from_text) |
| 30 | `event_date_candidate_raw` | str | The date phrase exactly as written (e.g. 'Nov 26', '22 نومبر'). | free text or empty | derived |
| 31 | `in_window` | str | Whether publication_date falls in 2026-09-01 – 2026-11-30. | True | False | unknown | derived |
| 32 | `is_snippet` | bool | Body is a suspected RSS snippet/truncated text that could not be replaced by a confirmed full body. | True | False | derived |
| 33 | `script_status` | str | Script check of text_clean vs language. | ok | mixed_script | wrong_language | no_letters | derived |
| 34 | `arabic_script_share` | float | Arabic-script letters / (Arabic + Latin letters) in text_clean. | 0–1 | derived |
| 35 | `headline_body_cosine` | float | multilingual-e5 cosine between the headline ('query: ') and the body without the headline ('passage: ', first 300 words). | about 0.6–0.95 or empty | derived (headline_check.py) |
| 36 | `headline_body_rank` | int | Rank of the article's own body among all same-language bodies by similarity to its headline (1 = own body is the best match). | >= 1 or empty | derived (headline_check.py) |
| 37 | `headline_body_flag` | bool | True when the own body ranks outside the top 10 AND its cosine is below the 99th percentile of mismatched headline-body pairs: a possible headline/body mismatch for a human to check. Never used to reject. | True | False | empty for rejected | derived (headline_check.py) |
| 38 | `possible_translation_of` | str | For Tribune/Daily Express: article_id of the likely translated counterpart in the other language (flag only, nothing is removed). | article_id or empty | derived (dedup.py) |
| 39 | `translation_cosine` | float | multilingual-e5 cosine to possible_translation_of. | 0–1 or empty | derived |
| 40 | `duplicate_of` | str | For rejected duplicates: the article_id of the copy that was kept. | article_id or empty | derived (dedup.py) |
| 41 | `domain_original` | str | Original outlet category label. | free text | original |
| 42 | `domain_category` | str | Fixed taxonomy category. | Politics & Government | Diplomacy & Foreign Affairs | Defence & Security | Courts & Crime | Business & Economy | Science & Technology | Health & Education | Sports | Entertainment & Culture | Environment & Disaster | Unassigned | derived (taxonomy.py) |
| 43 | `domain_source` | str | How domain_category was obtained. | label_map | keyword_rules | unassigned | derived |
| 44 | `event_id_original` | str | Semicolon-separated topic-cluster IDs from the original keyword linker (EVT_01–EVT_28). Kept for traceability; these are NOT verified events. | EVT_xx[;EVT_yy] or empty | original event_id |
| 45 | `proposed_event_id` | str | Proposed sub-event from event_review.py (pending human verification). | PE_### or empty | derived (event_review.py) |
| 46 | `cleaning_version` | str | Version of this cleaning stage. | v2.0 | config |

## `sampling_role` life-cycle

1. `src/cleaning/event_review.py` sets `event_candidate` for members of proposed events, `control` for articles used only as negatives in `event_pair_sample.csv`, and `background` for everything else.
2. After two annotators fill in the review sheet, `src/cleaning/compute_agreement.py` sets confirmed members to `event_verified` (and assigns the final `event_id`); members the team rejects return to `background`.
