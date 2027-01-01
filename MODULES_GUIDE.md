# Module guide: how to build the remaining modules

**Project:** English vs Urdu Press Framing (Group 10) · **Written:** 1 Jan 2027
**For:** Muhammad Arslan, Abdulla-amjad, Ubaidullah-Salman · **Companion to:** `IMPLEMENTATION_PLAN.md` (what and when); this file is the **how**.

**Assumption:** the event and frame annotation is finished and adjudicated, so these two gold files exist:

| Gold file | Made by | Columns |
|---|---|---|
| `data/cleaned/verified_events.csv` | `python -m src.cleaning.compute_agreement … --adjudication … --merges …` | `event_id` (EV_001 …), `proposed_event_id`, `merged_into`, `event_description`, `article_id`, `outlet`, `language`, `title`, `publication_date`, `annotator_a`, `annotator_b` |
| `data/cleaned/frame_gold_main.csv` | `python -m src.cleaning.frame_workbooks agree --sample main --adjudication …` | `article_id`, `language`, `gold_dominant_frame`, `gold_secondary_frame`, `dominant_frame_a`, `dominant_frame_b` |

Also used: `data/cleaned/articles_clean_v2.csv` (982 included articles; after the final agreement run, members of verified
events have `sampling_role = event_verified` and `event_id = EV_###`) and `data/cleaned/event_pair_sample_labelled.csv`
(the 150 labelled English–Urdu pairs).

**Contents**
0. Setup and shared code (everyone uses it; build on day 1)
1. Module 1: multilingual event clustering (Muhammad Arslan)
2. Module 2: LLM-assisted frame detection (Abdulla-amjad)
3. Module 3: quote attribution (Ubaidullah-Salman)
4. Module 4: emphasized facts (all three)
5. Integration: results notebook, validation, report
6. Working rules and definition of done

---

## 0. Setup and shared code

### 0.1 Install

```bash
pip install -r requirements.txt
pip install anthropic            # add "anthropic" to requirements.txt with the installed version
pip install sentencepiece        # only if the mDeBERTa tokenizer in Module 2 asks for it
```

The e5 vectors are not in git. Rebuild them once (about 10 minutes on CPU; the model is downloaded on first use):

```bash
python -m src.cleaning.run_all --offline
```

This writes `embeddings/e5/included_article_vectors.npy` (982 × 768, normalised) and
`embeddings/e5/included_article_ids.csv` (the article order of those rows).

**LLM access (Modules 2–4):** the modules call Claude through the Anthropic API.

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Only one person needs credentials if that person runs the LLM steps; everyone else can work from the cached results
(0.3). The model is **Claude Opus 5.6** (`claude-opus-5-6`). Anthropic keeps requests to this model for 30 days; our
inputs are public news articles, so that is acceptable.

### 0.2 Folder layout

```
src/
  common/            llm_client.py, splits.py, metrics.py, stats.py, data.py     (section 0, Arslan, day 1)
  event_matching/    cluster.py, baselines.py, evaluate.py, run.py              (Module 1)
  frame_analysis/    prompts.py, llm_frames.py, nli_baseline.py, evaluate.py, compare.py, run.py   (Module 2)
  quote_analysis/    rules.py, prompts.py, llm_quotes.py, evaluate.py, compare.py, run.py         (Module 3)
  fact_analysis/     extract.py, align.py, compare.py, run.py                   (Module 4)
cache/llm/           cached LLM answers (commit them: they ARE the results)
outputs/             one .md report per module + figures in outputs/figures/
tests/               test_common.py, test_event_matching.py, test_frame_analysis.py, test_quote_analysis.py, test_fact_analysis.py
```

Every folder under `src/` needs an empty `__init__.py`. Each module runs with `python -m src.<module>.run`.

### 0.3 `src/common/llm_client.py`: one LLM helper for all modules

Every LLM call goes through this function. It:
- forces valid JSON with **structured outputs**;
- **caches** every answer on disk, so each call is paid for once and every score can be reproduced;
- records which model answered. Current Claude models accept no `temperature` setting, so the cache is what makes
  runs repeatable.

```python
"""One helper for every LLM call: structured JSON output, disk cache, provenance."""
import hashlib
import json
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-6"
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "cache" / "llm"
_client = None


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()      # reads `ant auth login` credentials or ANTHROPIC_API_KEY
    return _client


def ask(task: str, prompt_version: str, system: str, user: str, schema: dict,
        effort: str = "low", max_tokens: int = 4000) -> dict:
    """Return {"result": dict | None, "model": str, "stop_reason": str, "prompt_version": str, "cached": bool}.
    result is None when no valid answer was produced (count it as wrong when scoring)."""
    key_src = json.dumps([MODEL, task, prompt_version, system, user, schema, effort], ensure_ascii=False, sort_keys=True)
    path = CACHE / task / f"{hashlib.sha256(key_src.encode('utf-8')).hexdigest()}.json"
    if path.exists():
        rec = json.loads(path.read_text(encoding="utf-8"))
        rec["cached"] = True
        return rec

    rec = None
    for _attempt in range(2):                              # one retry if the output is unusable
        resp = _get_client().beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                           # if safety filters decline, the API reruns on another model
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        result = None
        if resp.stop_reason == "end_turn":
            text = next((b.text for b in reversed(resp.content) if b.type == "text"), None)
            try:
                result = json.loads(text) if text else None
            except json.JSONDecodeError:
                result = None
        rec = {"result": result, "model": resp.model, "stop_reason": resp.stop_reason,
               "prompt_version": prompt_version, "task": task,
               "usage": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens}}
        if result is not None:
            break

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    rec["cached"] = False
    return rec
```

Rules for using it:
- Put the **fixed part** of the prompt (codebook, instructions, examples) in `system`, and only the article in `user`.
  That way the fixed part can be cached by the API and costs less.
- Send the **whole** `text_clean`; do not truncate articles (the longest is about 16,000 characters).
- Change `prompt_version` (e.g. `"frames-v1"` → `"frames-v2"`) whenever you edit a prompt. Old answers stay in the
  cache, new ones are fetched.
- `effort="low"` is the default. Try `"medium"` on the **dev** split only, and keep it only if the score improves.
- **Commit `cache/llm/`** so everyone works from the same answers without new API calls.

### 0.4 `src/common/splits.py`

```python
import pandas as pd
from sklearn.model_selection import train_test_split

SEED = 42


def dev_test_split(df: pd.DataFrame, strata: list[str], test_size: float = 0.7):
    """Stratified dev/test split that never changes (fixed seed). Returns (dev, test)."""
    key = df[strata].astype(str).agg("|".join, axis=1)
    # strata with a single row cannot be split; put them in test
    counts = key.map(key.value_counts())
    splittable = df[counts >= 2]
    dev, test = train_test_split(splittable, test_size=test_size, random_state=SEED,
                                 stratify=key[counts >= 2])
    test = pd.concat([test, df[counts < 2]])
    return dev.sort_index(), test.sort_index()
```

### 0.5 `src/common/stats.py`

```python
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

SEED = 42


def bootstrap_ci(y_true, y_pred, metric, n=1000, alpha=0.05):
    """95% confidence interval of metric(y_true, y_pred) by resampling items with replacement."""
    rng = np.random.default_rng(SEED)
    y_true, y_pred = np.asarray(y_true, dtype=object), np.asarray(y_pred, dtype=object)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(y_true), len(y_true))
        vals.append(metric(y_true[idx], y_pred[idx]))
    return float(np.quantile(vals, alpha / 2)), float(np.quantile(vals, 1 - alpha / 2))


def chi_square(table: pd.DataFrame) -> dict:
    """Chi-square test of independence + Cramér's V for a contingency table (rows x columns of counts)."""
    table = table.loc[table.sum(axis=1) > 0, table.sum(axis=0) > 0]
    chi2, p, dof, _ = chi2_contingency(table.values)
    n = table.values.sum()
    v = np.sqrt(chi2 / (n * (min(table.shape) - 1))) if min(table.shape) > 1 else 0.0
    return {"chi2": round(float(chi2), 3), "p_value": float(p), "dof": int(dof), "cramers_v": round(float(v), 3), "n": int(n)}
```

Read Cramér's V as: about 0.1 small, about 0.3 medium, 0.5 or more large. Report p-values, and also say when a
table is too small (any expected count below 5) for the test to be reliable.

### 0.6 `src/common/data.py`

```python
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
rd = lambda p: pd.read_csv(ROOT / p, encoding="utf-8-sig", dtype=str)


def articles() -> pd.DataFrame:
    """The 982 included articles, word_count as int."""
    df = rd("data/cleaned/articles_clean_v2.csv")
    df = df[df.collection_status != "rejected"].copy()
    df["word_count"] = df.word_count.astype(int)
    return df.reset_index(drop=True)


def e5_vectors(df: pd.DataFrame) -> np.ndarray:
    """e5 vectors in the row order of df (raises if an article has no vector)."""
    ids = pd.read_csv(ROOT / "embeddings/e5/included_article_ids.csv", dtype=str).article_id.tolist()
    vecs = np.load(ROOT / "embeddings/e5/included_article_vectors.npy")
    pos = {a: i for i, a in enumerate(ids)}
    return vecs[[pos[a] for a in df.article_id]]


def verified() -> pd.DataFrame:
    return rd("data/cleaned/verified_events.csv")


def event_articles(df: pd.DataFrame) -> pd.DataFrame:
    """Articles that belong to a verified event, with their event_id."""
    v = verified()[["article_id", "event_id"]]
    return df.drop(columns=["event_id"], errors="ignore").merge(v, on="article_id")
```

### 0.7 Shared source-type helper (Modules 2 and 3 need it)

A third of English articles are news-agency copy (AFP, Reuters…), which carries the agency's framing, not the paper's.
Copy the byline classifier from `scripts/build_eda_notebook.py` (section "Who wrote it", the `WIRE`, `DESK`, `OPIN`
regexes and `source_type()`) into `src/common/data.py`, so every module uses the same definition:
`news agency | desk / staff (unnamed) | named reporter | editorial | no byline`.

### 0.8 Tests for the shared code (`tests/test_common.py`)

- `dev_test_split` returns the same rows twice in a row, and dev + test = all rows.
- `chi_square` on a hand-made 2×2 table matches `scipy` and gives V = 0 for a table with identical rows.
- `ask` is tested with the client replaced by a fake object (monkeypatch `_get_client`): a second call with the same
  input must come from the cache and make no API call.

---

## 1. Module 1: multilingual event clustering

**Owner:** Muhammad Arslan · **Folder:** `src/event_matching/` · **Brief:** *"groups reports about the same event across
languages"*, *"report clustering scores"*.

### 1.1 What it must produce

| Output | Content |
|---|---|
| `data/cleaned/event_clusters.csv` | `article_id, method, cluster_id` for every method (final + baselines); singletons get their own cluster id |
| `outputs/event_clustering_scores.md` | table: method × metric on the **test** split, with 95% CIs; breakdown EN–EN / UR–UR / EN–UR |
| `outputs/event_clustering_errors.md` | 20 false merges + 20 missed links with their causes |
| `tests/test_event_matching.py` | metric tests on hand-made examples |

### 1.2 Gold data for evaluation (`evaluate.py`)

1. **Gold clusters:** from `verified_events.csv`: `article_id → event_id`. Only articles in a verified event have a gold
   cluster.
2. **Gold pairs:**
   - positive: every pair of articles in the same verified event;
   - negative: the labelled pairs (`event_pair_sample_labelled.csv`) where **both annotators** said `different_event`,
     plus pairs between a verified event's articles and the review-sheet rows whose final status is `different_events`
     (`data/cleaned/review_final_status.csv`, written by the final `compute_agreement.py` run: one row per
     proposed event × article with `final_status`).
3. **Split:** split the verified **events** 30% dev / 70% test with `dev_test_split` (strata: whether the event has ≥ 4
   articles). All positive pairs of an event follow their event. Split the negative pairs 30/70 stratified by
   `stratum`. **Tune on dev; report test only.**

### 1.3 The final method (`cluster.py`): reuse the data-stage code

The signals already exist in `src/cleaning/event_review.py`:

```python
from src.cleaning import event_review as ER
from src.common.data import articles, e5_vectors

df = articles()                  # 982 articles
emb = e5_vectors(df)             # 982 x 768, normalised
M = ER.build(df, emb)            # about 1 minute: pairwise matrices
# M["cos"]    calibrated e5 cosine (cross-lingual pairs get the measured language gap added)
# M["shared"] number of shared specific anchors (entities minus generic ones, plus numbers)
# M["gap"]    |day difference| of publication dates (999 if a date is missing)
```

Then make the link rule **tunable** (the data-stage version used fixed constants from `config.py`):

```python
import numpy as np
from sklearn.cluster import AgglomerativeClustering


def link_matrix(M, t_strong2=0.84, t_strong1=0.88, max_gap=2):
    link = ((M["gap"] <= max_gap) &
            (((M["shared"] >= 2) & (M["cos"] >= t_strong2)) |
             ((M["shared"] >= 1) & (M["cos"] >= t_strong1)))).astype(float)
    np.fill_diagonal(link, 1.0)
    return link


def cluster(link, link_threshold=0.5):
    """Average-linkage agglomerative clustering on 1 - link (as in the data stage). Returns one label per article."""
    model = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                    distance_threshold=1 - link_threshold + 1e-9)
    return model.fit_predict(1 - link)
```

Start from the data-stage values (0.84, 0.88, 2 days, 0.5): they are the baseline you must beat on dev.

### 1.4 Baselines (`baselines.py`)

| Baseline | How | What it shows |
|---|---|---|
| **B1 original keyword clusters** | `data/main_event_clusters_1000.csv`: column `article_ids` (`;`-separated). An article in several clusters takes the first; others are singletons | how bad the original "events" were |
| **B2 same-language TF-IDF** | word TF-IDF (`sklearn TfidfVectorizer`) on `title + text_clean`, cosine within one language only (cross-lingual similarity = 0), same clustering, threshold tuned on dev | what the multilingual model adds (B2 can never link English to Urdu) |
| **B3 e5 only** | link if `M["cos"] >= t` (no anchors, no date rule), same clustering, t tuned on dev | what the anchors and the date rule add |

### 1.5 Tuning on dev (`run.py`)

Grid: `t_strong2 ∈ {0.80, 0.82, 0.84, 0.86, 0.88}`, `t_strong1 ∈ {0.86, 0.88, 0.90, 0.92}` (with `t_strong1 ≥ t_strong2`),
`max_gap ∈ {1, 2, 3}`, `link_threshold ∈ {0.3, 0.5, 0.7}`. Choose by **pairwise F1 on the dev English–Urdu pairs**
(the cross-lingual case is the one the project is about); break ties with overall pairwise F1. Save the grid results to
`outputs/event_clustering_grid.csv`.

### 1.6 Metrics (`evaluate.py`)

```python
from sklearn.metrics import adjusted_rand_score, v_measure_score


def pairwise_prf(pairs, labels):
    """pairs: list of (article_a, article_b, is_same_gold); labels: dict article -> predicted cluster id."""
    tp = sum(1 for a, b, g in pairs if g and labels[a] == labels[b])
    fp = sum(1 for a, b, g in pairs if not g and labels[a] == labels[b])
    fn = sum(1 for a, b, g in pairs if g and labels[a] != labels[b])
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def bcubed(gold, pred):
    """gold, pred: dict article -> cluster, over the SAME articles (the gold-event articles)."""
    arts = list(gold)
    P = R = 0.0
    for a in arts:
        g = {b for b in arts if gold[b] == gold[a]}
        c = {b for b in arts if pred[b] == pred[a]}
        inter = len(g & c)
        P += inter / len(c)
        R += inter / len(g)
    P, R = P / len(arts), R / len(arts)
    return P, R, (2 * P * R / (P + R) if P + R else 0.0)


def cluster_scores(gold, pred):
    arts = list(gold)
    y, z = [gold[a] for a in arts], [pred[a] for a in arts]
    return {"ARI": adjusted_rand_score(y, z), "V_measure": v_measure_score(y, z)}
```

Report for every method, on the **test** split:
- pairwise P / R / F1 (all pairs, then EN–EN, UR–UR, EN–UR separately);
- B-cubed P / R / F1;
- ARI, V-measure;
- a bootstrap CI for pairwise F1 (resample pairs).

Note in the report that B-cubed, ARI and V-measure are computed only over articles in verified events (the articles
with a known gold cluster).

### 1.7 Error analysis

From the test split, draw 20 false merges (predicted same, gold different) and 20 missed links (gold same, predicted
different), with seed 42. For each, record: titles, dates, cosine, shared anchors, and a cause:
`same_topic_different_occurrence | translation_or_wire_copy | date_problem | missing_anchor_in_urdu | other`.
Write counts + 3 examples into `outputs/event_clustering_errors.md`.

### 1.8 Tests (`tests/test_event_matching.py`)

- `pairwise_prf` on 4 hand-made pairs gives the hand-computed P, R, F1.
- `bcubed` is (1, 1, 1) when `pred == gold`, and precision drops when two gold clusters are merged.
- `link_matrix` links a pair only when the date and the anchor + cosine conditions hold (3-article toy example).

**Done when:** the test-split table (final method + 3 baselines, with CIs) and the error analysis are committed, and
the tests pass.

---

## 2. Module 2: LLM-assisted frame detection

**Owner:** Abdulla-amjad · **Folder:** `src/frame_analysis/` · **Brief:** *"LLM-assisted frame detection with human
validation"*, *"frame classification F1"*.

### 2.1 What it must produce

| Output | Content |
|---|---|
| `data/cleaned/frame_predictions.csv` | `article_id, method, dominant_frame, secondary_frame, reason, model, prompt_version` |
| `outputs/frame_detection_scores.md` | test-split scores for each method, English and Urdu separately, with CIs and confusion matrices |
| `outputs/framing_comparison.md` + figures | English vs Urdu frame shares on the verified events, with tests |
| `tests/test_frame_analysis.py` | schema, label mapping and scoring tests |

Labels (from the codebook `outputs/frame_annotation_guidelines.md`):
`conflict, human_interest, economic, responsibility, morality, none`.

### 2.2 Split the gold labels

```python
from src.common.data import rd
from src.common.splits import dev_test_split

gold = rd("data/cleaned/frame_gold_main.csv")
dev, test = dev_test_split(gold, strata=["language", "gold_dominant_frame"])   # ~84 dev / ~196 test
```

Save both id lists (`data/cleaned/frame_split.csv` with `article_id, split`) so everyone uses the same split. **Never
look at test results while changing the prompt.**

### 2.3 The prompt (`prompts.py`)

`SYSTEM` = instructions + the codebook + examples. Copy the codebook text (§2 definitions and test questions, §3
decision steps, §5 hard cases) from `outputs/frame_annotation_guidelines.md` word for word, so the LLM and the
annotators used the same rules.

```python
PROMPT_VERSION = "frames-v1"

SYSTEM = """You are a trained news-content annotator. You label the frame of one news article using the codebook
below. The article may be in English or Urdu; apply the same rules to both. Judge the article as written: not the
newspaper, not the event, not your own opinion.

A frame is the angle a story is told from, not its topic.

<codebook>
... paste §2 (six labels, definitions, test questions), §3 (how to decide), §5 (hard cases) here ...
</codebook>

How to answer:
- dominant_frame: the frame the headline and first paragraphs put in front and that takes up most of the article.
- secondary_frame: a second frame clearly present but less important, or "none".
- reason: one short sentence in English explaining the choice.

<examples>
... 6 examples from the DEV split only (one per label): title, first paragraph, correct labels, one-line reason ...
</examples>"""

SCHEMA = {
    "type": "object",
    "properties": {
        "dominant_frame": {"type": "string",
                           "enum": ["conflict", "human_interest", "economic", "responsibility", "morality", "none"]},
        "secondary_frame": {"type": "string",
                            "enum": ["conflict", "human_interest", "economic", "responsibility", "morality", "none"]},
        "reason": {"type": "string"},
    },
    "required": ["dominant_frame", "secondary_frame", "reason"],
    "additionalProperties": False,
}


def user_message(title: str, text: str, language: str) -> str:
    return f"Language: {language}\nTitle: {title}\n\nArticle:\n{text}"
```

In the output, `secondary_frame = "none"` means "no secondary frame"; store it as empty. If the model returns the same
frame twice, drop the secondary.

### 2.4 Run the LLM (`llm_frames.py`)

```python
from src.common.llm_client import ask
from . import prompts as P


def label(row) -> dict:
    rec = ask(task="frames", prompt_version=P.PROMPT_VERSION, system=P.SYSTEM,
              user=P.user_message(row.title, row.text_clean, row.language), schema=P.SCHEMA)
    r = rec["result"] or {}
    dom = r.get("dominant_frame", "invalid")
    sec = r.get("secondary_frame", "none")
    return {"article_id": row.article_id, "method": "llm", "dominant_frame": dom,
            "secondary_frame": "" if sec in ("none", dom) else sec, "reason": r.get("reason", ""),
            "model": rec["model"], "prompt_version": rec["prompt_version"]}
```

**Iterate on dev only:** run the 84 dev articles, read every mistake, improve the prompt (clearer hard-case rules,
better examples), bump `PROMPT_VERSION`, re-run. Stop after 3–4 rounds or when dev macro-F1 stops improving. Keep a
short log of what each version changed (`outputs/frame_prompt_log.md`); it goes into the report.

### 2.5 Baseline: zero-shot multilingual classifier (`nli_baseline.py`)

A free model that supports Urdu and runs on CPU. It checks how well each frame description fits the text.

```python
from transformers import pipeline

clf = pipeline("zero-shot-classification", model="MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7")

HYPOTHESES = {
    "conflict": "a disagreement or fight between sides",
    "human_interest": "people's personal stories, feelings and suffering",
    "economic": "money, prices, costs and financial effects",
    "responsibility": "who is to blame or who must solve a problem",
    "morality": "right and wrong, moral values or religion",
}


def predict(title: str, text: str, none_threshold: float) -> str:
    snippet = f"{title}. " + " ".join(text.split()[:250])      # the model reads at most ~512 tokens
    out = clf(snippet, candidate_labels=list(HYPOTHESES.values()),
              hypothesis_template="This news article is mainly about {}.")
    best_label, best_score = out["labels"][0], out["scores"][0]
    if best_score < none_threshold:
        return "none"
    return next(k for k, v in HYPOTHESES.items() if v == best_label)
```

Tune `none_threshold` on **dev** (try 0.20 … 0.60 in steps of 0.05; keep the best macro-F1). Optional second baseline:
logistic regression on the e5 vectors, fitted on dev only (`sklearn LogisticRegression(max_iter=1000, class_weight="balanced")`).

### 2.6 Scoring (`evaluate.py`), on test only

```python
from sklearn.metrics import classification_report, cohen_kappa_score, confusion_matrix, f1_score
from src.common.stats import bootstrap_ci

FRAMES = ["conflict", "human_interest", "economic", "responsibility", "morality", "none"]
macro_f1 = lambda y, z: f1_score(y, z, labels=FRAMES, average="macro", zero_division=0)

# y = gold_dominant_frame for the test articles, z = the method's dominant_frame ("invalid" counts as wrong)
```

Report per method:
- **macro-F1** (main number) with its bootstrap CI;
- accuracy, per-frame precision / recall / F1 (`classification_report`), confusion matrix;
- the same for English only and Urdu only;
- **Cohen's kappa** between the method and the gold labels. Put it next to the **human–human kappa** from
  `outputs/frame_main_agreement.md`: a model close to the human kappa is as good as a second annotator.

A frame with fewer than 10 test articles is reported as "too rare to score reliably" and kept out of the
per-frame conclusions (it still counts in macro-F1; say so).

### 2.7 Framing comparison (`compare.py`): the research result

1. Label **all articles of the verified events** with the best method (the LLM if it wins on test). Use the gold
   label instead of the prediction for articles that are in the gold set, and say so.
2. **Main table:** language × dominant frame (counts and % of each language), on verified-event articles only.
   `chi_square(table)` → chi², p, Cramér's V.
3. **Per outlet:** the same with 4 outlets.
4. **Robustness:**
   - without news-agency articles (source type from 0.7);
   - counting both dominant and secondary frames.
5. **Per event:** for each verified event, the English frame mix vs the Urdu frame mix (stacked bars,
   `outputs/figures/frames_per_event.png`).
6. Write the result in plain words with numbers, e.g. "On the same N events, X% of Urdu vs Y% of English articles
   use the human-interest frame (χ² …, V = …)". Use no causal language ("causes", "because of").

### 2.8 Tests (`tests/test_frame_analysis.py`)

- `SCHEMA` accepts a valid answer and rejects an unknown label (use `jsonschema` if installed, or a manual check).
- `label()` with a fake `ask` returning `secondary_frame = dominant_frame` stores an empty secondary.
- `macro_f1` on a hand-made example matches the hand-computed value; "invalid" predictions count as wrong.

**Done when:** `frame_detection_scores.md` (LLM + NLI baseline, test split, CIs, EN/UR) and `framing_comparison.md`
with figures are committed, and the tests pass.

---

## 3. Module 3: quote attribution

**Owner:** Ubaidullah-Salman · **Folder:** `src/quote_analysis/` · **Brief:** *"add quote attribution to measure whose
voices each outlet includes"*.

### 3.1 What it must produce

| Output | Content |
|---|---|
| `outputs/quote_annotation_guidelines.md` | the quote codebook (3.2) |
| `data/annotation/quotes_gold_A.xlsx`, `quotes_gold_B.xlsx` | the human gold sample (3.3) |
| `data/cleaned/quotes.csv` | `article_id, method, quote, speaker, speaker_type, kind` (one row per quote) |
| `outputs/quote_attribution_scores.md` | rules vs LLM on the gold sample, EN and UR separately |
| `outputs/voices_comparison.md` + figures | whose voices each language and outlet includes, on the same events |

### 3.2 Quote codebook (write first: day 1–2)

- **Direct quote:** words in quotation marks (`"…"`, `“…”`, `«…»`) attributed to a speaker.
- **Indirect quote:** reported speech without quotation marks: "X said that …", «X نے کہا کہ …», «X کا کہنا تھا کہ …»,
  «X کے مطابق …».
- **Not a quote:** the journalist's own statements; a document or report cited without a speaking person or
  organisation (count it only if an organisation "said" or "stated" it).
- **Speaker:** the person or organisation as named in the article (shortest clear form, e.g. "Murad Ali Shah",
  "ISPR", «پولیس ترجمان»). Unnamed: "officials", «ذرائع» → speaker = as written.
- **Speaker types** (decide by the role **the article describes**, not by what you know about the person):

| Type | Includes |
|---|---|
| `government` | federal or provincial ministers, prime minister, chief ministers, government spokespersons, officials of ministries and authorities |
| `opposition` | politicians of parties not in the government the article refers to, opposition leaders |
| `military` | army, ISPR, armed forces officials |
| `police` | police officers and spokespersons, rescue services (Rescue 1122) |
| `judiciary` | courts, judges, prosecutors speaking in court |
| `citizen` | ordinary people, victims, families, witnesses, protesters |
| `expert` | analysts, academics, doctors or engineers speaking as experts |
| `business` | companies, traders, business associations |
| `religious` | religious leaders speaking in a religious capacity |
| `foreign` | foreign governments and officials, UN and international organisations |
| `unnamed_source` | "sources said", "officials said" without a name or office, «ذرائع» |
| `other` | anyone else |

### 3.3 Gold sample (human, no AI)

1. **Sample:** 60 articles from the verified events, 30 English and 30 Urdu, drawn with seed 42, stratified by outlet.
   20 of them (10 EN, 10 UR) go to **both** annotators for agreement; the other 40 are split between A and B.
2. **Who labels:** A and B, **not** the module builder, so the rules and prompt aren't tuned to one's own labels.
3. **Workbook:** one row per quote: `article_id, quote, speaker, speaker_type (drop-down), kind (direct|indirect), notes`.
   Build it with a small script modelled on `src/cleaning/frame_workbooks.py` (it already does the drop-downs and the
   Articles sheet), or in Excel by hand.
4. **Agreement:** on the 20 shared articles, match quotes between A and B (3.6 matching rule), then Cohen's kappa on
   `speaker_type` of the matched quotes. Resolve disagreements together → `data/cleaned/quotes_gold.csv`.
5. **Split:** 20 gold articles = dev (build and fix rules and prompt), 40 = test.

### 3.4 Method A: rules (`rules.py`), the baseline

Regular expressions for reporting patterns. Start with these and improve them on the dev articles:

```python
import re

EN_VERBS = r"(?:said|says|told|added|stated|claimed|warned|noted|insisted|maintained|announced)"
EN_PATTERNS = [
    # “…,” said Murad Ali Shah.   /   “…,” Murad Ali Shah said.
    re.compile(r"[“\"]([^”\"]{15,}?),?[”\"],?\s+" + EN_VERBS + r"\s+([A-Z][\w.'\- ]{2,60}?)[.,]"),
    re.compile(r"[“\"]([^”\"]{15,}?),?[”\"],?\s+([A-Z][\w.'\- ]{2,60}?)\s+" + EN_VERBS + r"[.,]"),
    # Murad Ali Shah said that ….   /   Murad Ali Shah said: “…”
    re.compile(r"([A-Z][\w.'\- ]{2,60}?)\s+" + EN_VERBS + r"(?:\s+that)?[:,]?\s+[“\"]?(.{15,}?)[”\"]?\."),
    # According to the ministry, …
    re.compile(r"[Aa]ccording to (?:the )?([\w.'\- ]{2,60}?),\s+(.{15,}?)\."),
]

UR_PATTERNS = [
    re.compile(r"((?:\S+\s){1,5}?)نے\s+(?:کہا|بتایا|کہا ہے|بتایا ہے)\s*(?:کہ)?\s*(.{10,}?)[۔\n]"),   # X نے کہا کہ …
    re.compile(r"((?:\S+\s){1,5}?)کا\s+کہنا\s+(?:تھا|ہے)\s+کہ\s+(.{10,}?)[۔\n]"),                    # X کا کہنا تھا کہ …
    re.compile(r"((?:\S+\s){1,5}?)کے\s+مطابق\s+(.{10,}?)[۔\n]"),                                     # X کے مطابق …
    re.compile(r"[\"«“]([^\"»”]{10,}?)[\"»”]"),                                                      # quoted text
]
```

- The captured speaker for Urdu is the 1–5 words before `نے` / `کا` / `کے`; strip leading words like «جبکہ», «تاہم», «اس موقع پر».
- **Speaker type by lexicon:** build `SPEAKER_LEXICON` (type → keywords in both languages), e.g.
  `government`: minister, prime minister, chief minister, spokesperson, «وزیر», «وزیراعظم», «وزیراعلیٰ», «ترجمان», «حکومت»;
  `police`: police, SSP, IG, Rescue 1122, «پولیس», «ریسکیو»; `military`: ISPR, army, «آئی ایس پی آر», «فوج»;
  `judiciary`: court, judge, justice, «عدالت», «جج», «چیف جسٹس»; `unnamed_source`: sources, officials, «ذرائع».
  Reuse the bilingual names in `src/cleaning/entities.py` for known people and organisations. No keyword → `other`.

### 3.5 Method B: LLM (`prompts.py`, `llm_quotes.py`), the main method

```python
PROMPT_VERSION = "quotes-v1"

SYSTEM = """You extract quotations from one news article (English or Urdu) and identify who said them.
<codebook>
... paste §3.2: what counts as a direct and indirect quote, what is not a quote, how to name the speaker,
    and the speaker-type table ...
</codebook>
Rules:
- List every direct and indirect quote, in the article's order. Copy the quoted words exactly as they appear
  in the article (do not translate).
- speaker: the name or office exactly as written in the article.
- speaker_type: decide by the role the article describes.
- If the article contains no quotes, return an empty list.
<examples>
... 2 short examples from the DEV gold articles (one English, one Urdu) ...
</examples>"""

SCHEMA = {
    "type": "object",
    "properties": {
        "quotes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "quote": {"type": "string"},
                    "speaker": {"type": "string"},
                    "speaker_type": {"type": "string", "enum": [
                        "government", "opposition", "military", "police", "judiciary", "citizen", "expert",
                        "business", "religious", "foreign", "unnamed_source", "other"]},
                    "kind": {"type": "string", "enum": ["direct", "indirect"]},
                },
                "required": ["quote", "speaker", "speaker_type", "kind"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["quotes"],
    "additionalProperties": False,
}
```

Call it with `ask(task="quotes", …)` exactly like Module 2. Quote lists are longer than frame answers: use
`max_tokens=8000`. Check that every returned quote really occurs in the article text (at least 60% of its words);
drop quotes that don't and count them as false positives.

### 3.6 Scoring (`evaluate.py`), on the 40 test gold articles

- **Matching rule:** a predicted quote matches a gold quote in the same article when they share ≥ 50% of the gold
  quote's words (after removing punctuation). Each gold quote matches at most one prediction (greedy, best overlap first).
- **Quote detection:** precision = matched / predicted; recall = matched / gold; F1.
- **Speaker accuracy:** among matched quotes, the predicted speaker equals the gold speaker or contains it, or the
  reverse (after lowercasing and removing titles like Mr, Dr, «جناب»).
- **Speaker-type accuracy and macro-F1** over matched quotes.
- Everything for rules vs LLM, and for English vs Urdu separately.

### 3.7 Voices comparison (`compare.py`): the research result

On all verified-event articles, with the best method:
1. quotes per article, per language and outlet (mean and median);
2. share of each speaker type per language (a table, `chi_square`) and per outlet;
3. **official** (government + military + police + judiciary) vs **non-official** (citizen + expert + opposition +
   business + religious) voices, per language;
4. the same without news-agency articles (0.7);
5. per event: who is quoted in English vs in Urdu coverage of the same event (figure);
6. two worked examples: the same event, the voices each language quotes.

### 3.8 Tests (`tests/test_quote_analysis.py`)

- each English and Urdu pattern finds the quote and speaker in a hand-written sentence, e.g.
  «وزیراعلیٰ سندھ مراد علی شاہ نے کہا کہ ذمہ داروں کو سزا دی جائے گی۔» → speaker contains «مراد علی شاہ»;
- the matching rule: 50% overlap matches, 40% doesn't; one gold quote never matches two predictions;
- lexicon: «پولیس ترجمان» → `police`.

**Done when:** the gold sample with agreement, the scores (rules vs LLM, EN/UR) and the voices comparison are
committed, and the tests pass.

---

## 4. Module 4: emphasized facts

**Owners:** all three (after Modules 2 and 3 are scored) · **Folder:** `src/fact_analysis/` · **Brief:** *"compares
their … emphasized facts"*.

### 4.1 What it must produce

`data/cleaned/facts.csv` (`article_id, event_id, fact, type, number, unit, source`), `outputs/fact_comparison.md` with
a table per event, the conflicting numbers, the manual check, and one showcase event.

### 4.2 Step 1: extract facts (`extract.py`)

Two sources, combined:
1. **Numbers and entities we already have:** `src.cleaning.entities.numbers(text)` and `entities(text, language)`.
   Free and exact, but without meaning ("16" could be anything).
2. **LLM fact list** (gives numbers their meaning):

```python
PROMPT_VERSION = "facts-v1"
SYSTEM = """List the key facts reported in one news article (English or Urdu). A fact is a concrete, checkable
statement: a number with its meaning, a cause, who is blamed, what an official did, when something happened.
Write each fact as a short English statement, even if the article is in Urdu. At most 10 facts, most important first.
type: casualties (dead, injured, missing), money (amounts, prices, losses), cause (why it happened),
blame (who is held responsible), official_response (arrests, inquiries, orders, compensation), timeline (dates, times),
other. number: the number as digits if the fact has one, else an empty string. unit: what the number counts
(people, rupees, floors, days ...), else an empty string."""

SCHEMA = {
    "type": "object",
    "properties": {"facts": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "fact": {"type": "string"},
            "type": {"type": "string", "enum": ["casualties", "money", "cause", "blame",
                                                "official_response", "timeline", "other"]},
            "number": {"type": "string"},
            "unit": {"type": "string"},
        },
        "required": ["fact", "type", "number", "unit"],
        "additionalProperties": False}}},
    "required": ["facts"],
    "additionalProperties": False,
}
```

Keep an LLM number only if that number also appears in the article (`numbers(text)`): this removes invented numbers.

### 4.3 Step 2: align facts within each event (`align.py`)

For each verified event, compare all facts of its articles:
- **Same fact:** same `type` and the same number (equal, or within 5% for money), **or** same type and word overlap
  of the two statements ≥ 0.5.
- Group matching facts; for each group record which languages and outlets reported it.

### 4.4 Step 3: compare (`compare.py`)

Per event and overall:
- facts reported **only in English**, **only in Urdu**, **in both**;
- **conflicting numbers:** same type (e.g. casualties), same or next day, different numbers, as a table with article
  ids, so a reader can check them;
- which fact **types** each language reports most (share of facts per type, `chi_square`).

### 4.5 Step 4: manual check

One person checks the aligned facts of **5 events** by hand (is each fact really in the article, are the matches
right?) and reports the error rate in `fact_comparison.md`.

### 4.6 Showcase

Use the Karachi building collapse (its verified event; PE_009 in the proposals): death toll updates, the extra floors,
arrests, the case filed. Show the same event's facts in English vs Urdu side by side.

**Done when:** `facts.csv`, the per-event comparison, the conflicting-numbers table, the manual check and the showcase
are committed.

---

## 5. Integration: results notebook, validation, report

### 5.1 Results notebook `notebooks/analysis_results.ipynb` (Muhammad Arslan)

Reads only the outputs of the modules; recomputes nothing expensive. Sections:
1. Data and gold standards (counts, kappa for events and frames, how disagreements were resolved)
2. Module 1: clustering scores table + what each signal adds + error analysis
3. Module 2: frame F1 (LLM vs baseline, EN/UR, vs human kappa) + framing comparison
4. Module 3: quote scores + voices comparison
5. Module 4: facts comparison + showcase
6. Validation of findings (5.2)
7. Limitations

### 5.2 Manual validation of findings (A and B): required by the brief

For each main claim in the results (expect 4–6 claims), e.g. "Urdu outlets use the human-interest frame more often
on the same events":
1. draw 20 articles that support the claim (seed 42);
2. a person reads each and marks whether it really supports the claim;
3. report "k of 20 confirmed" next to the claim. A claim below 14 of 20 is weakened or dropped.

Save the checks in `data/annotation/validation_checks.xlsx` and the summary in `outputs/validation.md`.

### 5.3 Limitations to state in the report

- 92.4% of articles fall in 24–30 Nov, so results describe one week of coverage;
- about a third of English articles are agency copy (robustness checks with and without them);
- English articles are about 2.4× longer on the same events;
- small gold sets, hence wide confidence intervals;
- the frame kappa level, and the LLM version (results are tied to `claude-opus-5-6` and the cached answers).

### 5.4 Report structure

Introduction · Data (collection, cleaning, EDA) · Annotation (codebooks, agreement) · Methods (Modules 1–4) ·
Evaluation (clustering scores, frame F1, quote scores) · Results (framing, voices, facts) · Validation · Limitations ·
Conclusion. Each module owner writes their Methods and Results section.

---

## 6. Working rules and definition of done

### 6.1 Rules

- **Never** modify `data/main_1000_articles.csv` or the cleaned data; write new files.
- **Tune on dev, report test once.** Write down in the report how many prompt versions and settings you tried.
- **Human labels are made by people only.** LLM output is always labelled as LLM output.
- **Commit `cache/llm/`**: the cached answers are the results; without them nobody can reproduce the scores.
- **Pull before you push** (`git pull`), work only in your module's folder, and never overwrite someone else's file.
- Run `python -m pytest -q` before every push; every scoring function has a test.

### 6.2 Definition of done (per module)

| Module | Done when |
|---|---|
| Shared code | `src/common/` exists with tests; `ask()` works and caches |
| 1 Event clustering | test-split scores for the final method + 3 baselines with CIs; error analysis; tests pass |
| 2 Frames | LLM + NLI baseline scored on test (macro-F1, EN/UR, kappa vs human); framing comparison with χ² and figures; tests pass |
| 3 Quotes | quote codebook; gold sample with agreement; rules vs LLM scored; voices comparison; tests pass |
| 4 Facts | facts extracted and aligned; per-event comparison; conflicting numbers; manual check; showcase |
| Integration | results notebook runs top to bottom; validation "k of 20" for every claim; report and slides |

### 6.3 Order of work

```
Day 1      shared code (0)            ─┐
Days 1–8   Module 1   Module 2   Module 3   (in parallel)
Days 9–12  Module 4 (all)   comparisons (2.7, 3.7)
Days 11–12 validation (5.2)
Days 13–14 results notebook, report, slides
```
