"""
Excel workbooks for the human event review (one per annotator, plus one for the team).

    python -m src.cleaning.annotation_workbooks            # build, never overwrites a filled workbook
    python -m src.cleaning.annotation_workbooks --force    # rebuild (erases labels already typed)

Writes to data/annotation/:
  * annotator_A.xlsx, annotator_B.xlsx: identical except the pre-filled `annotator` letter.
      Sheets: Instructions | 1_Pairs (150 blind EN-UR pairs) | 2_Review (515 rows, proposed_status
      removed so the machine's guess cannot anchor the annotator) | Articles (full cleaned text,
      one paragraph per row; every label row links to its article).
      Label columns have drop-down lists, so typos are impossible.
  * team_merges.xlsx: the 11 suggested merges, `decision` drop-down (merge | keep_separate).

The workbooks contain only data that already exists in data/cleaned/; no label is pre-filled.
compute_agreement.py reads the returned .xlsx files directly (see read_table).
"""

import argparse
import re
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.worksheet.datavalidation import DataValidation

from . import config as C
from .utils import is_blank, load_csv

ANNOTATION_DIR = C.DATA_DIR / "annotation"
PAIRS_SHEET, REVIEW_SHEET, ARTICLES_SHEET = "1_Pairs", "2_Review", "Articles"
MERGES_SHEET, ADJUDICATION_SHEET = "Merges", "Adjudication"

PAIR_LABELS = ["same_event", "different_event"]
REVIEW_LABELS = ["confirmed_same_event", "uncertain_needs_review", "different_events"]
MERGE_DECISIONS = ["merge", "keep_separate"]

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
LABEL_FILL = PatternFill("solid", fgColor="FFF2CC")      # yellow = you fill this
TITLE_FILL = PatternFill("solid", fgColor="D9E1F2")
WRAP = Alignment(wrap_text=True, vertical="top")
RTL = Alignment(wrap_text=True, vertical="top", horizontal="right", readingOrder=2)
LEAD_CHARS = 600


def read_table(path, sheet: str) -> pd.DataFrame:
    """Read an annotation table from .xlsx (the named sheet) or .csv, all columns as str."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        df = pd.read_excel(path, sheet_name=sheet, dtype=str)
        return df.map(lambda v: v.strip() if isinstance(v, str) else v)
    return load_csv(path)


def _safe(v):
    """Cell value: NaN -> empty, strip characters Excel cannot store."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    return ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v


def paragraphs(text) -> list[str]:
    return [p.strip() for p in re.split(r"\n+", text or "") if p.strip()]


def lead(text, n=LEAD_CHARS) -> str:
    """First paragraphs of the cleaned text, up to about n characters."""
    out = ""
    for p in paragraphs(text):
        out = f"{out}\n{p}".strip()
        if len(out) >= n:
            break
    return out if len(out) <= n + 200 else out[: n + 200].rsplit(" ", 1)[0] + " …"


def _header(ws, columns, widths, fill_cols=()):
    ws.append(columns)
    for i, col in enumerate(columns, 1):
        c = ws.cell(1, i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = LABEL_FILL if col in fill_cols else HEADER_FILL
        if col in fill_cols:
            c.font = Font(bold=True, color="000000")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = widths.get(col, 14)
    ws.freeze_panes = "B2"


def _dropdown(ws, columns, col, options, n_rows):
    if n_rows < 1:
        return
    letter = ws.cell(1, columns.index(col) + 1).column_letter
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Not allowed",
                        error="Choose a value from the list: " + ", ".join(options))
    ws.add_data_validation(dv)
    dv.add(f"{letter}2:{letter}{n_rows + 1}")
    for r in range(2, n_rows + 2):
        ws[f"{letter}{r}"].fill = LABEL_FILL


def _write_rows(ws, df, columns, rtl_cols=(), urdu_row=None):
    for _, row in df.iterrows():
        ws.append([_safe(row.get(c)) for c in columns])
        r = ws.max_row
        is_ur = urdu_row(row) if urdu_row else False
        for i, col in enumerate(columns, 1):
            ws.cell(r, i).alignment = RTL if (col in rtl_cols and (urdu_row is None or is_ur)) else WRAP
    ws.auto_filter.ref = ws.dimensions


def _articles_sheet(wb, clean, ids, hide_source=False):
    """Full cleaned text, one paragraph per row. Returns article_id -> row of its title line.
    hide_source: leave out outlet and URL (frame labelling is blind to the newspaper)."""
    ws = wb.create_sheet(ARTICLES_SHEET)
    _header(ws, ["article_id", "paragraph"], {"article_id": 12, "paragraph": 120})
    ws.freeze_panes = "A2"
    row_of = {}
    sub = clean[clean["article_id"].isin(ids)].sort_values("article_id")
    for a in sub.itertuples():
        ur = a.language == "Urdu"
        source = "" if hide_source else f"{a.outlet} | "
        tail = f"   [{a.publication_date or 'date unknown'}]" if hide_source else \
            f"   [{source}{a.publication_date or 'date unknown'} | {a.url}]"
        ws.append([a.article_id, _safe(f"{a.title}{tail}")])
        r = ws.max_row
        row_of[a.article_id] = r
        for col in (1, 2):
            ws.cell(r, col).fill = TITLE_FILL
            ws.cell(r, col).font = Font(bold=True)
        ws.cell(r, 2).alignment = RTL if ur else WRAP
        for p in paragraphs(a.text_clean):
            ws.append([a.article_id, _safe(p)])
            ws.cell(ws.max_row, 2).alignment = RTL if ur else WRAP
    return row_of


def _link(row_of, aid):
    r = row_of.get(aid)
    return f'=HYPERLINK("#{ARTICLES_SHEET}!A{r}","read full text")' if r else None


INSTRUCTIONS = [
    ("Event review workbook, annotator {who}", True),
    ("", False),
    ("Full guidelines with examples: outputs/event_annotation_guidelines.md (read §1 'What same event means' first).", False),
    ("Work ALONE. Do not look at the other annotator's workbook or discuss rows until both of you are finished.", False),
    ("", False),
    ("STEP 1: sheet 1_Pairs (150 rows, about 2.5 h). Do this BEFORE sheet 2_Review.", True),
    ("Each row is one English and one Urdu article. Read the lead (and 'read full text' if needed).", False),
    ("In the yellow column `label` choose same_event (same real happening: same incident, place, days) "
     "or different_event (anything else, even the same topic).", False),
    ("", False),
    ("STEP 2: sheet 2_Review (label all review_priority = 1 rows, 300 rows, about 5 h; priority 2 if time allows).", True),
    ("Rows are grouped by proposed_event_id. For each group first read the 2-3 rows at the top (highest similarity) "
     "and write in `notes` of the first row, in one line, which happening the event is.", False),
    ("Then for every row choose `human_status`: confirmed_same_event, uncertain_needs_review or different_events.", False),
    ("", False),
    ("RULES", True),
    ("Only type in the yellow columns (label / human_status / notes). Do not add, delete, rename or move rows or columns.", False),
    ("Sorting and filtering are fine. 'read full text' jumps to the article in sheet Articles; click the 2_Review tab to go back.", False),
    ("Save as .xlsx (Ctrl+S). If you use Google Sheets: File > Download > Microsoft Excel (.xlsx).", False),
    ("When finished, send the file to the person running the analysis. Do not upload it to GitHub before both annotators are done.", False),
]


def build_annotator_workbook(path, who, pairs, review, clean):
    wb = Workbook()
    ws = wb.active
    ws.title = "Instructions"
    ws.column_dimensions["A"].width = 130
    for text, bold in INSTRUCTIONS:
        ws.append([text.format(who=who)])
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True)
        if bold:
            ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)

    ids = set(pairs["article_id_en"]) | set(pairs["article_id_ur"]) | set(review["article_id"])
    wp = wb.create_sheet(PAIRS_SHEET)
    wr = wb.create_sheet(REVIEW_SHEET)
    row_of = _articles_sheet(wb, clean, ids)
    text = dict(zip(clean["article_id"], clean["text_clean"]))

    p = pairs.copy()
    p["lead_en"] = p["article_id_en"].map(lambda a: lead(text.get(a)))
    p["lead_ur"] = p["article_id_ur"].map(lambda a: lead(text.get(a)))
    p["full_text_en"] = p["article_id_en"].map(lambda a: _link(row_of, a))
    p["full_text_ur"] = p["article_id_ur"].map(lambda a: _link(row_of, a))
    p["label"], p["annotator"], p["notes"] = None, who, None
    pcols = ["pair_id", "label", "notes", "title_en", "lead_en", "full_text_en", "title_ur", "lead_ur", "full_text_ur",
             "article_id_en", "outlet_en", "date_en", "article_id_ur", "outlet_ur", "date_ur", "annotator"]
    _header(wp, pcols, {"pair_id": 9, "label": 17, "notes": 24, "title_en": 30, "lead_en": 55, "full_text_en": 12,
                        "title_ur": 30, "lead_ur": 55, "full_text_ur": 12}, fill_cols={"label", "notes"})
    _write_rows(wp, p, pcols, rtl_cols={"title_ur", "lead_ur"})
    _dropdown(wp, pcols, "label", PAIR_LABELS, len(p))

    rv = review.drop(columns=["proposed_status"]).copy()   # blind: the machine's guess is not shown
    rv["_prio"] = pd.to_numeric(rv["review_priority"], errors="coerce")
    rv["_cos"] = pd.to_numeric(rv["mean_cosine_to_event"], errors="coerce")
    rv = rv.sort_values(["_prio", "proposed_event_id", "_cos"], ascending=[True, True, False])
    rv["lead"] = rv["article_id"].map(lambda a: lead(text.get(a)))
    rv["full_text"] = rv["article_id"].map(lambda a: _link(row_of, a))
    rv["human_status"], rv["annotator"], rv["notes"] = None, who, None
    rcols = ["proposed_event_id", "review_priority", "human_status", "notes", "proposed_event_description", "article_id",
             "outlet", "language", "publication_date", "title", "lead", "full_text", "key_evidence",
             "mean_cosine_to_event", "proposed_by", "annotator"]
    _header(wr, rcols, {"proposed_event_id": 11, "review_priority": 9, "human_status": 24, "notes": 24,
                        "proposed_event_description": 34, "article_id": 10, "title": 32, "lead": 55, "full_text": 12,
                        "key_evidence": 28}, fill_cols={"human_status", "notes"})
    _write_rows(wr, rv, rcols, rtl_cols={"title", "lead"}, urdu_row=lambda r: r["language"] == "Urdu")
    _dropdown(wr, rcols, "human_status", REVIEW_LABELS, len(rv))
    wr.freeze_panes = "C2"
    wb.save(path)


def build_merges_workbook(path, merges):
    wb = Workbook()
    ws = wb.active
    ws.title = MERGES_SHEET
    m = merges.copy()
    m["decision"] = None
    cols = ["proposed_event_id", "merge_into", "decision", "notes", "description_a", "description_b", "date_range_a",
            "date_range_b", "english_a", "urdu_a", "english_b", "urdu_b", "merged_meets_balance_rule",
            "mean_cosine_between", "shared_key_anchors"]
    _header(ws, cols, {"description_a": 45, "description_b": 45, "decision": 16, "notes": 28, "shared_key_anchors": 30},
            fill_cols={"decision", "notes"})
    _write_rows(ws, m, cols)
    _dropdown(ws, cols, "decision", MERGE_DECISIONS, len(m))
    wb.save(path)


def build_adjudication_workbook(path, disagreements: pd.DataFrame, clean: pd.DataFrame | None = None):
    """One row per review-sheet disagreement; the team fills `adjudicated_status` together."""
    d = disagreements.copy()
    if clean is not None:
        text = dict(zip(clean["article_id"], clean["text_clean"]))
        d["lead"] = d["article_id"].map(lambda a: lead(text.get(a)))
    d["adjudicated_status"] = None
    cols = [c for c in ["proposed_event_id", "article_id", "adjudicated_status", "human_status_a", "human_status_b",
                        "notes_a", "notes_b", "proposed_event_description", "outlet", "language", "publication_date",
                        "title", "lead"] if c in d.columns]
    wb = Workbook()
    ws = wb.active
    ws.title = ADJUDICATION_SHEET
    _header(ws, cols, {"adjudicated_status": 24, "human_status_a": 22, "human_status_b": 22, "notes_a": 24, "notes_b": 24,
                       "proposed_event_description": 34, "title": 32, "lead": 55}, fill_cols={"adjudicated_status"})
    _write_rows(ws, d, cols, rtl_cols={"title", "lead"}, urdu_row=lambda r: r.get("language") == "Urdu")
    _dropdown(ws, cols, "adjudicated_status", REVIEW_LABELS, len(d))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def main(force=False, out_dir=None):
    out = Path(out_dir) if out_dir else ANNOTATION_DIR
    out.mkdir(parents=True, exist_ok=True)
    pairs = load_csv(C.CLEAN_DIR / "event_pair_sample_blind.csv")
    review = load_csv(C.CLEAN_DIR / "event_review_sheet.csv")
    merges = load_csv(C.CLEAN_DIR / "proposed_event_merges.csv")
    clean = load_csv(C.CLEAN_DIR / "articles_clean_v2.csv")
    clean = clean[clean["text_clean"].map(lambda s: not is_blank(s))]
    jobs = [(out / "annotator_A.xlsx", lambda p: build_annotator_workbook(p, "A", pairs, review, clean)),
            (out / "annotator_B.xlsx", lambda p: build_annotator_workbook(p, "B", pairs, review, clean)),
            (out / "team_merges.xlsx", lambda p: build_merges_workbook(p, merges))]
    for path, build in jobs:
        if path.exists() and not force:
            print(f"kept   {path} (exists; may contain labels; use --force to rebuild)")
            continue
        build(path)
        print(f"wrote  {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite existing workbooks (erases typed labels)")
    ap.add_argument("--out-dir")
    a = ap.parse_args()
    main(force=a.force, out_dir=a.out_dir)
