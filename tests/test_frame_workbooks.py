"""Frame workbooks: pilot sampling rules, blind workbook, agreement, adjudication -> gold labels (synthetic data)."""

import openpyxl
import pandas as pd
import pytest

from src.cleaning import frame_workbooks as FW

OUTLETS = {"Dawn": "English", "The Express Tribune": "English", "Jang": "Urdu", "Daily Express": "Urdu"}


def _clean(n_per_outlet=12):
    rows = []
    for k, (o, lang) in enumerate(OUTLETS.items()):
        for i in range(n_per_outlet):
            rows.append(dict(article_id=f"M{k}{i:03d}", outlet=o, language=lang, title=f"Headline {k}-{i}",
                             text_clean=f"First paragraph {i}.\nSecond paragraph.", word_count=str(100 + i),
                             sampling_role="background", in_window="True", publication_date="2026-11-27",
                             url=f"https://{o}.example/{i}", domain_category=["Sports", "Courts & Crime"][i % 2]))
    df = pd.DataFrame(rows)
    df.loc[0, "sampling_role"] = "event_candidate"     # never eligible
    df.loc[1, "in_window"] = "False"                   # never eligible
    df.loc[2, "word_count"] = "5000"                   # too long
    return df


def test_pilot_sample_rules():
    clean = _clean()
    review = pd.DataFrame({"article_id": [clean.loc[3, "article_id"]]})
    s = FW.pilot_sample(clean, review)
    assert len(s) == 30
    assert s.groupby("outlet").size().to_dict() == FW.PILOT_QUOTA
    assert not set(s["article_id"]) & set(clean.loc[[0, 1, 2, 3], "article_id"])
    assert set(s["domain_category"]) == {"Sports", "Courts & Crime"}         # spread over topics
    assert list(s["article_id"]) == list(FW.pilot_sample(clean, review)["article_id"])   # deterministic


def test_workbook_hides_outlet_and_has_dropdowns(tmp_path):
    arts = _clean().head(6)
    p = tmp_path / "f.xlsx"
    FW.build_frame_workbook(p, "A", "pilot", arts)
    wb = openpyxl.load_workbook(p)
    header = [c.value for c in wb[FW.FRAMES_SHEET][1]]
    assert "outlet" not in header and "url" not in header
    assert len(wb[FW.FRAMES_SHEET].data_validations.dataValidation) == 2
    text = " ".join(str(c.value) for row in wb["Articles"].iter_rows() for c in row)
    assert "example" not in text and "Dawn" not in text                     # no URL, no outlet name


def _label(path, values, col="dominant_frame"):
    wb = openpyxl.load_workbook(path)
    ws = wb[FW.FRAMES_SHEET]
    h = [c.value for c in ws[1]]
    for r in range(2, ws.max_row + 1):
        aid = ws.cell(r, h.index("article_id") + 1).value
        if aid in values:
            ws.cell(r, h.index(col) + 1).value = values[aid]
    wb.save(path)


def test_agreement_adjudication_gold(tmp_path, monkeypatch):
    arts = _clean().head(4)
    ids = list(arts["article_id"])
    a, b = tmp_path / "A.xlsx", tmp_path / "B.xlsx"
    for who, p in [("A", a), ("B", b)]:
        FW.build_frame_workbook(p, who, "pilot", arts)
    _label(a, dict(zip(ids, ["conflict", "economic", "none", "morality"])))
    _label(b, dict(zip(ids, ["conflict", "economic", "none", "responsibility"])))
    _label(b, {ids[3]: "morality"}, col="secondary_frame")
    rep, gold = FW.agree("pilot", a, b, write=False)
    assert rep["articles_labelled_by_both"] == 4 and rep["disagreements"] == 1
    assert rep["raw_agreement"] == 0.75
    assert rep["lenient_agreement_dominant_in_other_two"] == 0.75   # B has morality as secondary, A lacks responsibility

    _, m = FW.frame_agreement(FW.read_table(a, FW.FRAMES_SHEET), FW.read_table(b, FW.FRAMES_SHEET))
    adj = tmp_path / "adj.xlsx"
    FW.build_frame_adjudication(adj, m[m.dominant_frame_a != m.dominant_frame_b], arts)
    wb = openpyxl.load_workbook(adj)
    ws = wb.active
    ws.cell(2, [c.value for c in ws[1]].index("final_dominant_frame") + 1).value = "morality"
    wb.save(adj)
    rep2, gold = FW.agree("pilot", a, b, adjudication=adj, write=False)
    assert rep2["unresolved_after_adjudication"] == 0
    assert dict(zip(gold.article_id, gold.gold_dominant_frame)) == dict(zip(ids, ["conflict", "economic", "none", "morality"]))


def test_bad_frame_label_rejected(tmp_path):
    arts = _clean().head(3)
    a, b = tmp_path / "A.xlsx", tmp_path / "B.xlsx"
    for who, p in [("A", a), ("B", b)]:
        FW.build_frame_workbook(p, who, "pilot", arts)
    _label(a, {i: "political" for i in arts["article_id"]})
    _label(b, {i: "conflict" for i in arts["article_id"]})
    with pytest.raises(ValueError):
        FW.agree("pilot", a, b, write=False)


def test_main_assignment_shares_agreement_set():
    clean = _clean(60)
    a, b, shared = FW.main_assignment(clean)
    assert len(shared) == FW.MAIN_SHARED
    assert shared <= set(a) and shared <= set(b)
    assert not (set(a) - shared) & (set(b) - shared)                       # the rest is split, not duplicated
    assert len(set(a) | set(b)) == len(clean)


def test_main_sample_parts_and_exclusions(monkeypatch):
    monkeypatch.setattr(FW, "MAIN_TARGET", 40)
    clean = _clean(30)
    ids = list(clean["article_id"])
    review = pd.DataFrame({"article_id": ids[3:13] + ids[63:66], "review_priority": ["1"] * 10 + ["2"] * 3,
                           "proposed_status": ["confirmed_same_event"] * 8 + ["different_events"] * 2 + ["uncertain_needs_review"] * 3})
    s = FW.main_sample(clean, review, exclude={ids[3]})
    ev = s[s.part == "event_proposal"]
    assert set(ev.article_id) == set(ids[4:11])                 # priority 1, not different_events, not excluded
    assert not set(s.article_id) & ({ids[3], ids[11], ids[12]} | set(ids[63:66]))
    assert s.language.value_counts().to_dict() == {"English": 20, "Urdu": 20}
    assert s.article_id.is_unique


def test_checkpoint_writes_no_adjudication(tmp_path, monkeypatch):
    arts = _clean().head(4)
    ids = list(arts["article_id"])
    a, b = tmp_path / "A.xlsx", tmp_path / "B.xlsx"
    for who, p in [("A", a), ("B", b)]:
        FW.build_frame_workbook(p, who, "main", arts)
    _label(a, {ids[0]: "conflict", ids[1]: "economic"})          # partly labelled
    _label(b, {ids[0]: "none", ids[1]: "economic"})
    monkeypatch.setattr(FW.C, "OUTPUTS_DIR", tmp_path / "out")
    monkeypatch.setattr(FW, "ANNOTATION_DIR", tmp_path / "ann")
    (tmp_path / "out").mkdir()
    rep, gold = FW.agree("main", a, b, write=True, checkpoint=True)
    assert rep["articles_labelled_by_both"] == 2 and rep["disagreements"] == 1 and gold is None
    assert (tmp_path / "out" / "frame_main_checkpoint.md").exists()
    assert not (tmp_path / "ann").exists()                        # no adjudication workbook created
