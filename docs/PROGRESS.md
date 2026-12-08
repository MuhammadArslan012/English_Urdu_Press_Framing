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
