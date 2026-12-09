# Progress log (data-cleaning phase)

Any new session: read this file first, then `git log`. Ground rules: never overwrite the original CSVs in `data/`,
never invent numbers (take every number from run outputs), log every rejection, re-fetch politely and only from
`data/raw_html/` cache when possible, assign no final event IDs without human review.

Note: the original plan `docs/claude_code_prompt_first_20_percent.md` was not in the repo on 2026-12-09. The work
below follows the existing code, EVALUATION_GUIDE.md and the four decisions recorded below.

## Decisions (fixed)
1. Jang: re-fetched body -> `text_refetched`; `text` untouched; `text_clean` from `text_refetched` if title fuzzy-matches
   and date is consistent, else stored `text` minus ticker. `text_source` = refetched | stored_cleaned.
2. Daily Express: 18 flagged + 30 random unflagged (seed 42) re-fetched; 0 truncated -> stopped, not all 250.
3. sampling_role: event_candidate | background | control; compute_agreement.py later sets event_verified / background.
4. Embeddings: CPU, intfloat/multilingual-e5-base, "passage: " prefix, cache embeddings/e5/; weights at
   embeddings/models/multilingual-e5-base/ (gitignored, SHA-256 verified). Embedding + anchor overlap as separate signals.

## Log
### 2026-12-09: state reconstructed
- Phases 0, 1, 5 committed. Phase 2 outputs dated 2026-12-08 16:54 (old code); the 18:18 full run crashed loading e5
  (model was still downloading). Phase 3 code present but never run. Phase 4 notebook not built. Docs have PENDING markers.
- Model downloaded and verified; loads offline. pytest: 41 passed.
- Backup of pre-rerun outputs in the session scratchpad (not in repo).
- Next: rerun `python -m src.cleaning.run_all --offline`.

### 2026-12-09: Phase 1–2 completed (pipeline rerun end-to-end)
- `python -m src.cleaning.run_all --offline` finished (exit 0; log `logs/run_all_stdout.txt`). Re-fetch from cache only
  (0 HTTP, 334 cache hits; same results as live run `outputs/refetch_summary.json`).
- Outputs: `data/cleaned/articles_clean_v2.{csv,parquet}` (1,000 rows, 41 cols), `rejected_articles.csv` (18),
  `translation_candidates.csv` (750 pairs, 4 flagged), `outputs/cleaning_stats.json`, `cleaning_examples.md`,
  `audit_after.*`, `data_dictionary.md`; e5 vectors in `embeddings/e5/` (gitignored).
- Numbers: 982 included (483 EN / 499 UR); rejected 2 exact + 16 near duplicates; Jang text_source refetched 248 /
  stored_cleaned 2; Express 0/48 truncated -> stored text kept (refetch_status not_needed).
- Next: Phase 3 review of event_review outputs (pair sample came out at 132, not ~150).

### 2026-12-09: Phase 3 completed
- Found: EN-UR e5 cosines sit ~0.04 below same-language cosines over the whole distribution (median 0.7395 vs 0.7783),
  so one threshold split cross-lingual stories (e.g. Karachi collapse EN vs UR). Added `CROSS_LINGUAL_CALIBRATION`
  (config.py): measured gap (0.0388) added to EN-UR cosines before thresholds; raw cosine still reported.
  Effect: proposed events 87 -> 85; cross-lingual 16 -> 40; meeting balance rule 2 -> 15.
- Pair sample: unfilled stratum quota now carries forward -> 150 pairs (A 60, B 45, C 22, D 23); blind copy
  `event_pair_sample_blind.csv` (no proposal/scores); compute_agreement accepts `--pairs-blind-1/2`.
- Outputs: `data/cleaned/{proposed_events,event_review_sheet,event_pair_sample,event_pair_sample_blind}.csv`,
  `outputs/{event_cluster_review.csv,event_review_summary.json,event_balance_report.md}`, audit_after regenerated.
- Numbers: 27/28 original clusters topic-like; 515 candidates; 334 in proposed events; sheet 151 confirmed /
  183 uncertain / 181 different_events; sampling_role background 575, event_candidate 334, control 73, empty 18 (rejected).
- pytest: 47 passed. Next: Phase 4 notebook.

### 2026-12-09: Phase 4 completed
- `notebooks/02_eda_cleaned.ipynb` built by `scripts/build_eda_notebook.py` (interpretations in
  `scripts/eda_interpretations.md`, each number printed by the cell above it) and executed top to bottom with nbconvert.
- 12 figures in `outputs/figures/` (01_articles_per_outlet … 12_funnel).
- Fixes: notebook imports `src` (sys.path); Urdu tokenizer treated "،" as a letter, so keyword plot showed function words;
  tokenizer limited to Arabic letters + extended stopwords.
- Findings recorded: 92.4% of in-window articles 24–30 Nov; Urdu-first lag mostly Dawn coverage (26–30 Nov only).
- Next: Phase 5 tidy-up, then Phase 6 docs.

### 2026-12-09: Phase 5 completed
- `run_all.py`: `--offline` now also sets HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE; `--notebook` rebuilds and executes
  notebook 02. Full run `python -m src.cleaning.run_all --offline --notebook` passed (exit 0).
- Found + fixed nondeterminism: tied counts in event_review (Counter.most_common over sets) changed anchor order between
  runs, and the top-5 anchors feed the proposed `confirmed_same_event` status. Ties now broken by name (`_top`); same for
  keyword plot. Verified byte-identical outputs under PYTHONHASHSEED=1 and 2. Headline numbers unchanged.
- pytest: 48 passed. Next: Phase 6 docs.

### 2026-12-09: Phase 3 follow-up (found while writing the annotation guidelines)
- Review sheet said `proposed_by = llm_assisted`, but no LLM is used; relabelled `auto_e5_anchors`.
- Split events: some stories were proposed as separate EN-only and UR-only events (e.g. Karachi collapse PE_010 6 EN/1 UR
  and PE_044 0 EN/3 UR), which row-level review cannot join. Added `data/cleaned/proposed_event_merges.csv`
  (10 suggestions, 8 would meet the balance rule; evidence only, team fills `decision`) and
  `compute_agreement.py --merges` (applies agreed merges before the balance rule; follows chains).
- pytest: 51 passed. Notebook re-executed. Next: Phase 6 docs.
- Note: `docs/collection_and_eda_guide.md` appeared at 00:42, not written by this session; left untouched, not committed.

### 2026-12-09: Phase 6 completed
- `review_priority` column in the review sheet (1 = proposal can still meet the balance rule: 288 rows / 37 events; 2 = 227).
- Docs: `outputs/event_annotation_guidelines.md` (new, step by step with real examples), `outputs/data_cleaning_report.md`
  (§7 event verification, §8 translation flags, limitations, thresholds filled), `README.md` (rewritten, now UTF-8; was
  UTF-16), `CHANGELOG.md` (corrected: it listed files that did not exist yet), `EVALUATION_GUIDE.md` (all PENDING filled),
  `outputs/data_dictionary.md` regenerated.
- pytest: 52 passed. Original CSVs unchanged.
- **Next (human work):** event review + pair labelling per `outputs/event_annotation_guidelines.md`, then
  `python -m src.cleaning.compute_agreement ...`.
