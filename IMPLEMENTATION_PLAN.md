# Implementation plan: everything left to finish the project

**Project:** English vs Urdu Press Framing (Group 10) · **Updated:** 1 Jan 2027 · **Team:** Muhammad Arslan, Abdulla-amjad, Ubaidullah-Salman

This file lists every remaining part of the project, how each one is built, who does it, and what "done" means.
The step-by-step build instructions for each module (inputs, outputs, code, prompts, metrics, tests) are in
**`MODULES_GUIDE.md`**.
It follows the course brief line by line. Read sections 1–3 first.

---

## 1. Where we are

### 1.1 Progress

| Stage | Weight | Done | Status |
|---|---|---|---|
| 1. Data: collection, cleaning, EDA, event proposals | 20% | ~19% | ✅ done; only the website-terms note is missing |
| 2. Events: human verification, event clustering, **clustering scores** | 20% | ~8% | 🟡 80 proposals and B's labels exist; A's event labels missing; clustering not scored |
| 3. Frames: codebook, human annotation, **inter-annotator agreement** | 20% | ~15% | 🟡 codebook done; A and B labelled 280 articles; adjudication pending |
| 4. Models: LLM frame detection (**F1**), quote attribution, emphasized facts | 20% | 0% | ☐ not started |
| 5. Validation, analysis, report, slides | 20% | ~1% | ☐ not started (EDA and docs can be reused) |
| **Total** | 100% | **≈ 43%** | **≈ 57% left** |

These percentages are estimates, weighted by the five stages. The hardest groundwork (data, codebooks, annotation
tools, gold labels) is largely done. What remains is mostly building the three model modules and writing up.

### 1.2 The brief, and what answers each line

| The brief asks for | Answered by | Status |
|---|---|---|
| Time-bounded sample of English and Urdu news, following each website's terms | data stage + §4.1 terms note | 🟡 |
| Group reports about the same event across languages (multilingual event clustering) | **Module 1** (§5) | 🟡 |
| Annotate a sample of frames using a written codebook | `outputs/frame_annotation_guidelines.md` + §4.3 | 🟡 |
| LLM-assisted frame detection with human validation | **Module 2** (§6) | ☐ |
| Quote attribution: whose voices each outlet includes | **Module 3** (§7) | ☐ |
| Compare emphasized facts | **Module 4** (§8) | ☐ |
| Evaluation: clustering scores, frame classification F1, inter-annotator agreement | §4.3, §5.5, §6.5 | ☐ |
| Validate model findings on a manually reviewed sample before drawing conclusions | §9.1 | ☐ |
| Stretch: how the framing of one topic changes over time | §10 (optional) | ☐ |

**No model is trained in this project.** Every module uses existing, pre-trained models (the multilingual e5 model we
already use, an LLM, an off-the-shelf multilingual classifier). Human labels **measure** the models (F1, clustering
scores); they do not train them. A few hundred labels are enough to measure a model, far too few to train one.

---

## 2. Architecture

### 2.1 Pipeline overview

```mermaid
flowchart TD
    subgraph S1["Stage 1 · Data (done)"]
        A1["4 news sites<br/>Dawn · Tribune · Jang · Express"] --> A2["Collection<br/>RSS, section pages, sitemaps<br/>src/data_collection/"]
        A2 --> A3[("1,000 raw articles<br/>data/main_1000_articles.csv")]
        A3 --> A4["Audit + polite re-fetch<br/>src/cleaning/audit.py, refetch.py"]
        A4 --> A5["Cleaning + features<br/>boilerplate, Urdu normalisation,<br/>dedup, translations, topics"]
        A5 --> A6[("982 clean articles, 46 columns<br/>data/cleaned/articles_clean_v2.csv")]
        A6 --> A7["e5 embeddings (982 x 768)<br/>+ bilingual anchors"]
        A7 --> A8[("80 proposed events<br/>review sheet, 150 pairs")]
    end

    subgraph S2["Human annotation (no AI)"]
        H1["Event labels A + B<br/>data/annotation/"] --> H2["Kappa + adjudication<br/>compute_agreement.py"]
        H2 --> H3[("Verified events<br/>verified_events.csv")]
        H4["Frame labels A + B<br/>280 articles"] --> H5["Kappa + adjudication<br/>frame_workbooks.py"]
        H5 --> H6[("Gold frames<br/>frame_gold_main.csv")]
        H7["Quote gold sample<br/>60 articles"] --> H8[("Gold quotes")]
    end

    A8 --> H1
    A6 --> H4

    subgraph S3["Model modules (to build)"]
        M1["Module 1 · Event clustering<br/>e5 + anchors + dates<br/>src/event_matching/"]
        M2["Module 2 · Frame detection<br/>LLM + codebook; NLI baseline<br/>src/frame_analysis/"]
        M3["Module 3 · Quote attribution<br/>LLM + Urdu/English rules<br/>src/quote_analysis/"]
        M4["Module 4 · Emphasized facts<br/>anchors + LLM fact lists<br/>src/fact_analysis/"]
    end

    A7 --> M1
    H3 --> M1
    A6 --> M2
    H6 --> M2
    A6 --> M3
    H8 --> M3
    H3 --> M4
    M3 --> M4

    subgraph S4["Evaluation and results"]
        E1["Clustering scores<br/>pairwise F1, B-cubed, ARI"]
        E2["Frame F1<br/>macro + per frame"]
        E3["Quote scores<br/>detection F1, speaker accuracy"]
        E4["English vs Urdu comparison<br/>frames · voices · facts"]
        E5["Manual validation sample"]
        E6["Report + slides"]
    end

    M1 --> E1
    M2 --> E2
    M3 --> E3
    M2 --> E4
    M3 --> E4
    M4 --> E4
    H3 --> E4
    E4 --> E5 --> E6
    E1 --> E6
    E2 --> E6
    E3 --> E6
```

### 2.2 How the modules connect, in one paragraph

Module 1 decides **which articles report the same event** (checked against the human-verified events). On those
same-event groups, Module 2 labels **how** each article tells the story (its frame), Module 3 finds **who speaks** in
it (quotes and speaker types), and Module 4 finds **which facts** it reports. Because all three comparisons are made
within the same events, English and Urdu coverage can be compared fairly. Every model output is scored against human
gold labels before any conclusion is drawn.

### 2.3 Code layout (new code goes here)

```
src/
  cleaning/          done: collection fixes, cleaning, agreement scripts, annotation workbooks
  event_matching/    Module 1: cluster.py, evaluate.py, run.py
  frame_analysis/    Module 2: prompts.py, llm_frames.py, nli_baseline.py, evaluate.py, compare.py
  quote_analysis/    Module 3: rules_en.py, rules_ur.py, llm_quotes.py, evaluate.py, compare.py
  fact_analysis/     Module 4: extract.py, align.py, compare.py
  common/            llm_client.py (one shared LLM wrapper + response cache), splits.py, stats.py
notebooks/
  eda_cleaned_data.ipynb     done
  analysis_results.ipynb     final results (§9.2)
outputs/                     every score table and comparison as .md + figures
tests/                       one test file per module
```

Each module has a single entry point: `python -m src.<module>.run`.

---

## 3. Shared rules and infrastructure (set up first, day 1)

| Item | How |
|---|---|
| **One LLM wrapper** `src/common/llm_client.py` | one function `ask(prompt, schema) -> dict` using the official `anthropic` Python SDK, **structured outputs** (`output_config.format` with a JSON schema) so every answer is valid JSON, and a **disk cache** (`cache/llm/`, key = hash of model + prompt) so every call is paid for once and the results are reproducible. Current Claude models accept no `temperature` setting, so reproducibility comes from the cache: the stored answers *are* the result. Logs model name, prompt version and date. The codebook part of the prompt is marked for prompt caching; bulk runs can use the Message Batches API (half price) |
| **One split function** `src/common/splits.py` | `dev_test_split(df, strata, test_size=0.7, seed=42)`: every module uses it, so dev/test splits never change |
| **Stats helpers** `src/common/stats.py` | bootstrap 95% confidence intervals for F1 (1,000 resamples), chi-square test with Cramér's V |
| **Decision: which LLM** (needed before Modules 2–4) | Recommended: **Claude Opus 5.6** (`claude-opus-5-6`) through the Anthropic API, one model for frames, quotes and facts, effort `low` (raise to `medium` only if it scores better on the dev split). Estimated cost for about 1,000 requests: roughly US$10–20, less with prompt caching and the Batch API. Fallback if no API access: a free open model with Urdu support (e.g. Aya or Qwen) on Google Colab's free GPU, with weaker Urdu quality to be stated in the report |
| **Human labels are made by people** | AI never chooses a human label. AI output is always stored and named as AI output |
| **Dev/test discipline** | prompts and thresholds are tuned on the **dev** split only; the **test** split is scored once, at the end |
| **Tests** | every scoring function has a unit test with a hand-computed example; `python -m pytest -q` before every push |

---

## 4. Finish the annotation (blocks Modules 1 and 2) · days 1–4

### 4.1 Website terms note · Arslan · 1 hour

Read each outlet's `robots.txt` and terms-of-use page; compare with how we collected (public pages, RSS feeds,
1.5–3 s delay, no login or paywall, 334 re-fetch requests, 0 blocks). Write a "Terms and ethics" section in
`outputs/data_cleaning_report.md` recording what each site says, including any place where our collection does not fit.

### 4.2 Fix the annotation files

| # | Problem (checked 27 Dec) | Who | Fix |
|---|---|---|---|
| a | `annotator_A_labeled.xlsx` is a copy of A's **frames** file; A's **event** labels are missing | Arslan + A | restore A's 150 pair answers from git history (commit `177436b`) into `events_A_labelled.xlsx`; A then labels the 300 priority-1 review rows by hand (≈ 5 h) |
| b | B's event workbook was written by a Python script, not saved from a spreadsheet app | B | confirm how the labels were decided; relabel by hand any rows an AI or script decided |
| c | 8 empty rows in A's frame file (rows 3, 8, 11, 14, 17, 20, 77, 78) | A | fill them |
| d | `frames_A_main_labelled.xlsx` was made by an AI ("Claude (AI)") | Arslan | rename to `frames_main_A_AI_preview.xlsx` (usable only as an extra comparison in Module 2) or delete |
| e | inconsistent names and spaces | Arslan | rename to `events_A_labelled.xlsx`, `events_B_labelled.xlsx`, `frames_A_labelled.xlsx`, `frames_B_labelled.xlsx`; keep the blank templates |

### 4.3 Agreement and adjudication · Arslan with A and B · about 3 h

```bash
python -m src.cleaning.compute_agreement --workbook-a data/annotation/events_A_labelled.xlsx --workbook-b data/annotation/events_B_labelled.xlsx
python -m src.cleaning.frame_workbooks agree --sample main --workbook-a data/annotation/frames_A_labelled.xlsx --workbook-b data/annotation/frames_B_labelled.xlsx
```

1. Both commands report **Cohen's kappa** and create adjudication workbooks for the disagreements.
2. A and B meet, resolve every disagreement, decide the 11 merges (`team_merges.xlsx`), and write each clarified rule
   into the guidelines (§5 of each codebook). Preliminary frame kappa is 0.47, below the 0.60 target, so this meeting
   matters.
3. Re-run both commands with `--adjudication …` (and `--merges data/annotation/team_merges.xlsx` for events).

**Outputs (gold standards):** `data/cleaned/verified_events.csv`, `data/cleaned/frame_gold_main.csv`,
`outputs/agreement_report.md`, `outputs/frame_main_agreement.md`.
**Done when:** both gold files exist and every disagreement is resolved.

---

## 5. Module 1: multilingual event clustering · Arslan · days 3–8

**Question it answers:** which English and Urdu articles report the same event, and how well does the machine do it?

### 5.1 Input and output

- **In:** `articles_clean_v2.csv` (982 included articles), e5 vectors (`embeddings/e5/`), anchors, `verified_events.csv`, labelled pairs.
- **Out:** `data/cleaned/event_clusters.csv` (`article_id, cluster_id, method`), `outputs/event_clustering_scores.md`.

### 5.2 Method (reuses the data-stage code in `src/cleaning/event_review.py`)

1. **Candidate links:** for every pair of articles published ≤ 2 days apart, compute the e5 cosine (English–Urdu
   pairs get the existing cross-lingual calibration) and the number of shared specific anchors.
2. **Link rule:** link if (≥ 2 anchors and cosine ≥ t₁) or (≥ 1 anchor and cosine ≥ t₂).
3. **Clustering:** average-linkage agglomerative clustering on the linked graph (distance = 1 − cosine, unlinked pairs
   = distance 1). Alternative to compare: HDBSCAN on the e5 vectors.
4. **Baselines:** (a) the 28 original keyword clusters; (b) TF-IDF cosine within one language only; (c) e5 cosine only
   (no anchors, no dates). They show what each signal adds.

### 5.3 Evaluation data

- **Positive pairs:** two articles confirmed in the same verified event.
- **Negative pairs:** pairs labelled `different_event`, and articles labelled `different_events` against a verified event.
- Split **30% dev / 70% test** by event (all pairs of one event stay on one side), seed 42.

### 5.4 Tuning (dev only)

Grid search over t₁ ∈ {0.80 … 0.90}, t₂ ∈ {0.84 … 0.94}, day window ∈ {1, 2, 3}; choose by pairwise F1 on dev.

### 5.5 Metrics (test only)

| Metric | Meaning |
|---|---|
| **Pairwise precision / recall / F1** (main) | of the article pairs the machine put together, how many are truly the same event; of the true same-event pairs, how many it found |
| **B-cubed precision / recall / F1** | the same, averaged per article (robust to cluster size) |
| **Adjusted Rand index**, **V-measure** | overall agreement between machine clusters and verified events |
| Breakdown | English–English, Urdu–Urdu and English–Urdu pairs separately (the cross-lingual score is the key one) |

### 5.6 Error analysis

Read 20 false merges and 20 missed links; label each cause (same topic but different occurrence, translation,
date error, missing anchor in Urdu). Put the counts and 3 examples in the report.

**Done when:** a table with the final method and 3 baselines on the test split, with 95% confidence intervals, is in
`outputs/event_clustering_scores.md`; `tests/test_event_matching.py` checks the metrics on a hand-made example.

---

## 6. Module 2: LLM-assisted frame detection · Abdulla-amjad · days 3–10

**Question it answers:** how is each article framed, how accurate is the machine, and do English and Urdu outlets frame
the same events differently?

### 6.1 Input and output

- **In:** `articles_clean_v2.csv`, `frame_gold_main.csv` (280 articles, adjudicated), the codebook.
- **Out:** `data/cleaned/frame_predictions.csv` (`article_id, method, dominant_frame, secondary_frame, reason, model, prompt_version`),
  `outputs/frame_detection_scores.md`, `outputs/framing_comparison.md` + figures.

### 6.2 Split

`frame_gold_main.csv` → **dev 30% (84 articles)** to write and fix the prompt, **test 70% (196)** scored once.
Stratified by language and gold frame. Development can start on B's labels before adjudication finishes; the final
scores use the adjudicated gold labels.

### 6.3 Main method: LLM with the codebook

Prompt structure (stored in `src/frame_analysis/prompts.py`, versioned):

```
System: You are a trained news-content annotator. Label the frame of a news article using the codebook below.
        Judge the article as written, in English or Urdu by the same rules.
Codebook: <the six labels with definitions and test questions from §2 of the codebook, plus the hard-case rules of §5>
Examples: <3–6 short examples from the DEV split only>
Article: <title + cleaned text, truncated to ~1,500 words>
Answer as JSON: {"dominant_frame": one of [conflict, human_interest, economic, responsibility, morality, none],
                 "secondary_frame": one of the five frames or null, "reason": "<one sentence>"}
```

The JSON shape is enforced with structured outputs; a response that still fails validation is retried once, then
stored as `invalid` (counted as wrong in scoring). Every response is cached, so the reported scores can be reproduced
exactly.

### 6.4 Baselines

1. **Zero-shot NLI classifier** `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7`, which supports Urdu and
   runs on CPU. One hypothesis per frame (e.g. "This text is mainly about a disagreement or fight between sides.");
   `none` if no frame scores above a threshold tuned on dev.
2. **Optional:** logistic regression on the e5 vectors, fitted on the dev split only.
3. **Extra comparison:** the AI-preview file (`frames_main_A_AI_preview.xlsx`), if kept, labelled clearly as AI.

### 6.5 Metrics (test only)

**Macro-F1** (main), per-frame precision / recall / F1, accuracy, confusion matrix; separately for English and Urdu;
Cohen's kappa between the model and the gold labels (compare with the human-human kappa: a model near the human kappa is
"as good as a second annotator"). 95% bootstrap confidence intervals. Frames with fewer than 10 test articles are
reported as "too rare to score reliably".

### 6.6 Framing comparison (the research result)

1. Label all articles of the verified events with the best method.
2. Frame shares per language and per outlet, **within the same events**; chi-square test + Cramér's V.
3. Robustness: repeat without news-agency articles (about a third of English articles are agency copy), and with
   frames weighted by article length.
4. Per-event view: for each verified event, English frame mix vs Urdu frame mix (stacked bars).

**Done when:** test-split F1 for the LLM and the NLI baseline, and the framing comparison, are in `outputs/`;
`tests/test_frame_analysis.py` checks JSON validation and scoring.

---

## 7. Module 3: quote attribution · Ubaidullah-Salman · days 2–10

**Question it answers:** whose voices does each outlet include when covering the same events?

### 7.1 Input and output

- **In:** the articles of the verified events (available after §4.3; the quote codebook and rules can be built before).
- **Out:** `data/cleaned/quotes.csv` (`article_id, quote_text, speaker, speaker_type, quote_kind(direct|indirect), method`),
  `outputs/quote_attribution_scores.md`, `outputs/voices_comparison.md` + figures.

### 7.2 Quote codebook (day 2) → `outputs/quote_annotation_guidelines.md`

- **Direct quote:** words in quotation marks attributed to someone. **Indirect quote:** "X said that…", «X نے کہا کہ…».
- **Speaker types:** `government` (federal/provincial ministers, officials), `opposition` (non-ruling parties),
  `military` (army, ISPR), `police`, `judiciary` (courts, judges, lawyers in court), `citizen` (ordinary people,
  victims, families, witnesses), `expert` (analysts, academics, doctors as experts), `business`, `religious`,
  `foreign` (foreign governments, UN, international bodies), `unnamed_source` ("officials said", «ذرائع کے مطابق»), `other`.

### 7.3 Gold sample (human, no AI) · labelled by A or B, not by the module builder

60 articles from the verified events (30 English, 30 Urdu). For every quote: text, speaker, speaker type. 20 articles
labelled by both A and B → agreement (kappa on speaker type). Time: about 4 h each.

### 7.4 Methods

1. **Rules (baseline):**
   - English: quotation marks + reporting verbs (`said, says, told, added, stated, claimed, warned, according to`);
     speaker = the nearest person/organisation name before or after the verb (spaCy NER).
   - Urdu: patterns `«… نے کہا»`, `«… کا کہنا تھا کہ»`, `«… نے بتایا»`, `«… کے مطابق»`, `«… نے کہا کہ»`, quotation marks
     `" "` and `« »`; speaker = the words before `نے` / `کا` / `کے`.
   - Speaker type from a lookup of known actors (we already have a bilingual name list in `src/cleaning/entities.py`)
     plus keyword rules (وزیر → government, پولیس → police, …).
2. **LLM (main):** prompt with the quote codebook; output JSON list
   `[{"quote": "...", "speaker": "...", "speaker_type": "...", "kind": "direct|indirect"}]`.

### 7.5 Metrics (gold sample)

- **Quote detection** precision / recall / F1; a predicted quote matches a gold quote when they share ≥ 50% of their words.
- **Speaker accuracy:** matched quotes with the correct speaker.
- **Speaker-type accuracy and macro-F1.**
- All by language; rules vs LLM.

### 7.6 Voices comparison (the research result)

Per outlet and language, on the same verified events: quotes per article, share of each speaker type, official
(government + military + police) vs non-official (citizen + expert + opposition) voices. Chi-square test; examples of
the same event quoted differently.

**Done when:** gold-sample scores for rules and LLM, and the voices comparison, are in `outputs/`;
`tests/test_quote_analysis.py` checks the Urdu and English patterns on hand-made sentences.

---

## 8. Module 4: emphasized facts · all three · days 9–12

**Question it answers:** for the same event, which facts does each language report, and do they agree?

### 8.1 Method

1. **Extract:** for each article of a verified event, combine (a) the numbers and named entities already extracted
   (anchors) and (b) an LLM list of the article's key facts as short normalised statements with a type:
   `{"fact": "death toll 16", "type": "casualties|money|cause|blame|official_response|timeline|other", "number": 16, "unit": "people"}`.
2. **Align within each event:** two facts match if they share type and number (± rounding) or the same entities;
   otherwise they are unique to one article.
3. **Compare per event:** facts reported only in English, only in Urdu, or in both; **conflicting numbers** (e.g.
   different death tolls on the same day); which fact types each language stresses.
4. **Manual check:** one person checks the aligned facts of 5 events by hand and reports the error rate.

### 8.2 Output

`data/cleaned/facts.csv`, `outputs/fact_comparison.md` with a worked showcase (the Karachi building collapse, PE_009 /
its verified event, has many numbers: death toll, floors, arrests).

**Done when:** the comparison table for all verified events, the manual-check error rate and the showcase are written.

---

## 9. Validation, results and report · days 11–14

| # | Task | Owner | Details |
|---|---|---|---|
| 9.1 | **Manual validation of findings** (required) | A and B | For each main claim (e.g. "Urdu outlets use more human-interest frames on the same events"), draw 20 supporting articles at random and check by hand whether the claim holds for them; report "k of 20 confirmed" next to the claim. Claims that fail are dropped or softened |
| 9.2 | Results notebook `notebooks/analysis_results.ipynb` | Arslan | sections: data summary → agreement → clustering scores → frame F1 → quote scores → framing / voices / facts comparisons → validation → limitations |
| 9.3 | Limitations | all | sample concentrated in one week (92.4% in 24–30 Nov); agency copy in English; English ≈ 2.4× longer; small gold sets (wide confidence intervals); frame kappa level; LLM version dependence |
| 9.4 | Final report | all (one section each, matching the modules) | structure: introduction · data · methods (4 modules) · evaluation · results · validation · limitations · conclusion |
| 9.5 | Slides and demo | all | 10–12 slides; the architecture diagram of §2.1; one worked event through all modules |
| 9.6 | Reproducibility | Arslan | `README.md` run order, one command per module, all tests pass, `EVALUATION_GUIDE.md` updated |

---

## 10. Stretch goal (only if time allows)

**Framing of one topic over time.** The current sample is concentrated in one week, so this needs extra data: pick one
recurring topic (e.g. petroleum price revisions), collect more articles across Sept–Nov with the existing collector,
run the Module 2 method, and plot frame shares per week for English and Urdu.

---

## 11. Fast-track schedule (14 days)

Work runs in parallel: each module can be developed while the annotation is being finished.

| Days | Muhammad Arslan | Abdulla-amjad | Ubaidullah-Salman |
|---|---|---|---|
| 1 | shared setup (§3: LLM wrapper, splits, stats); terms note §4.1; file fixes §4.2 a, d, e | restore + label A's review sheet (§4.2 a) | confirm B's event labels (§4.2 b); quote codebook §7.2 |
| 2–3 | Module 1 scoring code + evaluation data (§5.3) | finish A's labels (§4.2 a, c); Module 2 prompt draft on B's labels | quote rules EN + UR (§7.4.1) |
| 4 | **adjudication meeting (all, ~3 h) → gold files (§4.3)** | adjudication meeting | adjudication meeting |
| 5–7 | Module 1 tuning (dev) + baselines | Module 2 prompt tuning (dev) + NLI baseline | quote gold sample labelled by A/B (§7.3); LLM quote extraction |
| 8 | Module 1 test scores + error analysis | Module 2 test scores | Module 3 scores on gold sample |
| 9–10 | results notebook skeleton | framing comparison §6.6 | voices comparison §7.6 |
| 9–12 | **Module 4 facts (all three)** | | |
| 11–12 | validation §9.1 support; results notebook | validation §9.1 | validation §9.1 |
| 13–14 | report + slides + reproducibility | report + slides | report + slides |

**Critical path:** annotation fixes (days 1–3) → adjudication (day 4) → test scores (day 8) → comparisons (day 10)
→ validation (day 12) → report (day 14). A delay in the annotation fixes delays everything after it.

---

## 12. Final checklist (what the evaluator will look for)

- [ ] Inter-annotator agreement for events and frames (kappa), with adjudication described
- [ ] Clustering scores (pairwise F1, B-cubed, ARI, V-measure) vs 3 baselines, on a held-out test split
- [ ] Frame classification F1 (macro and per frame), LLM vs baseline, English and Urdu separately
- [ ] Quote attribution scores and the whose-voices comparison
- [ ] Emphasized-facts comparison with a worked example
- [ ] Manual validation of every main finding ("k of 20 confirmed")
- [ ] Limitations, including the one-week concentration and agency copy
- [ ] Website terms note; ethics: human labels without AI
- [ ] Everything reproducible: one command per module, tests pass

## 13. Where things are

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
