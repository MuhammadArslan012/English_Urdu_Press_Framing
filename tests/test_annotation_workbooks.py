"""Excel annotation workbooks: built from small synthetic tables, filled like an annotator would, read back."""

import openpyxl
import pandas as pd
import pytest

from src.cleaning import annotation_workbooks as AW
from src.cleaning import compute_agreement as CA

CLEAN = pd.DataFrame({
    "article_id": ["E1", "E2", "U1", "U2"],
    "title": ["Blast in Peshawar", "Wheat price up", "پشاور دھماکا", "گندم مہنگی"],
    "language": ["English", "English", "Urdu", "Urdu"],
    "outlet": ["Dawn", "Dawn", "Jang", "Jang"],
    "publication_date": ["2026-11-25"] * 4,
    "url": ["u"] * 4,
    "text_clean": ["First para.\nSecond para.", "Wheat.\x01", "پہلا پیرا۔\nدوسرا۔", "گندم۔"],
})
PAIRS = pd.DataFrame({"pair_id": ["P1", "P2"], "article_id_en": ["E1", "E2"], "outlet_en": ["Dawn"] * 2,
                      "date_en": ["2026-11-25"] * 2, "title_en": ["Blast in Peshawar", "Wheat price up"],
                      "article_id_ur": ["U1", "U1"], "outlet_ur": ["Jang"] * 2, "date_ur": ["2026-11-25"] * 2,
                      "title_ur": ["پشاور دھماکا"] * 2, "label": [None] * 2, "annotator": [None] * 2, "notes": [None] * 2})
REVIEW = pd.DataFrame({"proposed_event_id": ["PE_001"] * 4, "proposed_event_description": ["Blast"] * 4,
                       "article_id": ["E1", "E2", "U1", "U2"], "outlet": CLEAN["outlet"], "language": CLEAN["language"],
                       "title": CLEAN["title"], "publication_date": CLEAN["publication_date"], "key_evidence": ["x"] * 4,
                       "mean_cosine_to_event": ["0.9", "0.8", "0.88", "0.7"],
                       "proposed_status": ["confirmed_same_event"] * 4, "review_priority": ["1"] * 4,
                       "proposed_by": ["auto_e5_anchors"] * 4, "human_status": [None] * 4, "annotator": [None] * 4,
                       "notes": [None] * 4})


def _fill(path, sheet, col_name, values):
    wb = openpyxl.load_workbook(path)
    ws = wb[sheet]
    header = [c.value for c in ws[1]]
    ids = header.index("article_id" if sheet == AW.REVIEW_SHEET else "pair_id") + 1
    col = header.index(col_name) + 1
    for r in range(2, ws.max_row + 1):
        ws.cell(r, col).value = values[ws.cell(r, ids).value]
    wb.save(path)


def test_workbook_is_blind_has_dropdowns_and_links(tmp_path):
    p = tmp_path / "a.xlsx"
    AW.build_annotator_workbook(p, "A", PAIRS, REVIEW, CLEAN)
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["Instructions", AW.PAIRS_SHEET, AW.REVIEW_SHEET, AW.ARTICLES_SHEET]
    review_header = [c.value for c in wb[AW.REVIEW_SHEET][1]]
    assert "proposed_status" not in review_header            # the machine's guess is hidden
    assert len(wb[AW.REVIEW_SHEET].data_validations.dataValidation) == 1
    assert len(wb[AW.PAIRS_SHEET].data_validations.dataValidation) == 1
    link = wb[AW.REVIEW_SHEET].cell(2, review_header.index("full_text") + 1).value
    assert link.startswith('=HYPERLINK("#Articles!A')
    # every article: one title row + one row per paragraph; control character removed
    paras = [c.value for c in wb[AW.ARTICLES_SHEET]["B"]][1:]
    assert len(paras) == 4 + 6 and "Wheat." in paras and not any("\x01" in str(v) for v in paras)
    # no label is pre-filled
    assert AW.read_table(p, AW.REVIEW_SHEET)["human_status"].isna().all()


def test_filled_workbooks_feed_compute_agreement(tmp_path):
    for who in "AB":
        AW.build_annotator_workbook(tmp_path / f"{who}.xlsx", who, PAIRS, REVIEW, CLEAN)
    same = {"E1": "confirmed_same_event", "E2": "different_events", "U1": "confirmed_same_event"}
    _fill(tmp_path / "A.xlsx", AW.REVIEW_SHEET, "human_status", {**same, "U2": "confirmed_same_event"})
    _fill(tmp_path / "B.xlsx", AW.REVIEW_SHEET, "human_status", {**same, "U2": "different_events"})
    _fill(tmp_path / "A.xlsx", AW.PAIRS_SHEET, "label", {"P1": "same_event", "P2": "different_event"})
    _fill(tmp_path / "B.xlsx", AW.PAIRS_SHEET, "label", {"P1": "same_event", "P2": "different_event"})
    pairs_full = PAIRS.assign(proposed_label=["same_event", "different_event"], stratum=["A", "D"],
                              annotator_1_label="", annotator_2_label="")
    pairs_full.to_csv(tmp_path / "pairs.csv", index=False, encoding="utf-8-sig")
    a, b = str(tmp_path / "A.xlsx"), str(tmp_path / "B.xlsx")
    rep, ver = CA.main(a, b, pairs_path=tmp_path / "pairs.csv", pairs_blind_1=a, pairs_blind_2=b, write=False)
    assert rep["review_sheet"]["rows_labelled_by_both"] == 4
    assert rep["pair_sample"]["raw_agreement"] == 1.0
    assert rep["unresolved_disagreements"] == 1              # U2
    assert rep["verified_events"] == 0                       # only 1 Urdu confirmed: fails 2 EN + 2 UR anyway

    # adjudication workbook round trip
    _, m = CA.sheet_agreement(AW.read_table(a, AW.REVIEW_SHEET), AW.read_table(b, AW.REVIEW_SHEET))
    adj = tmp_path / "adj.xlsx"
    AW.build_adjudication_workbook(adj, m[m.human_status_a != m.human_status_b], CLEAN)
    wb = openpyxl.load_workbook(adj)
    ws = wb.active
    ws.cell(2, [c.value for c in ws[1]].index("adjudicated_status") + 1).value = "confirmed_same_event"
    wb.save(adj)
    rep2, _ = CA.main(a, b, write=False, adjudication_path=adj)
    assert rep2["unresolved_disagreements"] == 0 and rep2["adjudicated_rows"] == 1


def test_bad_label_in_workbook_is_rejected(tmp_path):
    for who in "AB":
        AW.build_annotator_workbook(tmp_path / f"{who}.xlsx", who, PAIRS, REVIEW, CLEAN)
    _fill(tmp_path / "A.xlsx", AW.REVIEW_SHEET, "human_status", {k: "same" for k in CLEAN["article_id"]})
    _fill(tmp_path / "B.xlsx", AW.REVIEW_SHEET, "human_status", {k: "different_events" for k in CLEAN["article_id"]})
    with pytest.raises(ValueError):
        CA.main(str(tmp_path / "A.xlsx"), str(tmp_path / "B.xlsx"), write=False)


def test_builder_never_overwrites_filled_workbooks(tmp_path, monkeypatch):
    marker = tmp_path / "annotator_A.xlsx"
    marker.write_bytes(b"filled")
    monkeypatch.setattr(AW, "load_csv", lambda p: {"event_pair_sample_blind.csv": PAIRS,
                                                   "event_review_sheet.csv": REVIEW,
                                                   "articles_clean_v2.csv": CLEAN}.get(p.name, pd.DataFrame(
                                                       columns=["proposed_event_id", "merge_into", "decision"])))
    AW.main(out_dir=tmp_path)
    assert marker.read_bytes() == b"filled"
    assert (tmp_path / "annotator_B.xlsx").exists()
