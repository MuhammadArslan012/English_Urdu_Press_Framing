# Implementation plan: the rest of the project

**Project:** English vs Urdu Press Framing (Group 10) · **Written:** 27 Dec 2026 · **Status:** data stage done, annotation in progress

This plan lists everything left between today and the final report, who does it, what "done" means, and in which
order. Read section 1 first: some annotation files must be fixed before the modules can be evaluated.

---

## 0. The course brief, and how far we are

| The brief asks for | Status |
|---|---|
| Collect a time-bounded sample of English and Urdu news, following each website's terms | ✅ 1,000 articles → 982 clean (Sept–Nov 2026). ⚠️ The website-terms check is not documented yet (task 5.1) |
| Group reports about the same event across languages (multilingual event clustering) | 🟡 80 proposed events; human verification in progress → **Module 1** |
| Report **clustering scores** | ☐ **Module 1** |
| Annotate a sample of frames using a written codebook | 🟡 codebook done (`outputs/frame_annotation_guidelines.md`), 280 articles labelled by A and B, adjudication pending |
| LLM-assisted frame detection with human validation, **frame classification F1** | ☐ **Module 2** |
| Quote attribution: whose voices each outlet includes | ☐ **Module 3** |
| Compare emphasized facts | ☐ **Module 4** |
| **Inter-annotator agreement** | 🟡 scripts ready; needs the corrected files (section 1) |
| Validate model findings on a manually reviewed sample before drawing conclusions | ☐ section 6 |
| Stretch goal: how the framing of one topic changes over time | ☐ optional, section 7 |

**Important: no model is trained in this project.** All modules use **existing, pre-trained models**: the
multilingual e5 model we already use, an LLM, and an off-the-shelf multilingual classifier. Human labels are used
to **measure** them (F1, clustering scores), not to train them. We have a few hundred labels; training a model
needs thousands. The one exception is an optional simple baseline (a logistic regression on e5 vectors in Module 2).

---

## 1. Blockers: fix the annotation files first (this week)

The checks on 27 Dec found the following. Nothing can be scored until these are fixed.

| # | Problem | Who | Fix |
|---|---|---|---|
| 1.1 | `annotator_A_labeled.xlsx` (A's **event** workbook) was overwritten with A's **frames** workbook: the two files are byte-for-byte identical, so A's event labels are gone from the current version | A | Upload the event workbook again. The 150 pairs A labelled earlier are still in git history (commit `177436b`) and can be restored |
| 1.2 | A's **event review sheet** (`2_Review`) was never filled: 0 of 300 priority-1 rows | A | Label all 300 priority-1 rows by hand (about 5 h). Without it there is no review-sheet kappa and no verified events |
| 1.3 | B's event workbook was written into the file by a **Python script** (openpyxl), not saved from a spreadsheet app, and all 515 rows are filled (including the optional priority-2 rows) | B | Explain how the labels were produced. If any AI tool or script decided labels, relabel those rows by hand |
| 1.4 | A's frame file has **8 empty rows** in the shared set (rows 3, 8, 11, 14, 17, 20, 77, 78) and no `notes` | A | Fill the 8 rows; add `notes` where unsure |
| 1.5 | The old AI-made frame file `frames_A_main_labelled.xlsx` (annotator = "Claude (AI)") is still in the folder, next to the human file `frames_main_A_labeled.xlsx` | Arslan | Rename it to `frames_main_A_AI_preview.xlsx`. It must never be used as a human label; it can serve as an extra comparison in Module 2 |
| 1.6 | File names are inconsistent (`annotator_B Labeled.xlsx`, `frames_main_A_labeled.xlsx`, spaces in names) | all | From now on: `<task>_<A|B>_labelled.xlsx`, no spaces. Never overwrite the blank templates |

**Rule for everyone:** human labels are chosen by a person, in a spreadsheet app, without AI help. An AI-made label
in the human answer key makes F1 meaningless (it would measure the AI against itself). If you use an AI tool to
*understand* an article, say so in `notes`; never let it choose the label.

### 1.7 Then compute agreement and adjudicate (Arslan, with A and B)

```bash
# events: kappa + adjudication workbook
python -m src.cleaning.compute_agreement --workbook-a data/annotation/events_A_labelled.xlsx --workbook-b data/annotation/events_B_labelled.xlsx
# frames: kappa + adjudication workbook
python -m src.cleaning.frame_workbooks agree --sample main --workbook-a data/annotation/frames_A_labelled.xlsx --workbook-b data/annotation/frames_B_labelled.xlsx
```

A and B meet (about 2 h in total), fill `adjudication.xlsx`, `team_merges.xlsx` and `frames_main_adjudication.xlsx`,
then the same commands are run with `--adjudication` (and `--merges` for events). Outputs:

- `data/cleaned/verified_events.csv`: the **verified events** (IDs `EV_001`, …), the gold standard for Module 1
- `data/cleaned/frame_gold_main.csv`: the **gold frame labels**, the gold standard for Module 2
- `outputs/agreement_report.md`, `outputs/frame_main_agreement.md`: the **inter-annotator agreement** for the report

Current preliminary numbers (not final, because of 1.1–1.4): event pairs kappa A vs B = 0.76; frames kappa A vs B
= 0.47 on 142 shared articles. A frame kappa below 0.60 means the codebook needs clarifying in the adjudication
meeting: write every decision into §5 of the codebook.

**Done when:** both verified files exist, the agreement reports are committed, and every disagreement is resolved.

---

## 2. Module 1: multilingual event clustering and clustering scores

**Goal:** an automatic method that groups English and Urdu reports of the same event, scored against the
human-verified events.

**Code:** `src/event_matching/` · **Owner:** Arslan · **Time:** about 1 week

| Step | Task | Details |
|---|---|---|
| 2.1 | Build evaluation data | From `verified_events.csv` and the labelled pairs: positive pairs = two articles in the same verified event; negative pairs = labelled `different_event(s)`. Split **30% development / 70% test**, stratified by language pair, with a fixed seed (42) |
| 2.2 | Run the clustering on all 982 articles | Reuse the existing signals in `src/cleaning/event_review.py` (e5 cosine + shared anchors + dates within 2 days, cross-lingual calibration) and cluster all articles, not only the candidates |
| 2.3 | Baselines | (a) the 28 original keyword clusters; (b) TF-IDF within language only (no cross-lingual link); (c) e5 cosine only, without anchors and dates. These show what each signal adds |
| 2.4 | Tune on the development split only | Thresholds (cosine, number of anchors, day window) and the clustering method (agglomerative average linkage vs HDBSCAN). Never tune on the test split |
| 2.5 | Score on the test split | **Pairwise precision / recall / F1** (main score), **B-cubed precision / recall / F1**, **adjusted Rand index**, **V-measure**; report English–English, Urdu–Urdu and English–Urdu pairs separately |
| 2.6 | Error analysis | Read 20 false merges and 20 missed links; group them by cause (shared topic, translation, date errors) |

**Outputs:** `outputs/event_clustering_scores.md` (table with all methods), `data/cleaned/event_clusters.csv`
(cluster ID per article), the error analysis. **Done when:** test-split scores for the final method and the 3
baselines are in the report, with tests for the scoring code.

---

## 3. Module 2: LLM-assisted frame detection

**Goal:** label the dominant frame of each article automatically, measure the quality against the human gold labels
(**frame F1**), then compare framing in English vs Urdu on the verified events.

**Code:** `src/frame_analysis/` · **Owner:** Abdulla-amjad · **Time:** about 1.5 weeks

| Step | Task | Details |
|---|---|---|
| 3.1 | Split the gold labels | `frame_gold_main.csv` (280 articles): **development 30%** (to write and fix the prompt) / **test 70%** (scored once at the end). Stratify by language and frame |
| 3.2 | Main method: LLM with the codebook | Prompt = the codebook definitions and test questions (§2, §5 of `outputs/frame_annotation_guidelines.md`) + the article. Output as JSON: `dominant_frame`, `secondary_frame`, a one-sentence reason. Temperature 0. Few-shot examples taken **only** from the development split. Same prompt for English and Urdu articles |
| 3.3 | Baseline 1: off-the-shelf multilingual classifier | Zero-shot NLI model `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` (supports Urdu; runs on CPU). One hypothesis per frame, e.g. "This article is mainly about a conflict between sides." |
| 3.4 | Baseline 2 (optional): simple trained model | Logistic regression on the e5 vectors, trained on the development split only. Shows whether the LLM beats a cheap model |
| 3.5 | Score on the test split | **Macro-F1** (main), per-frame precision / recall / F1, accuracy, confusion matrix; separately for English and Urdu. Frames with fewer than 10 test examples are reported as "too rare to score". Also kappa between the LLM and the gold labels, to compare with the human-human kappa |
| 3.6 | Label all articles of the verified events | With the best method. Store the model name, prompt version and date with every label |
| 3.7 | Framing comparison | Share of each frame per language and per outlet on the **same verified events**; chi-square test of independence; repeat without news-agency articles (a third of the English articles are agency copy) as a robustness check |

**Outputs:** `outputs/frame_detection_scores.md`, `data/cleaned/frame_predictions.csv`, `outputs/framing_comparison.md`
with charts. **Done when:** test-split F1 for the LLM and at least one baseline is reported, and the framing comparison
table exists.

**Decision needed (team):** which LLM. Options: Claude or GPT through an API (needs an API key; a few dollars for
this data), or a free open model (e.g. Aya or Qwen) on Google Colab's free GPU. Decide before 3.2.

---

## 4. Module 3: quote attribution (whose voices each outlet includes)

**Goal:** find the quotes in each article, who said them, and what kind of actor they are; then compare whose voices
English and Urdu outlets include.

**Code:** `src/quote_analysis/` · **Owner:** Ubaidullah-Salman · **Time:** about 1.5 weeks

| Step | Task | Details |
|---|---|---|
| 4.1 | Speaker-type list (codebook) | Write `outputs/quote_annotation_guidelines.md`: what counts as a quote (direct "…" and indirect "X said that…"), and speaker types: government/ministers, opposition parties, military/ISPR, police, judiciary/courts, ordinary citizens/victims/families, experts/analysts, business, religious leaders, foreign officials/international bodies, unnamed sources ("officials said"), other |
| 4.2 | Gold sample (human, no AI) | 60 articles from the verified events (30 English, 30 Urdu), labelled by **someone who did not build the module** (A or B). For each quote: quote text, speaker name, speaker type. 20 of them labelled by both, for agreement |
| 4.3 | Main method: LLM extraction | Prompt with the speaker-type list; output JSON: list of {quote, speaker, speaker_type, direct/indirect} |
| 4.4 | Baseline: rules | English: quotation marks + reporting verbs (said, told, stated, added). Urdu: reporting patterns such as «نے کہا», «کا کہنا تھا کہ», «نے بتایا», «کے مطابق». Speaker = the name before the pattern |
| 4.5 | Score on the gold sample | Quote detection precision / recall / F1; speaker accuracy (correct person); speaker-type accuracy and macro-F1; by language |
| 4.6 | Run on all verified-event articles and compare | Per outlet and language: share of quotes per speaker type; how often official vs non-official voices appear; on the same events. Chi-square test |

**Outputs:** `outputs/quote_attribution_scores.md`, `data/cleaned/quotes.csv` (one row per quote),
`outputs/voices_comparison.md` with charts. **Done when:** gold-sample scores and the voices comparison are in the
report.

---

## 5. Module 4: emphasized facts, plus open items from the data stage

### 5.1 Website terms check (open since the data stage) · Arslan · 1 hour

Read each outlet's `robots.txt` and terms of use, compare with how we collected (RSS feeds, section pages, 1.5–3 s
delays, no paywall or login), and write a short "Terms and ethics" section in `outputs/data_cleaning_report.md`.
Record what each site says, including any place where our collection does not fit.

### 5.2 Emphasized facts · all three, after Modules 2–3 · about 4 days

**Goal:** for the same event, which facts each language reports, and whether the facts agree.

**Code:** `src/fact_analysis/`

| Step | Task | Details |
|---|---|---|
| 5.2.1 | Extract facts per article | Start from what we already have: the numbers and named entities per article (the "anchors"). Add an LLM step that lists the key facts of each article as short statements (e.g. "death toll 16", "building had 6 illegal floors") |
| 5.2.2 | Align facts per verified event | Match facts across articles of the same event (same number and unit, same entity); mark each fact as reported by English only, Urdu only, or both |
| 5.2.3 | Compare | Per event: facts only one language mentions; numbers that disagree (e.g. different death tolls); which fact types each side stresses (casualties, money, blame, official response) |
| 5.2.4 | Manual check | One person checks the aligned facts of 5 events by hand; report the error rate |

**Outputs:** `outputs/fact_comparison.md` with worked examples (the Karachi building collapse is a good showcase).

---

## 6. Validation, analysis and report

| # | Task | Owner | Time |
|---|---|---|---|
| 6.1 | **Manual validation of the findings** (required by the brief): for each main claim (e.g. "Urdu outlets use more human-interest frames"), a person checks 20 of the underlying articles by hand and reports how many support it | A and B | 2 days |
| 6.2 | Final analysis notebook `notebooks/analysis_results.ipynb`: clustering scores, frame F1, quote scores, framing / voices / facts comparisons, with interpretation | Arslan | 3 days |
| 6.3 | Limitations section: one-week concentration of the sample, the proposals-only events of the data stage, agency copy, length differences (English ≈ 2.4× longer), small gold sets | all | 1 day |
| 6.4 | Final report and slides | all | 4 days |
| 6.5 | Reproducibility: one command per module, tests for every scoring function, README updated, `EVALUATION_GUIDE.md` brought up to date | Arslan | 1 day |

## 7. Stretch goal (optional, only if time allows)

**How the framing of one topic changes over time.** 92.4% of our articles fall in 24–30 Nov, so the current data is
thin for this. Option: pick one recurring topic (e.g. petroleum price revisions) and collect extra articles across
Sept–Nov with the existing collector, then label frames with the Module 2 method and plot frame shares per week.

---

## 8. Timeline (suggested)

| Week | Arslan | Abdulla-amjad | Ubaidullah-Salman |
|---|---|---|---|
| 1 (28 Dec – 3 Jan) | fix 1.5; terms check 5.1; scoring code for Module 1 | fix 1.1, 1.2, 1.4 (A's labels) | fix 1.3 (B's labels); quote codebook 4.1 |
| 2 (4 – 10 Jan) | agreement + adjudication meeting 1.7; Module 1 | adjudication meeting; Module 2 prompt on dev split | adjudication meeting; quote gold sample 4.2 (labelled by A or B) |
| 3 (11 – 17 Jan) | Module 1 scores + error analysis | Module 2 baselines + test scores | Module 3 LLM + rules + scores |
| 4 (18 – 24 Jan) | facts 5.2 with the team; analysis notebook | framing comparison 3.7; facts 5.2 | voices comparison 4.6; facts 5.2 |
| 5 (25 – 31 Jan) | validation 6.1, report, slides | validation 6.1, report | validation 6.1, report |

Adjust the weeks to the submission deadline. The order matters more than the dates: **annotation fixes → gold files →
modules → comparisons → validation → report.**

## 9. Ground rules (unchanged from the data stage)

- Never modify the original CSVs in `data/`; new results go to new files.
- Never fabricate numbers, labels or dates; unknown stays empty.
- Never silently drop rows; flag them with a reason.
- Human labels are made by people, without AI. AI output is always labelled as AI output.
- Score methods only on the **test** split, once; tune only on the development split.
- Every scoring function gets a test (`tests/`); run `python -m pytest -q` before pushing.
- Pull before you push (`git pull`), and do not overwrite other people's files or the blank templates.

## 10. Where things are

| What | Where |
|---|---|
| Clean data (982 articles, 46 columns) | `data/cleaned/articles_clean_v2.csv` · columns: `outputs/data_dictionary.md` |
| Proposed events, review sheet, pairs | `data/cleaned/proposed_events.csv`, `event_review_sheet.csv`, `event_pair_sample.csv` |
| Annotation workbooks | `data/annotation/` |
| Event guidelines · frame codebook | `outputs/event_annotation_guidelines.md` · `outputs/frame_annotation_guidelines.md` |
| Agreement scripts | `src/cleaning/compute_agreement.py` (events), `src/cleaning/frame_workbooks.py` (frames) |
| e5 embeddings (982 × 768) | `embeddings/e5/` (not in git; rebuilt by `python -m src.cleaning.run_all --offline`) |
| EDA | `notebooks/eda_cleaned_data.ipynb` |
| Data-stage report | `outputs/data_cleaning_report.md` |
