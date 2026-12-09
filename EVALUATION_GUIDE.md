# Evaluation Guide: English vs Urdu Press Framing

A single map of the project for the evaluations: what the project is, what the data looks like, what was
done in the first 20%, what comes in the next 20%, and which files to show.

> **Status on 9 Dec 2026.** The data stage is complete. Every number below comes from the full pipeline run of
> 9 Dec 2026 (`python -m src.cleaning.run_all --offline --notebook`). The only open step is the team's human event
> review, which is the start of the next 20%.

---

## 1. Project overview

### 1.1 Research question
How do Pakistani **English** newspapers (*Dawn*, *The Express Tribune*) and **Urdu** newspapers
(*Daily Jang*, *Daily Express*) **frame the same specific real-world events**?

### 1.2 Key idea: event-centred comparison
Framing can only be compared fairly when both languages report **the same occurrence**, e.g. "Karachi
Baloch Colony building collapse, 27 Nov 2026". Sharing a topic, person or party is **not** enough.
Everything in the pipeline serves that rule.

### 1.3 Full pipeline (whole semester)

| Stage | Share | Status |
|---|---|---|
| 1. Data collection, cleaning, EDA, event-verification support | first 20% | ✅ done |
| 2. Human event verification + multilingual event clustering | next 20% | 85 proposals ready (15 balanced); review not started |
| 3. Frame detection (LLM-assisted, human-validated) | later | not started |
| 4. Quote attribution and fact comparison | later | not started |
| 5. Analysis, dashboard, report | final | not started |

### 1.4 Outlets

| Outlet | Language | Media group | Collection method |
|---|---|---|---|
| Dawn | English | Dawn Group | RSS `<content:encoded>` (full text inside the feed) |
| The Express Tribune | English | **Express Media Group** | RSS discovery + page scraping |
| Daily Jang | Urdu | Jang Group | section archive scraping (with a custom TLS adapter) |
| Daily Express | Urdu | **Express Media Group** | RSS discovery + page scraping |

Tribune and Daily Express belong to the same group, so some cross-language pairs may be translations
of each other. They are **flagged, not deleted**: 4 pairs.

---

## 2. Data distribution

### 2.1 Raw collection (before cleaning)

| | Dawn | Tribune | Jang | Express | Total |
|---|---|---|---|---|---|
| Articles | 250 | 250 | 250 | 250 | **1,000** |
| Language | English | English | Urdu | Urdu | 500 EN / 500 UR |
| Mean words | 520.0 | 470.0 | **1,850.7** | 296.7 | |
| Median words | 469 | 407 | 1,787.5 | 223.5 | |
| Missing / unreliable dates | 0 | 0 | **250** | 0 | |
| Outside Sept–Nov 2026 | 0 | 44 | 0 | 10 | 54 |

- Two batches of 500 (125 per outlet each) make up the 1,000; each batch row matches a main row by URL,
  but **only 76 of 1,000 batch IDs equal the main ID**, so always join on `url`.
- The original 28 "event clusters" link 526 articles through 789 assignments.

### 2.2 Final cleaned dataset

| Outlet | Language | Before | Rejected | **Final** | Mean words | Median words |
|---|---|---|---|---|---|---|
| Dawn | English | 250 | 17 | **233** | 507.6 | 462 |
| The Express Tribune | English | 250 | 0 | **250** | 466.0 | 402.5 |
| Jang | Urdu | 250 | 1 | **249** | 180.2 | 148 |
| Daily Express | Urdu | 250 | 0 | **250** | 296.7 | 223.5 |
| **Total** | | 1,000 | 18 | **982** | | |

**Language:** 483 English, 499 Urdu.

**Time:** 898 articles in November 2026, 16 in October, 12 in September, 54 outside the window (kept,
flagged). 856 of 982 fall in 24–30 Nov 2026, so the corpus is effectively one week.

**Domains** (fixed 10-category taxonomy, final rows):

| Domain | Dawn | Tribune | Jang | Express | English | Urdu |
|---|---|---|---|---|---|---|
| Business & Economy | 44 | 41 | 37 | 42 | 85 | 79 |
| Politics & Government | 43 | 27 | 38 | 29 | 70 | 67 |
| Sports | 29 | 53 | 8 | 47 | 82 | 55 |
| Courts & Crime | 22 | 16 | 45 | 33 | 38 | 78 |
| Science & Technology | 6 | 24 | 16 | 26 | 30 | 42 |
| Health & Education | 16 | 20 | 12 | 12 | 36 | 24 |
| Defence & Security | 13 | 17 | 18 | 7 | 30 | 25 |
| Entertainment & Culture | 3 | 2 | 11 | 14 | 5 | 25 |
| Environment & Disaster | 7 | 7 | 10 | 2 | 14 | 12 |
| Diplomacy & Foreign Affairs | 3 | 4 | 6 | 6 | 7 | 12 |
| Unassigned | 47 | 39 | 48 | 32 | 86 | 80 |

Talking point: Urdu papers carry about twice as much Courts & Crime (78 vs 38) and five times as much
Entertainment (25 vs 5) as the English papers, while English carries more Sports (82 vs 55).
Domain labels for 541 articles come from keyword rules and 166 are Unassigned, so treat this as indicative.

---

## 3. First 20% (data stage): what to explain

### 3.1 What we built (one sentence)
A bilingual, 4-outlet corpus of 1,000 articles, cleaned to 982, with every fix documented, every rejection
logged, and a review package so that humans, not a model, decide which articles report the same event.

### 3.2 Collection
- Four outlet-specific collectors in `src/data_collection/` (RSS for Dawn, Tribune and Express; archive
  scraping for Jang). Jang's server needed a custom `ResilientTLSAdapter`
  (legacy TLS settings) to connect at all.
- Batches orchestrated by `scripts/batch_orchestrator.py`.

### 3.3 Audit: problems found before cleaning
Run first by `src/cleaning/audit.py` → `outputs/audit_before.md`. The problems to highlight:

1. **All 250 Jang dates were unusable.** 150 were empty, and the other 100 were all the same minute
   (28 Nov 2026, 13:01 UTC): the scraper had saved the *collection time* as the publication date.
2. **Jang texts were ~90% junk.** A "latest news" ticker and related-story cards were glued onto every
   article: 1,851 words on average against a real body of ~180.
3. **Suspected Express "snippets" were not real.** We tested it: 0 of 30 random articles were truncated.
   Express articles are genuinely short.
4. **Tribune widgets:** a `COMMENTS` widget at the end of 214+ articles.
5. **Dawn split links:** link text broken into separate paragraphs ("Murad Ali Shah ¶ said ¶ …").
6. **Dawn duplicates:** the same story under a web URL and a print-edition URL.
7. **The 28 "event clusters" were topics, not events.** They were built by keyword matching on generic words,
   so some clusters span up to 2,347 days, and 179 articles sat in several clusters at once.
8. **Schema:** the designed field `sampling_role` was missing (15 of 16 fields).

### 3.4 Targeted collection fixes (no new bulk scraping)
`src/cleaning/refetch.py`; polite: 1.5–3 s between requests, retries, HTML cached, 0 blocks.

- **Jang:** all 250 pages re-fetched. Dates recovered from the visible Urdu date on the page
  ("30 نومبر ، 2026"): **248 recovered, 2 unrecoverable** (headline rewritten / page emptied).
  Check: none of the 100 articles collected on 28 Nov got a date after 28 Nov.
- **Jang body** re-extracted from the real article container (`div.detail_view_content`), accepted only if
  the page title matched the stored title and the date was consistent (248 accepted).
- **Express:** 18 short articles plus 30 random ones re-fetched → 0 truncated → hypothesis rejected, stop.
- **Dawn / Tribune:** 36 checked → 1 Tribune URL now shows a different story (stored text kept).

### 3.5 Cleaning: how and why
All code in `src/cleaning/`, all thresholds in `src/cleaning/config.py`. **The original `text` column is
never changed**; the cleaned text is in a new column, `text_clean`.

| Step | What it does | Result |
|---|---|---|
| Boilerplate removal (`boilerplate.py`) | outlet-specific rules found by inspecting real examples | Jang 90.3% of words removed; 239 Tribune widgets; 742 Dawn links re-joined; 160 Dawn print lines |
| Rule validation | stored-text Jang rules compared with fresh page bodies | median similarity 1.0 (249 articles) |
| Normalisation (`normalize.py`) | Unicode NFC, zero-width removal; Urdu: ي→ی, ك→ک, ه→ہ, remove tatweel and diacritics, keep "۔" | in `text_clean` only |
| Language check (`language.py`) | share of Urdu-script letters per article | 995 ok; 5 "mixed script" (embedded tweets), kept |
| Non-article check | prayer timings, timetables, ads, headline-only, < 40 words | 0 rejected (11 short items were all real news) |
| Deduplication (`dedup.py`) | exact (MD5) + near (character n-gram TF-IDF, cosine ≥ 0.90), within language | 18 rejected (2 exact, 16 near) |
| Dates | ISO dates in Pakistan time; `in_window` flag | 54 out of window kept and flagged; `event_date` left empty |
| Taxonomy (`taxonomy.py`) | 34 outlet labels → 10 fixed categories | 275 by label, 541 by keyword rules, 166 Unassigned |
| Length flags | per-outlet IQR outliers | e.g. Dawn: 6 too short, 1 too long |
| Translation flags | Tribune ↔ Express likely translations (date ≤ 1 day, cosine ≥ 0.88, shared numbers, mutual best match) | 4 pairs flagged, kept |

**Key result to say out loud:** the "Jang is 6× longer than Express" gap was a scraping artefact.
After cleaning, Jang ÷ Express mean length went from **6.24 to 0.61**.

### 3.6 Data quality rules we followed
- No row silently dropped: all 1,000 rows stay in the cleaned file; the 18 rejected ones are marked
  `collection_status = rejected`, and their reasons are in `rejected_articles.csv`.
- No numbers or labels made up: unrecoverable dates are left empty, with the reason in `date_raw`.
- No final event IDs assigned by code: only proposals, for humans to confirm.

### 3.7 Event verification support
- Each original cluster is scored on date span, size, shared entities and numbers, embedding similarity,
  and multi-cluster members, then flagged "topic-like" by configurable rules: **27 of 28 are topic-like**
  (only EVT_16, the Netflix drama ban, passes all checks).
- Their 515 included members are re-grouped into **proposed events** only when the publication dates are ≤ 2 days
  apart AND they share specific entities or numbers AND their multilingual embedding similarity is high: two
  separate signals, neither used alone.
- **Finding:** English–Urdu similarities are systematically ~0.04 lower than same-language ones (median 0.740 vs
  0.778), which split cross-language reports of one story. The measured gap (0.0388) is added to English–Urdu
  pairs before thresholds. Effect: cross-lingual proposals 16 → 40, balanced proposals 2 → 15.
- Result: **85 proposed events** (334 articles), **15 meet the balance rule** (≥ 2 English and ≥ 2 Urdu), 25 more are
  cross-lingual but one side short, 45 are single-language. 10 merge suggestions flag stories split by language
  (e.g. Karachi collapse: English PE_010 + Urdu PE_044); 8 would meet the rule if the team merges them.
- Outputs: `event_review_sheet.csv` (515 rows; 288 marked priority 1), `event_pair_sample.csv` (150 English–Urdu
  pairs in 4 strata, plus a blind copy for the annotators → Cohen's kappa), `proposed_event_merges.csv`,
  `outputs/event_balance_report.md`.

### 3.8 EDA: was it done, and where?
**Yes, in two notebooks:**

| Notebook | Data | Status | What it shows |
|---|---|---|---|
| `notebooks/01_eda_initial.ipynb` | raw collection | ✅ done, runs top to bottom | how the files relate (join on URL), missing values, outlet × language × method, categories, time coverage, length (exposed the Jang anomaly), event-cluster balance, text-quality issues, preprocessing checklist |
| `notebooks/02_eda_cleaned.ipynb` | cleaned data | ✅ done, runs top to bottom (generated by `scripts/build_eda_notebook.py`) | before/after table, articles per outlet, length before vs after (log box plots), daily timeline, missing-value heatmap, domains by language, event sizes, English vs Urdu per event, outlets per event, English → Urdu reporting lag, duplicates and translations, top keywords per outlet, collection funnel |

Figures are saved to `outputs/figures/` (12 PNGs, created by notebook 02).

### 3.9 Suggested 10-minute walkthrough for the first evaluation

| Min | Show | Say |
|---|---|---|
| 0–1 | this file §1 | research question; why "same event" matters |
| 1–3 | `outputs/audit_before.md` | the 3 big problems: Jang dates, Jang ticker, topic clusters |
| 3–5 | `outputs/cleaning_examples.md` | one Jang before/after, one Tribune, one Dawn |
| 5–7 | `outputs/data_cleaning_report.md` §4–6 | date recovery table, Express validation, rejection table |
| 7–9 | `notebooks/02_eda_cleaned.ipynb` | length before/after, timeline, domains by language |
| 9–10 | `data/cleaned/event_review_sheet.csv` | proposals awaiting human review → that is the next 20% |

### 3.10 Likely evaluator questions

- **"Why not just trust the 28 clusters?"** Keyword matching on generic words: one cluster spans
  2,347 days, 179 articles were in several clusters, and 27 of 28 fail our single-event checks. They are topics.
- **"Did you delete out-of-window or translated articles?"** No: flagged, kept, and counted.
- **"How do you know the Jang cleaning is right?"** It was compared with freshly re-fetched pages:
  median similarity 1.0 over 249 articles.
- **"Why lower the minimum length from 60 to 40 words?"** All 11 articles between 43 and 57 words were
  read and are real news briefs.
- **"Could the model have hallucinated events?"** No LLM is involved, and the code only proposes. Every proposal
  carries its evidence (shared entities, numbers, dates, similarity), and humans decide; agreement is measured with
  Cohen's kappa.
- **"Isn't adding 0.0388 to the cosine a fudge?"** It is measured from all pairs at run time (median same-language
  minus median English–Urdu similarity), not tuned to get more events, and it can be switched off in `config.py`.
- **"Why is the corpus mostly one week?"** That is how the collection ran (RSS feeds expose recent items).
  It is stated as a limitation; the 54 older articles are flagged.
- **"Is the domain distribution reliable?"** Partly: 275 labels come from the outlets, 541 from keyword
  rules, and 166 are Unassigned; the `domain_source` column says which.

---

## 4. Next 20%: what to explain (plan)

> This is a plan built on the outputs above. Adjust it to your course's milestone definition.

### 4.1 Goal
Turn the proposed events into a **human-verified, balanced set of cross-lingual events**, and show that an
automatic multilingual event-clustering method can recover them.

### 4.2 Steps
1. **Human event review.** Two team members first label their own copies of `event_pair_sample_blind.csv`
   (`same_event` / `different_event`), then of `event_review_sheet.csv` (`confirmed_same_event` /
   `uncertain_needs_review` / `different_events`), independently, following `outputs/event_annotation_guidelines.md`.
2. **Agreement.** `python -m src.cleaning.compute_agreement --sheet-a review_A.csv --sheet-b review_B.csv --pairs-blind-1 pairs_A.csv --pairs-blind-2 pairs_B.csv`
   → Cohen's kappa (report it; above 0.6 is usually considered substantial) and a disagreement list to adjudicate.
3. **Verified events.** After adjudication and the team's merge decisions, re-run with
   `--merges data/cleaned/proposed_event_merges.csv` → `data/cleaned/verified_events.csv` with final IDs
   `EV_001…`, kept only if each event has ≥ 2 English and ≥ 2 Urdu agreed articles. `sampling_role` becomes
   `event_verified` for confirmed members.
4. **Multilingual event clustering.** Cluster all 982 articles with the cached multilingual-e5 embeddings
   (e.g. agglomerative / HDBSCAN plus a date constraint) and evaluate against the verified events
   (precision / recall / B-cubed F1), using `background` articles as the open-world distractors.
5. **Frame-detection setup.** Draft the frame codebook (e.g. conflict, economic consequences, human
   interest, responsibility, morality), and pilot-annotate a few verified events in both languages.

### 4.3 What to show in the second evaluation
Kappa values, number of verified events and their English/Urdu balance, the clustering scores against
human labels, the frame codebook, and 2–3 worked examples of the same event in English vs Urdu.

---

## 5. Important files and where they are

### 5.1 Data

| File | What it is |
|---|---|
| `data/main_1000_articles.csv` | original 1,000-article corpus (**never modified**) |
| `data/batch_1_500_articles.csv`, `data/batch_2_500_articles.csv` | original batches (IDs differ from main: join on `url`) |
| `data/main_event_clusters_1000.csv` | original 28 keyword clusters (topics, not events) |
| `data/cleaned/articles_clean_v2.csv` (+ `.parquet`) | **final cleaned dataset**: all 1,000 rows, 41 columns, UTF-8 with BOM |
| `data/cleaned/rejected_articles.csv` | every rejected article with stage, reason and details |
| `data/cleaned/event_review_sheet.csv` | 515 proposal rows for the team to label (288 priority 1) |
| `data/cleaned/event_pair_sample.csv` / `event_pair_sample_blind.csv` | 150 English–Urdu pairs for the two annotators (kappa); the blind copy is what they label |
| `data/cleaned/proposed_events.csv` | one row per proposed event (85) |
| `data/cleaned/proposed_event_merges.csv` | 10 suggested merges of language-split proposals (team decides) |
| `data/cleaned/translation_candidates.csv` | Tribune ↔ Express similarity evidence (4 flagged) |

### 5.2 Reports and documentation

| File | What it is |
|---|---|
| `EVALUATION_GUIDE.md` | this file |
| `outputs/data_cleaning_report.md` | **main report** of the data stage |
| `outputs/audit_before.md` | automated audit before cleaning |
| `outputs/audit_after.md` | the same audit after cleaning |
| `outputs/cleaning_examples.md` | before/after examples per outlet (regenerated in the final run) |
| `outputs/data_dictionary.md` | every column: type, meaning, allowed values, source |
| `outputs/event_annotation_guidelines.md` | how to judge "same event", with real examples, step by step |
| `outputs/event_balance_report.md` | which proposals meet / can meet the ≥ 2 EN, ≥ 2 UR rule |
| `outputs/refetch_summary.json` | re-fetch results per outlet |
| `outputs/main_collection_report.md` | original collection report (contains the 787 vs 789 typo) |
| `README.md`, `CHANGELOG.md` | how to run; what changed in this phase |

### 5.3 Notebooks and figures

| File | What it is |
|---|---|
| `notebooks/01_eda_initial.ipynb` | EDA of the raw data ✅ |
| `notebooks/02_eda_cleaned.ipynb` | EDA of the cleaned data ✅ |
| `outputs/figures/*.png` | 12 EDA figures ✅ |

### 5.4 Code

| File | What it is |
|---|---|
| `src/data_collection/` | original scrapers (`pipeline.py` has the `ResilientTLSAdapter`) |
| `src/cleaning/run_all.py` | **one command for the whole stage** |
| `src/cleaning/config.py` | every threshold in one place |
| `src/cleaning/audit.py` | Phase 0 audit |
| `src/cleaning/refetch.py`, `dates.py` | Phase 1 re-fetch and date recovery (Urdu dates) |
| `src/cleaning/boilerplate.py`, `normalize.py`, `language.py`, `dedup.py`, `taxonomy.py`, `entities.py`, `embed.py`, `schema.py`, `clean.py` | Phase 2 cleaning |
| `src/cleaning/event_review.py` | Phase 3 event proposals |
| `src/cleaning/compute_agreement.py` | kappa and verified events after human review |
| `scripts/batch_orchestrator.py` | original batch collection |
| `scripts/refine_and_link_1000_events.py` | original keyword linker (**do not run: it overwrites `data/`**) |
| `scripts/build_eda_notebook.py` | builds notebook 02 |
| `tests/` | 52 unit tests (`python -m pytest -q`) |

### 5.5 Commands to demo

```bash
python -m pytest -q                                  # 52 tests pass
python -m src.cleaning.run_all --offline --notebook  # re-runs the whole data stage + notebook from cache (~15 min first time)
```

---

## 6. Honest limitations (say these before you are asked)

- The corpus is mostly one week (24–30 Nov 2026: 856 of 982 articles).
- Jang bodies come from pages re-fetched on 8 Dec 2026; silent edits after collection cannot be detected
  (rewritten headlines were caught: 2 cases).
- 2 Jang dates could not be recovered.
- 541 domain labels come from keyword rules and 166 are Unassigned.
- Cross-language entity matching uses a hand-built bilingual list of frequent names and places.
- `event_date` is not extracted yet.
- 4 wire stories that two outlets both published were removed as duplicates (reversible from the log).
- Event proposals come only from the 515 members of the original keyword clusters; the other 467 articles were never
  proposed.
- Only 15 proposals are balanced before review; after review there may be fewer verified events, so the event-level
  comparison will rest on a small set of late-November stories.
