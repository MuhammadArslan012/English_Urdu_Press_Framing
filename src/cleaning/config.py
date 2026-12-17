"""
Central configuration for the data-cleaning stage.

Every threshold used by src/cleaning/* lives here so that the values reported
in outputs/data_cleaning_report.md can be traced to one place.
"""

from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CLEAN_DIR = DATA_DIR / "cleaned"
INTERIM_DIR = DATA_DIR / "interim"
RAW_HTML_DIR = DATA_DIR / "raw_html"
OUTPUTS_DIR = ROOT / "outputs"
FIGURES_DIR = OUTPUTS_DIR / "figures"
LOGS_DIR = ROOT / "logs"

MAIN_CSV = DATA_DIR / "main_1000_articles.csv"
BATCH_CSVS = [DATA_DIR / "batch_1_500_articles.csv", DATA_DIR / "batch_2_500_articles.csv"]
CLUSTERS_CSV = DATA_DIR / "main_event_clusters_1000.csv"

CLEANING_VERSION = "v2.0"
RANDOM_SEED = 42

# ── Study window ──────────────────────────────────────────────────────────────
WINDOW_START = "2026-09-01"
WINDOW_END = "2026-11-30"

# ── Designed 16-field schema ──────────────────────────────────────────────────
DESIGNED_SCHEMA = [
    "article_id", "title", "text", "summary", "language", "outlet",
    "publication_date", "event_date", "url", "author", "category",
    "article_type", "collection_method", "collection_status",
    "sampling_role", "event_id",
]

# ── Script detection ──────────────────────────────────────────────────────────
# Share of Arabic-script letters among all *letters* (Arabic + Latin).
URDU_MIN_ARABIC_SHARE = 0.70      # an Urdu article must be at least this Arabic-script
ENGLISH_MAX_ARABIC_SHARE = 0.05   # an English article must be at most this Arabic-script

# ── Snippet detection (Daily Express and others) ──────────────────────────────
SNIPPET_MAX_WORDS = 120             # body below this many words is a snippet suspect
SNIPPET_SUMMARY_SIMILARITY = 0.85   # char-3gram Jaccard between text and RSS summary

# ── Length / relevance ────────────────────────────────────────────────────────
MIN_BODY_WORDS = 40               # below this after cleaning -> rejected (too_short_body); all 11 items at 43-57 words were inspected and are genuine briefs
IQR_MULTIPLIER = 1.5              # per-outlet length_flag fences on log(word_count)

# ── Deduplication ─────────────────────────────────────────────────────────────
NEAR_DUP_COSINE = 0.90            # char 3-5gram TF-IDF cosine, within language
CHAR_NGRAM_RANGE = (3, 5)

# ── Cross-language translation flags (Tribune <-> Daily Express) ─────────────
TRANSLATION_MAX_DAY_GAP = 1         # publication dates at most this many days apart
TRANSLATION_MIN_SHARED_NUMBERS = 2  # distinct shared numbers (>= 2 digits, years excluded)
TRANSLATION_MIN_COSINE = 0.88       # multilingual-e5 cosine (calibrated on the score distribution; see report)
TRANSLATION_MIN_ENTITY_JACCARD = 0.5  # used only when neither article contains 2+ numbers

# ── Urdu normalisation ────────────────────────────────────────────────────────
URDU_STRIP_DIACRITICS = True

# ── Polite re-fetching ────────────────────────────────────────────────────────
REFETCH_DELAY_RANGE = (1.5, 3.0)    # seconds between requests to the same domain
REFETCH_MAX_RETRIES = 3
REFETCH_BACKOFF = 2.0
REFETCH_TIMEOUT = 20
REFETCH_MAX_CONSECUTIVE_FAILURES = 8  # stop an outlet after this many failures in a row
REFETCH_SAMPLE_PER_ENGLISH_OUTLET = 10  # Dawn/Tribune validation sample (plus all "clearly broken")
EXPRESS_VALIDATION_SAMPLE = 30      # unflagged Express articles re-fetched to validate the snippet detector
TRUNCATION_RATIO = 1.25             # refetched body >= ratio * stored words ...
TRUNCATION_MIN_EXTRA_WORDS = 25     # ... and at least this many extra words => stored text was truncated
TITLE_MATCH_MIN = 0.85              # difflib ratio between normalised stored and refetched titles
DATE_CONSISTENCY_MAX_DAYS = 1       # date candidates / stored date must agree within this many days
REFETCH_MIN_BODY_WORDS = 20         # a refetched body shorter than this is treated as extraction failure
COLLECTION_END_DATE = "2026-11-30"  # last collection day; a recovered date after this is inconsistent

# ── Event review (topic-vs-event rules) ───────────────────────────────────────
TOPIC_MAX_DATE_SPAN_DAYS = 3        # a single occurrence rarely spans more
TOPIC_MAX_ARTICLES = 20             # more members than this suggests a topic
TOPIC_MIN_MEAN_ENTITY_JACCARD = 0.10
TOPIC_MAX_MULTI_CLUSTER_SHARE = 0.40
TOPIC_MIN_MEAN_COSINE = 0.85        # mean pairwise e5 cosine below this suggests a topic
SUBEVENT_MAX_DAY_GAP = 2            # two reports of one occurrence are at most this many days apart
SUBEVENT_MIN_SHARED_ANCHORS = 2     # specific anchors (non-generic entities + numbers) shared
SUBEVENT_MIN_COSINE = 0.84          # e5 cosine needed together with >= SUBEVENT_MIN_SHARED_ANCHORS
SUBEVENT_STRONG_COSINE = 0.88       # e5 cosine that suffices with only 1 shared specific anchor
SUBEVENT_LINK_THRESHOLD = 0.5       # average-linkage: merge groups whose mean link >= this
CONFIRM_MIN_COSINE = 0.88           # member->event: proposed 'confirmed_same_event' needs this cosine ...
CONFIRM_MIN_ANCHORS = 2             # ... and this many specific anchors shared with the event core
# English-Urdu e5 cosines are systematically lower than same-language cosines (whole distribution
# shifted down by ~0.04). Event-review thresholds are applied to cosines with this gap added back to
# cross-lingual pairs; the gap is measured at run time (median same-language minus median EN-UR cosine)
# and written to outputs/event_review_summary.json. Set False to use raw cosines everywhere.
CROSS_LINGUAL_CALIBRATION = True
BALANCE_MIN_ENGLISH = 2
BALANCE_MIN_URDU = 2
PAIR_SAMPLE_SIZE = 150

# ── Headline-vs-body check (flag only) ────────────────────────────────────────
HEADLINE_BODY_WORDS = 300           # body words compared with the headline (title excluded)
HEADLINE_BODY_MAX_RANK = 10         # flag if own body is not among the 10 best-matching bodies ...
                                    # ... AND own cosine < 99th pct of mismatched headline-body pairs

# ── Explicit event dates (event_date) ─────────────────────────────────────────
EVENT_DATE_LEAD_PARAGRAPHS = 3      # only the lead states the occurrence date reliably
EVENT_DATE_MAX_DAYS_BEFORE = 14     # accept dates 0..14 days before publication (later = announcements)
