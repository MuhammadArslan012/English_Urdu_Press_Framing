# English vs Urdu Press Framing

How do Pakistani English newspapers (**Dawn**, **The Express Tribune**) and Urdu newspapers
(**Daily Jang**, **Daily Express**) frame the *same specific real-world events*?

The full pipeline will cover multilingual event clustering, LLM-assisted frame detection with human
validation, quote attribution and fact comparison. **Current status: the data stage is complete except for the
team's human event review; modelling has not started.**

| Stage | Status |
|---|---|
| Collection (1,000 articles, 250 per outlet) | done (`src/data_collection/`, `scripts/batch_orchestrator.py`) |
| Data cleaning, collection fixes, EDA | done: `outputs/data_cleaning_report.md`, `notebooks/eda_cleaned_data.ipynb` |
| Event verification | 80 proposals ready (15 already balanced); **human review pending**: `outputs/event_annotation_guidelines.md` |
| Frame detection, quote attribution, fact comparison | not started |

**Clean corpus:** 982 included articles (483 English, 499 Urdu); 18 duplicates rejected and logged. Jang dates and
bodies were recovered from the article pages; the original CSVs are unchanged.

## Folder structure

```
data/
  main_1000_articles.csv            original corpus (never modified)
  batch_1_500_articles.csv          original batches (their article_ids differ from main; join on url)
  batch_2_500_articles.csv
  main_event_clusters_1000.csv      original 28 keyword clusters (topics, not verified events)
  cleaned/
    articles_clean_v2.csv / .parquet   all 1,000 rows, 41 columns (rejected rows flagged, not dropped)
    rejected_articles.csv              every exclusion with stage, reason and details
    translation_candidates.csv         Tribune <-> Daily Express similarity evidence (4 flagged pairs)
    proposed_events.csv                80 proposed events (pending human review)
    proposed_event_merges.csv          11 suggested merges of language-split proposals (team decides)
    event_review_sheet.csv             515 rows (proposed event x article) for the team to label
    event_pair_sample.csv              150 English-Urdu pairs for Cohen's kappa (with stratum / proposal)
    event_pair_sample_blind.csv        the same pairs without proposal or scores (source of the workbooks)
  annotation/                       Excel workbooks for the human review (annotators fill these)
    annotator_A.xlsx, annotator_B.xlsx  pairs + review sheet + full article texts, drop-down labels
    team_merges.xlsx                    the 11 merge suggestions, decided together
    frames_main_A.xlsx, frames_main_B.xlsx    frame labelling: 280 articles (rows 1-150 shared + 65 each), outlet hidden
  interim/                          re-fetch results, duplicates (gitignored)
  raw_html/                         HTML cache of re-fetched pages (gitignored)
src/
  data_collection/                  original scraper (feeds, ResilientTLSAdapter, extractors, validator)
  cleaning/                         this stage, see "Cleaning pipeline" below
scripts/
  batch_orchestrator.py             original batch collection
  refine_and_link_1000_events.py    original keyword event linker; WARNING: overwrites data/ if run
  build_eda_notebook.py             generates notebooks/eda_cleaned_data.ipynb (+ eda_interpretations.md)
notebooks/
  eda_cleaned_data.ipynb            EDA of the cleaned corpus (overview, quality, features, EN vs UR, events, checks; 18 figures)
outputs/
  data_cleaning_report.md           main report of this stage
  data_dictionary.md                every column of articles_clean_v2
  event_annotation_guidelines.md    how the team reviews proposed events (step by step)
  event_balance_report.md           which proposals can meet the >= 2 EN / >= 2 UR rule
  event_cluster_review.csv          the 28 original clusters scored as topic vs event
  audit_before.* / audit_after.*    automated audits
  cleaning_examples.md              before/after examples per outlet
  figures/                          EDA figures (PNG)
tests/                              pytest unit tests
embeddings/                         e5 vectors (e5/) and model weights (models/), gitignored
```

## Setup

Python 3.14 (tested on 3.14.6, Windows 11).

```bash
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

The embedding model `intfloat/multilingual-e5-base` (~1.1 GB) is loaded from
`embeddings/models/multilingual-e5-base/` when that folder holds the full weights, otherwise it is downloaded from
the Hugging Face Hub on first use.

## Cleaning pipeline

```bash
python -m src.cleaning.run_all                       # audit -> re-fetch -> clean -> event review -> audit after
python -m src.cleaning.run_all --offline             # same, cached HTML and local model only (no network)
python -m src.cleaning.run_all --offline --notebook  # ... and rebuild + execute notebooks/eda_cleaned_data.ipynb
python -m pytest -q                                  # unit tests
```

All thresholds are in `src/cleaning/config.py`; the values used are listed in the report. Re-fetching is polite
(1.5–3 s per domain, retries with backoff, HTML cached so nothing is fetched twice, an outlet that blocks is stopped
and logged). Outputs are deterministic (fixed seed 42, ties broken by name).

| Module | Role |
|---|---|
| `audit.py` | baseline / post-cleaning audit (`outputs/audit_*.{json,md}`) |
| `refetch.py`, `dates.py` | Phase 1: re-fetch Jang (all), Express snippet suspects + validation sample, English spot checks; date recovery |
| `boilerplate.py`, `normalize.py`, `language.py`, `dedup.py`, `taxonomy.py`, `entities.py`, `embed.py`, `schema.py`, `clean.py` | Phase 2: cleaning |
| `event_review.py` | Phase 3: cluster diagnostics, proposed events, merge suggestions, review sheet, pair sample |
| `annotation_workbooks.py` | builds the Excel workbooks in `data/annotation/` (never overwrites a filled one) |
| `frame_workbooks.py` | frame workbooks (205 event-proposal + 75 random articles), checkpoint and final frame kappa, adjudication, gold labels |
| `compute_agreement.py` | after human review: Cohen's kappa, adjudication workbook, final `verified_events.csv` |

## Remaining work

- `IMPLEMENTATION_PLAN.md`: what is left, who does it, architecture diagram, schedule.
- `MODULES_GUIDE.md`: how to build each module (event clustering, frame detection, quote attribution, facts).

## Human event review (next step)

Follow `outputs/event_annotation_guidelines.md`. In short: annotator A fills `data/annotation/annotator_A.xlsx` and
annotator B fills `data/annotation/annotator_B.xlsx`, independently (Excel or Google Sheets; no code). Then

```bash
python -m src.cleaning.compute_agreement --workbook-a data/annotation/annotator_A.xlsx --workbook-b data/annotation/annotator_B.xlsx
```

reports kappa and writes `data/annotation/adjudication.xlsx` (the disagreements). After the team fills it and
`team_merges.xlsx`, add `--adjudication data/annotation/adjudication.xlsx --merges data/annotation/team_merges.xlsx`;
the command then writes `data/cleaned/verified_events.csv` (final IDs `EV_###`, only events with >= 2 English and
>= 2 Urdu confirmed articles).
