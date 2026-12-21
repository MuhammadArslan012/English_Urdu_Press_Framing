"""
Frame annotation workbooks (one per annotator) and frame agreement.

Codebook: outputs/frame_annotation_guidelines.md (Semetko & Valkenburg generic frames + none).

    python -m src.cleaning.frame_workbooks build --sample main                  # the workbooks the team labels
    python -m src.cleaning.frame_workbooks agree --sample main --checkpoint     # early check after rows 1-30
    python -m src.cleaning.frame_workbooks agree --sample main                  # kappa + adjudication workbook
    (--sample pilot still builds the 30-article pilot; the team skipped it and labels the main sample directly)

Build writes data/annotation/frames_<sample>_A.xlsx and frames_<sample>_B.xlsx: sheets Instructions | Frames |
Articles. The newspaper's name and URL are hidden (labelling is blind to the outlet); language is visible.
Never overwrites an existing workbook without --force.

Pilot sample (seed 42): 15 English + 15 Urdu articles (Dawn 8, Tribune 7, Jang 7, Daily Express 8), in the date
window, sampling_role = background, not in the event review sheet (so never part of a verified event), 60-700 words,
spread over topics, excluding the articles used as examples in the guidelines.
Main sample (MAIN_TARGET = 280, built before event verification so labelling can start right after the pilot):
  * part "event_proposal": every priority-1 review-sheet article the machine linked to a proposed event
    (proposed_status confirmed or uncertain); verified events can only come from proposals, and nearly all from these;
  * part "random": a random top-up from the other in-window background articles (60-1000 words), filling each
    language up to MAIN_TARGET/2 and spread evenly over its two outlets, so per-frame F1 has enough examples.
  Pilot articles and the guideline examples are excluded. Both annotators label a shared random MAIN_SHARED
  (stratified by language and part; for agreement) and the rest is split between A and B.

Agree reads both filled workbooks, reports Cohen's kappa on dominant_frame (outputs/frame_<sample>_agreement.md /
.json), and writes data/annotation/frames_<sample>_adjudication.xlsx for the disagreements (never overwritten).
With --adjudication it also writes data/cleaned/frame_gold_<sample>.csv: the final human labels.
"""

import argparse
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from sklearn.metrics import cohen_kappa_score, confusion_matrix

from . import config as C
from .annotation_workbooks import (ANNOTATION_DIR, RTL, WRAP, _articles_sheet, _dropdown, _header, _link,
                                   _write_rows, lead, read_table)
from .utils import is_blank, load_csv, save_csv

FRAMES = ["conflict", "human_interest", "economic", "responsibility", "morality", "none"]
SECONDARY = [f for f in FRAMES if f != "none"]
FRAMES_SHEET, ADJ_SHEET = "Frames", "Adjudication"
GUIDELINE_EXAMPLES = {"M0650", "M0198", "M0003", "M0224", "M0645"}
PILOT_QUOTA = {"Dawn": 8, "The Express Tribune": 7, "Jang": 7, "Daily Express": 8}
PILOT_WORDS = (60, 700)
MAIN_SHARED = 150
MAIN_TARGET = 280
RANDOM_WORDS = (60, 1000)
FRAME_LEAD_CHARS = 900

INSTRUCTIONS = [
    ("Frame annotation workbook ({sample}), annotator {who}", True),
    ("", False),
    ("Codebook with definitions, test questions and real examples: outputs/frame_annotation_guidelines.md. "
     "Read it fully before you start; keep the Quick reference (section 8) next to you.", False),
    ("Work ALONE. No ChatGPT, Claude or other AI tool, and no machine translation: your labels are the yardstick "
     "the AI is measured against.", False),
    ("", False),
    ("ORDER: work from row 1 downwards. Rows 1-150 are the same articles, in the same order, for both annotators "
     "(in_agreement_set = yes); the remaining rows are yours alone.", True),
    ("CHECKPOINT: when you reach row 30, stop and send your workbook. The team meets once to compare rows 1-30 "
     "(codebook section 7, step 2), then you continue from row 31.", True),
    ("", False),
    ("For every row in sheet Frames:", True),
    ("1. Read the title and lead; click 'read full text' and read the article (at least the first half).", False),
    ("2. Answer the test questions of each frame in your head (codebook section 2).", False),
    ("3. dominant_frame (yellow, drop-down): the frame the headline and first paragraphs put in front: "
     "conflict, human_interest, economic, responsibility, morality, or none (plain facts, no angle).", False),
    ("4. secondary_frame (optional): a second frame clearly present but less important. Leave empty if none.", False),
    ("5. notes: required when unsure, e.g. 'unsure: conflict or responsibility'.", False),
    ("", False),
    ("The newspaper's name is hidden on purpose. Judge English and Urdu articles by the same rules.", False),
    ("Only type in the yellow columns; do not add, delete, rename or move rows or columns. Sorting is fine.", False),
    ("Save as .xlsx and send it to the person running the analysis. Do not upload it to GitHub before both "
     "annotators are done.", False),
]


def pilot_sample(clean: pd.DataFrame, review: pd.DataFrame, seed=C.RANDOM_SEED) -> pd.DataFrame:
    wc = pd.to_numeric(clean["word_count"], errors="coerce")
    pool = clean[(clean["sampling_role"] == "background") & (clean["in_window"] == "True")
                 & ~clean["article_id"].isin(review["article_id"]) & ~clean["article_id"].isin(GUIDELINE_EXAMPLES)
                 & wc.between(*PILOT_WORDS)].copy()
    pool = pool.sample(frac=1, random_state=seed)
    # spread over topics: within each outlet take the first article of each topic, then the second, ...
    pool["_rank"] = pool.groupby(["outlet", "domain_category"], dropna=False).cumcount()
    picks = []
    for outlet, n in PILOT_QUOTA.items():
        g = pool[pool["outlet"] == outlet].sort_values("_rank", kind="stable")
        if len(g) < n:
            raise ValueError(f"pilot: only {len(g)} eligible {outlet} articles, need {n}")
        picks.append(g.head(n))
    out = pd.concat(picks).sample(frac=1, random_state=seed)   # mixed order: languages and outlets interleaved
    return out.drop(columns="_rank").reset_index(drop=True)


def main_sample(clean: pd.DataFrame, review: pd.DataFrame, exclude: set, seed=C.RANDOM_SEED) -> pd.DataFrame:
    p1 = review[(review["review_priority"] == "1") & (review["proposed_status"] != "different_events")]
    ev = clean[clean["article_id"].isin(p1["article_id"]) & ~clean["article_id"].isin(exclude | GUIDELINE_EXAMPLES)]
    ev = ev.assign(part="event_proposal")
    wc = pd.to_numeric(clean["word_count"], errors="coerce")
    pool = clean[(clean["sampling_role"] == "background") & (clean["in_window"] == "True")
                 & ~clean["article_id"].isin(review["article_id"]) & ~clean["article_id"].isin(exclude | GUIDELINE_EXAMPLES)
                 & wc.between(*RANDOM_WORDS)].sample(frac=1, random_state=seed)
    picks = []
    for lang, g in pool.groupby("language"):
        need = max(0, MAIN_TARGET // 2 - int((ev["language"] == lang).sum()))
        outlets = sorted(g["outlet"].unique())
        g = g.assign(_k=g.groupby("outlet").cumcount()).sort_values(["_k", "outlet"], kind="stable")  # alternate outlets
        if len(g) < need:
            raise ValueError(f"main: only {len(g)} eligible {lang} articles for the top-up, need {need}")
        picks.append(g.head(need).drop(columns="_k"))
    out = pd.concat([ev] + [x.assign(part="random") for x in picks])
    return out.sample(frac=1, random_state=seed).reset_index(drop=True)


def main_assignment(arts: pd.DataFrame, seed=C.RANDOM_SEED):
    """article ids for A and for B. All shared if <= MAIN_SHARED, else shared sample + the rest split."""
    ids = arts.sample(frac=1, random_state=seed)
    if len(ids) <= MAIN_SHARED:
        return list(ids["article_id"]), list(ids["article_id"]), set(ids["article_id"])
    strata = [c for c in ["language", "part"] if c in ids]
    shared = (ids.groupby(strata, group_keys=False)
                 .apply(lambda g: g.head(round(MAIN_SHARED * len(g) / len(ids)))))
    if len(shared) != MAIN_SHARED:   # rounding: fix up to exactly MAIN_SHARED
        extra = ids[~ids["article_id"].isin(shared["article_id"])]
        shared = pd.concat([shared, extra]).head(MAIN_SHARED) if len(shared) < MAIN_SHARED else shared.head(MAIN_SHARED)
    shared = ids[ids["article_id"].isin(shared["article_id"])]   # random order, languages mixed (not grouped)
    rest = ids[~ids["article_id"].isin(shared["article_id"])]
    a = list(shared["article_id"]) + list(rest["article_id"].iloc[0::2])
    b = list(shared["article_id"]) + list(rest["article_id"].iloc[1::2])
    return a, b, set(shared["article_id"])


def build_frame_workbook(path, who, sample_name, articles: pd.DataFrame, shared: set | None = None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Instructions"
    ws.column_dimensions["A"].width = 130
    for text, bold in INSTRUCTIONS:
        ws.append([text.format(who=who, sample=sample_name)])
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True)
        if bold:
            ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
    wf = wb.create_sheet(FRAMES_SHEET)
    row_of = _articles_sheet(wb, articles, set(articles["article_id"]), hide_source=True)
    f = articles[["article_id", "language", "title"]].copy()
    f.insert(0, "row", range(1, len(f) + 1))
    f["lead"] = articles["text_clean"].map(lambda t: lead(t, FRAME_LEAD_CHARS)).values
    f["full_text"] = f["article_id"].map(lambda a: _link(row_of, a))
    f["dominant_frame"], f["secondary_frame"], f["notes"], f["annotator"] = None, None, None, who
    if shared is not None:
        f["in_agreement_set"] = f["article_id"].isin(shared).map({True: "yes", False: "no"})
    cols = ["row", "article_id", "dominant_frame", "secondary_frame", "notes", "language", "title", "lead",
            "full_text", "annotator"] + (["in_agreement_set"] if shared is not None else [])
    _header(wf, cols, {"row": 6, "article_id": 10, "dominant_frame": 18, "secondary_frame": 18, "notes": 28,
                       "language": 9, "title": 34, "lead": 70, "full_text": 12},
            fill_cols={"dominant_frame", "secondary_frame", "notes"})
    _write_rows(wf, f, cols, rtl_cols={"title", "lead"}, urdu_row=lambda r: r["language"] == "Urdu")
    _dropdown(wf, cols, "dominant_frame", FRAMES, len(f))
    _dropdown(wf, cols, "secondary_frame", SECONDARY, len(f))
    wf.freeze_panes = "C2"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def build(sample="pilot", force=False, out_dir=None):
    out = Path(out_dir) if out_dir else ANNOTATION_DIR
    clean = load_csv(C.CLEAN_DIR / "articles_clean_v2.csv")
    clean = clean[clean["text_clean"].map(lambda s: not is_blank(s))]
    if sample == "pilot":
        arts = pilot_sample(clean, load_csv(C.CLEAN_DIR / "event_review_sheet.csv"))
        sets = {"A": (arts, None), "B": (arts, None)}
        save_csv(arts[["article_id", "outlet", "language", "domain_category", "word_count"]],
                 C.CLEAN_DIR / "frame_pilot_sample.csv")
    else:
        review = load_csv(C.CLEAN_DIR / "event_review_sheet.csv")
        # the pilot was dropped (main labelling starts directly), but its articles were excluded when the main sample
        # was drawn; pilot_sample is deterministic, so recomputing it keeps the main sample reproducible
        pilot = set(pilot_sample(clean, review)["article_id"])
        arts = main_sample(clean, review, pilot)
        a_ids, b_ids, shared = main_assignment(arts)
        arts["in_agreement_set"] = arts["article_id"].isin(shared)
        arts["assigned_to"] = arts["article_id"].map(
            lambda x: "A+B" if x in shared else ("A" if x in set(a_ids) else "B"))
        save_csv(arts[["article_id", "outlet", "language", "domain_category", "word_count", "part",
                       "in_agreement_set", "assigned_to"]], C.CLEAN_DIR / "frame_main_sample.csv")
        idx = arts.set_index("article_id")
        sets = {"A": (idx.loc[a_ids].reset_index(), shared), "B": (idx.loc[b_ids].reset_index(), shared)}
    for who, (arts, shared) in sets.items():
        path = out / f"frames_{sample}_{who}.xlsx"
        if path.exists() and not force:
            print(f"kept   {path} (exists; may contain labels; use --force to rebuild)")
            continue
        build_frame_workbook(path, who, sample, arts, shared)
        print(f"wrote  {path}  ({len(arts)} articles)")


# ── agreement ────────────────────────────────────────────────────────────────

def _check(series, allowed, name):
    bad = sorted(set(series.dropna()) - set(allowed) - {""})
    if bad:
        raise ValueError(f"{name}: unexpected labels {bad}; allowed {allowed}")


def frame_agreement(a: pd.DataFrame, b: pd.DataFrame):
    m = a.merge(b[["article_id", "dominant_frame", "secondary_frame", "notes"]], on="article_id", suffixes=("_a", "_b"))
    m = m[~m["dominant_frame_a"].map(is_blank) & ~m["dominant_frame_b"].map(is_blank)].copy()
    for col in ["dominant_frame_a", "dominant_frame_b"]:
        _check(m[col], FRAMES, col)
    for col in ["secondary_frame_a", "secondary_frame_b"]:
        _check(m[col], SECONDARY, col)
    ya, yb = list(m["dominant_frame_a"]), list(m["dominant_frame_b"])
    res = {"articles_labelled_by_both": len(m),
           "kappa_dominant_frame": (1.0 if len(set(ya) | set(yb)) == 1 else round(float(cohen_kappa_score(ya, yb)), 4))
           if len(m) >= 2 else None,
           "raw_agreement": round(float((m["dominant_frame_a"] == m["dominant_frame_b"]).mean()), 4) if len(m) else None}
    # lenient: A's dominant is one of B's two frames and vice versa
    sets_a = m[["dominant_frame_a", "secondary_frame_a"]].apply(lambda r: {x for x in r if not is_blank(x)}, axis=1)
    sets_b = m[["dominant_frame_b", "secondary_frame_b"]].apply(lambda r: {x for x in r if not is_blank(x)}, axis=1)
    res["lenient_agreement_dominant_in_other_two"] = round(float(pd.Series(
        [(r.dominant_frame_a in sb) and (r.dominant_frame_b in sa) for r, sa, sb in zip(m.itertuples(), sets_a, sets_b)]
    ).mean()), 4) if len(m) else None
    res["label_counts_a"] = m["dominant_frame_a"].value_counts().to_dict()
    res["label_counts_b"] = m["dominant_frame_b"].value_counts().to_dict()
    if len(m):
        cm = confusion_matrix(ya, yb, labels=FRAMES)
        res["confusion_rows_A_cols_B"] = {f: dict(zip(FRAMES, map(int, row))) for f, row in zip(FRAMES, cm)}
    return res, m


def build_frame_adjudication(path, dis: pd.DataFrame, clean: pd.DataFrame):
    text = dict(zip(clean["article_id"], clean["text_clean"]))
    d = dis.copy()
    d["lead"] = d["article_id"].map(lambda a: lead(text.get(a), FRAME_LEAD_CHARS))
    d["final_dominant_frame"], d["final_secondary_frame"] = None, None
    cols = ["article_id", "final_dominant_frame", "final_secondary_frame", "dominant_frame_a", "dominant_frame_b",
            "secondary_frame_a", "secondary_frame_b", "notes_a", "notes_b", "language", "title", "lead"]
    wb = Workbook()
    ws = wb.active
    ws.title = ADJ_SHEET
    _header(ws, cols, {"final_dominant_frame": 20, "final_secondary_frame": 20, "notes_a": 24, "notes_b": 24,
                       "title": 32, "lead": 70}, fill_cols={"final_dominant_frame", "final_secondary_frame"})
    _write_rows(ws, d, cols, rtl_cols={"title", "lead"}, urdu_row=lambda r: r["language"] == "Urdu")
    _dropdown(ws, cols, "final_dominant_frame", FRAMES, len(d))
    _dropdown(ws, cols, "final_secondary_frame", SECONDARY, len(d))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def agree(sample="pilot", workbook_a=None, workbook_b=None, adjudication=None, write=True, checkpoint=False):
    """checkpoint=True: an early check on the rows both have labelled so far. Writes only
    outputs/frame_<sample>_checkpoint.md/.json: no adjudication workbook, no gold labels."""
    wa = workbook_a or ANNOTATION_DIR / f"frames_{sample}_A.xlsx"
    wb_ = workbook_b or ANNOTATION_DIR / f"frames_{sample}_B.xlsx"
    a, b = read_table(wa, FRAMES_SHEET), read_table(wb_, FRAMES_SHEET)
    report, m = frame_agreement(a, b)
    dis = m[m["dominant_frame_a"] != m["dominant_frame_b"]]
    report["disagreements"] = len(dis)

    gold = None
    if adjudication:
        adj = read_table(adjudication, ADJ_SHEET)
        _check(adj["final_dominant_frame"], FRAMES, "final_dominant_frame")
        _check(adj["final_secondary_frame"], SECONDARY, "final_secondary_frame")
        fd = dict(zip(adj["article_id"], adj["final_dominant_frame"]))
        fs = dict(zip(adj["article_id"], adj["final_secondary_frame"]))
        g = m.copy()
        agreed = g["dominant_frame_a"] == g["dominant_frame_b"]
        g["gold_dominant_frame"] = g["dominant_frame_a"].where(agreed, g["article_id"].map(fd))
        # secondary: kept when both agree on it, else the adjudicated value (if any)
        same_sec = g["secondary_frame_a"].fillna("") == g["secondary_frame_b"].fillna("")
        g["gold_secondary_frame"] = g["secondary_frame_a"].where(agreed & same_sec, g["article_id"].map(fs))
        report["unresolved_after_adjudication"] = int(g["gold_dominant_frame"].map(is_blank).sum())
        gold = g[["article_id", "language", "gold_dominant_frame", "gold_secondary_frame",
                  "dominant_frame_a", "dominant_frame_b"]]

    if write and checkpoint:
        name = f"frame_{sample}_checkpoint"
        (C.OUTPUTS_DIR / f"{name}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        (C.OUTPUTS_DIR / f"{name}.md").write_text("\n".join(
            [f"# Frame annotation checkpoint ({sample})", "", "Early agreement on the rows both annotators have labelled "
             "so far. Generated by `src/cleaning/frame_workbooks.py agree --checkpoint`.", "", "```json",
             json.dumps(report, indent=2, default=str), "```", ""]), encoding="utf-8")
    elif write:
        out_json = C.OUTPUTS_DIR / f"frame_{sample}_agreement.json"
        out_json.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        (C.OUTPUTS_DIR / f"frame_{sample}_agreement.md").write_text("\n".join(
            [f"# Frame annotation agreement ({sample})", "", "Generated by `src/cleaning/frame_workbooks.py agree`.",
             "Kappa >= 0.60 is usually read as substantial agreement.", "", "```json",
             json.dumps(report, indent=2, default=str), "```", ""]), encoding="utf-8")
        adj_path = ANNOTATION_DIR / f"frames_{sample}_adjudication.xlsx"
        if len(dis) and not adjudication and not adj_path.exists():
            build_frame_adjudication(adj_path, dis, load_csv(C.CLEAN_DIR / "articles_clean_v2.csv"))
            print(f"wrote {adj_path}: {len(dis)} disagreements to resolve together")
        elif len(dis) and adj_path.exists() and not adjudication:
            print(f"kept {adj_path} (exists; not overwritten). Pass it with --adjudication.")
        if gold is not None:
            save_csv(gold, C.CLEAN_DIR / f"frame_gold_{sample}.csv")
    print(json.dumps(report, indent=2, default=str))
    return report, gold


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "agree"])
    ap.add_argument("--sample", choices=["pilot", "main"], default="pilot")
    ap.add_argument("--force", action="store_true", help="build: overwrite existing workbooks (erases labels)")
    ap.add_argument("--workbook-a")
    ap.add_argument("--workbook-b")
    ap.add_argument("--adjudication", help="agree: filled frames_<sample>_adjudication.xlsx")
    ap.add_argument("--checkpoint", action="store_true",
                    help="agree: early check on the rows labelled so far; writes only the checkpoint report")
    a = ap.parse_args()
    if a.command == "build":
        build(a.sample, force=a.force)
    else:
        agree(a.sample, a.workbook_a, a.workbook_b, a.adjudication, checkpoint=a.checkpoint)
