# Gap check: first 20% (data stage)

This file compares **what the task specification required** with **what was delivered**, one requirement at a
time, with the evidence for each. Status: ✅ done · 🟡 partial / deviation (explained) · ❌ missing.

Checked against the detailed task specification for the first 20% (Phases 0–6 plus ground rules).
**Not yet checked against the course problem statement**, which has not been shared yet; add a second pass when it is.

## How a gap check is done

1. List every requirement in the specification as one line.
2. For each line, find **evidence**: a file, a column, a number, a test.
3. Mark it done / partial / missing; for anything not done, decide the fix (or document why not).

## Ground rules

| Requirement | Status | Evidence |
|---|---|---|
| Never modify the original CSVs in `data/` | ✅ | `git diff 1af0bc4 -- data/*.csv` is empty |
| Keep `text` untouched; cleaned text in `text_clean` | ✅ | `articles_clean_v2.csv` columns `text`, `text_clean` |
| Preserve original Urdu; normalisation only in derived columns | ✅ | `src/cleaning/normalize.py` applied only to `text_clean` |
| Never fabricate numbers / dates / labels | ✅ | unrecoverable dates left empty with the reason in `date_raw`; docs regenerated from run outputs |
| Never silently drop rows; rejection log with 7 columns | ✅ | `data/cleaned/rejected_articles.csv` (article_id, url, outlet, language, rejection_stage, rejection_reason, details); all 1,000 rows kept in `articles_clean_v2` |
| Event IDs: only proposals, no final IDs | ✅ | `event_id` empty; `proposed_event_id` + review sheet; `compute_agreement.py` assigns `EV_###` only after human review |
| Polite re-fetching (1.5–3 s, retries, cache, stop if blocked, ResilientTLSAdapter for Jang) | ✅ | `src/cleaning/refetch.py`, `config.py`; `logs/refetch.log`; 334 requests, 0 blocks |
| All thresholds in one config, reported in docs | ✅ | `src/cleaning/config.py`; report §11 |
| One entry point, seeds, requirements | ✅ | `python -m src.cleaning.run_all`; `RANDOM_SEED = 42`; `requirements.txt` |
| New branch, commit after each phase | ✅ | branch `data-cleaning-phase`, one commit per phase |
| Ask before deleting files / changing past results | ✅ | deletions only after explicit approval |

## Phase 0: audit

| Requirement | Status | Evidence |
|---|---|---|
| Counts per outlet/language, collection_method | ✅ | `outputs/audit_before.md` |
| Missing values per column per outlet | ✅ | same |
| Date coverage (in / out / missing) | ✅ | same |
| Length stats (mean, median, min, max, p5, p95; words and chars) | ✅ | same |
| Express snippet check | ✅ | same |
| Script share per article | ✅ | `outputs/audit_before_script_per_article.csv` |
| Exact and near duplicates | ✅ | `outputs/audit_before.md` |
| Cluster stats; reproduce 526 / 789 | ✅ | reproduced exactly from the current data (the old report's 787 was a typo) |
| Schema diff vs 16 fields | ✅ | `sampling_role` missing → added |

## Phase 1: collection fixes

| Requirement | Status | Evidence |
|---|---|---|
| Jang dates via meta → JSON-LD → visible (Urdu) → URL → archive listing; `date_source` column | 🟡 | 248/250 recovered (visible Urdu date). Jang pages have no meta / JSON-LD dates; the **archive listing source was not used**, because listings show only current articles (documented in report §4.1). |
| ISO date + raw string; counts per method | ✅ | `publication_date`, `date_raw`, `date_source`; report §4.1 |
| Express snippet detection + re-fetch; mark `snippet` / `partial` if unresolved | ✅ | 18 flagged + 30 validation, 0 truncated; `is_snippet` False for all |
| Dawn / Tribune spot check | ✅ | 36 re-fetched; 1 URL now serves a different story (kept stored text) |
| Re-fetch log + summary table | ✅ | `logs/refetch.log`, `outputs/refetch_summary.json`, report §4 |

## Phase 2: cleaning

| Requirement | Status | Evidence |
|---|---|---|
| Separate modules (boilerplate, normalize, language, dedup, taxonomy, schema) | ✅ | `src/cleaning/` |
| Outlet-specific boilerplate rules from real examples; 3–5 examples per outlet | ✅ | `outputs/cleaning_examples.md` (4 per outlet) |
| Normalisation incl. Urdu letter unification, tatweel, zero-width, optional diacritics, keep "۔" | ✅ | `normalize.py`, tests |
| Script/language check; reject non-articles with reasons | ✅ | 5 mixed-script kept and flagged; 0 non-articles (rules in `language.py`) |
| `word_count`, `char_count`, `length_flag` (per-outlet IQR); re-check the Jang vs Express gap | ✅ | report §5.7; Jang ÷ Express mean length 6.24 → 0.61 |
| Exact + near duplicates within language; keep one, log the rest with kept ID | ✅ | 18 rejected, `duplicate_of` |
| `possible_translation_of` (Tribune ↔ Express), flag only | ✅ | 4 pairs |
| `in_window` (True / False / unknown), keep out-of-window | ✅ | 54 flagged, kept |
| `event_date` empty unless stated explicitly | ✅ (improved) | was empty for all rows; **now** filled only from an explicit day+month in the lead (see "Added after the gap check") |
| Domain taxonomy, `domain_original` | ✅ | 10 categories + Unassigned; `domain_source` |
| Output schema: 16 fields + new columns; collection_status, sampling_role; CSV with BOM + Parquet | ✅ | `articles_clean_v2.csv/.parquet`, `outputs/data_dictionary.md` |
| Unit tests (normalisation, Urdu dates, boilerplate on stored samples, script detection, dedup) | ✅ | `tests/` |

## Phase 3: event verification support

| Requirement | Status | Evidence |
|---|---|---|
| Per-cluster metrics (size, EN/UR, outlets, date span, shared entities/numbers, e5 similarity, multi-membership) | ✅ | `outputs/event_cluster_review.csv` |
| Configurable topic-like rules, explained | ✅ | `config.py` TOPIC_*; report §7.1; 27/28 topic-like |
| Proposed sub-events by date + specific anchors; one-line description | 🟡 | done; descriptions are *representative headline + date range + key anchors*, not hand-written sentences like "Supreme Court verdict on X, 14 Oct 2026" |
| Review sheet with the required columns | ✅ | `data/cleaned/event_review_sheet.csv` |
| `proposed_by = llm_assisted` | 🟡 deviation | set to `auto_e5_anchors`, because **no LLM was used**; writing "llm_assisted" would be inaccurate |
| ~150-pair stratified sample for two annotators | ✅ | 150 pairs + blind copy |
| Balance-rule report | ✅ | `outputs/event_balance_report.md`; 15 of 80 proposals meet it |
| `compute_agreement.py` (kappa → `verified_events.csv`) | ✅ | tested; waits for the team's labels |

## Phase 4: EDA

| Requirement | Status | Evidence |
|---|---|---|
| Rename the initial notebook to `notebooks/01_eda_initial.ipynb` | ✅ → replaced | done, later removed by team decision together with `01b` and `02`; one EDA notebook remains: `notebooks/eda_cleaned_data.ipynb` (its before/after section covers the raw-data findings) |
| All 12 required charts, PNG in `outputs/figures/` | ✅ | 18 figures (`01_missing_values` … `18_funnel`) |
| 1–3 sentence interpretation per plot | 🟡 → ✅ | several were 4–6 sentences; **shortened** in this pass |
| Executes top to bottom with nbconvert | ✅ | re-executed in this pass |

## Phase 5: tidy-up

| Requirement | Status | Evidence |
|---|---|---|
| Move root scripts to `scripts/`, confirm they run/import | ✅ | `batch_orchestrator` imports; `refine_and_link` compiled, never run (it overwrites data) |
| `.gitignore`, `requirements.txt` | ✅ | |
| Don't touch rag/, dashboard/, models/, experiments/ | ✅ | these folders don't exist in the repo |

## Phase 6: documentation

| Requirement | Status | Evidence |
|---|---|---|
| Main report with the 11 required sections | ✅ | `outputs/data_cleaning_report.md` §1–11 |
| Data dictionary (type, description, allowed values, source) | ✅ | `outputs/data_dictionary.md` (generated from `schema.py`) |
| Annotation guidelines with 3 positive + 3 negative real examples (EN and UR), statuses, how to fill | ✅ | `outputs/event_annotation_guidelines.md` (3 positive, 4 negative, 2 hard cases) |
| README (overview, structure, status, how to run) | ✅ | |
| CHANGELOG | ✅ | |

## Gaps found beyond the specification (and what was done)

| Gap | Status | What was done |
|---|---|---|
| No check that each body matches its headline's topic (only the re-fetched title vs the stored title was checked) | ✅ added | `headline_check.py`: e5 headline-vs-body similarity and rank; flags only. Results below. |
| `event_date` never attempted | ✅ added | explicit dates in the lead only; accuracy measured on a sample (below) |
| EDA described data quality but not the research question | ✅ added | notebook 02 Part B: domain shares, byline types, same-event length, distinctive words, headline check, event dates |
| Events were proposed only from the 515 original-cluster articles; the other 467 included articles were never searched | ⏭ next 20% | Step 6 of the next stage (clustering over all 982) |
| Corpus is effectively one week (856 of 982 articles from 24–30 Nov) | documented | limitation; options in the next-stage plan |

## Added after the gap check

| Item | Result |
|---|---|
| Headline-vs-body check | 13 of 982 flagged (12 English, 1 Urdu). All 13 read by hand: **every body is correct**. Flags come from figurative headlines, Dawn multi-story columns ("DATA POINTS", "COMPANY NEWS") and one-angle headlines. Report §5.8. |
| Event-date candidates | 47 of 982 articles state an explicit date in the lead. Full manual check: 32 (68%) are the date of the main occurrence, 15 are background dates. Too unreliable to call "the event date", so they are stored as `event_date_candidate`; `event_date` stays empty until a human confirms. Report §5.9. |
| EDA linked to the research question | Notebook 02 Part B, figures 13–18: Urdu gives proportionally twice the space to Courts & Crime; a third of English articles are agency copy while Urdu outlets credit none; on the same events English articles are longer in 14 of 15 cases (median ratio 2.39). |
| Interpretations 1–3 sentences | all 18 now within the limit |

**Two new problems found by the gap check itself** (it is worth doing because it finds things):

1. **Tribune headline inside the body.** 249 of 250 Tribune bodies started with the headline repeated as a paragraph,
   and 3 old archive pages kept "June 28, 2020 / 1 min read / PHOTO: FILE" lines. This inflated Tribune lengths,
   double-counted headline words and made the headline check meaningless for Tribune. Fixed in `boilerplate.py`.
2. **Embedded-tweet leftovers**, spotted in the distinctive-words chart (Tribune's "most typical" words were `pic`,
   `twitter`, `com`): 62 inline `pic.twitter.com` links, 21 URLs and 60 tweet signatures. Links and signatures removed;
   the tweet text is kept as a real quotation.

**Effect of the fixes on the events:** 85 → 80 proposals, 40 → 37 cross-lingual, still **15** balanced (14 the same
stories as before, with identical or near-identical members; one left, one joined: the Israeli strike that killed
two MSF staff in Gaza). The old snooker proposal had reached 2 Urdu articles only because the astronaut article M0442 was
wrongly attached; after the fix M0442 moved to the astronaut story. Event IDs were renumbered, and every document that
cites a PE number was updated. Everything that does not depend on the text (row counts, rejections, dates,
translations) is unchanged.

**Still open:** the human event review (next stage) and a second gap check against the course problem statement once it is shared.
