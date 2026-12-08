"""Tests for compute_agreement.py on small synthetic annotation files (never real data)."""

import pandas as pd

from src.cleaning import compute_agreement as CA


def _sheet(statuses, annot):
    rows = []
    langs = ["English", "English", "Urdu", "Urdu", "English"]
    for k, s in enumerate(statuses):
        rows.append(dict(proposed_event_id="PE_001" if k < 4 else "PE_002", proposed_event_description="d",
                         article_id=f"M{k:04d}", outlet="x", language=langs[k], title="t", publication_date="2026-11-28",
                         human_status=s, annotator=annot, notes=""))
    return pd.DataFrame(rows)


def test_kappa_perfect_and_chance():
    assert CA.kappa(["a", "b", "a"], ["a", "b", "a"]) == 1.0
    assert CA.kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]) == 0.0


def test_verified_events_need_agreement_and_balance(tmp_path):
    s = ["confirmed_same_event"] * 4 + ["confirmed_same_event"]
    a, b = _sheet(s, "A"), _sheet(s[:3] + ["different_events"] + s[4:], "B")
    pa, pb = tmp_path / "a.csv", tmp_path / "b.csv"
    a.to_csv(pa, index=False)
    b.to_csv(pb, index=False)
    rep, ver = CA.main(pa, pb, write=False)
    assert rep["review_sheet"]["rows_labelled_by_both"] == 5
    assert rep["unresolved_disagreements"] == 1
    # PE_001 has only 1 agreed Urdu member -> fails the balance rule; PE_002 has 1 article
    assert rep["verified_events"] == 0 and ver.empty


def test_adjudication_resolves_disagreement(tmp_path):
    s = ["confirmed_same_event"] * 5
    a, b = _sheet(s, "A"), _sheet(s[:3] + ["different_events"] + s[4:], "B")
    a["adjudicated_status"] = ""
    a.loc[3, "adjudicated_status"] = "confirmed_same_event"
    pa, pb = tmp_path / "a.csv", tmp_path / "b.csv"
    a.to_csv(pa, index=False)
    b.to_csv(pb, index=False)
    rep, ver = CA.main(pa, pb, write=False)
    assert rep["unresolved_disagreements"] == 0
    assert rep["verified_events"] == 1
    assert set(ver["event_id"]) == {"EV_001"} and len(ver) == 4


def test_pair_agreement_rejects_unknown_labels():
    p = pd.DataFrame(dict(annotator_1_label=["same_event", "maybe"], annotator_2_label=["same_event", "same_event"],
                          proposed_label=["same_event", "same_event"], stratum=["A", "A"]))
    try:
        CA.pair_agreement(p)
        assert False, "should raise"
    except ValueError:
        pass


def test_agreed_merge_combines_split_events_before_balance_rule(tmp_path):
    # PE_001: 2 English; PE_002: 2 Urdu -> neither meets the rule alone; merged they do
    rows = []
    for k, (pe, lang) in enumerate([("PE_001", "English"), ("PE_001", "English"), ("PE_002", "Urdu"), ("PE_002", "Urdu")]):
        rows.append(dict(proposed_event_id=pe, proposed_event_description=pe, article_id=f"M{k:04d}", outlet="x",
                         language=lang, title="t", publication_date="2026-11-28", human_status="confirmed_same_event",
                         annotator="A", notes=""))
    a = pd.DataFrame(rows)
    b = a.assign(annotator="B")
    pa, pb, pm = tmp_path / "a.csv", tmp_path / "b.csv", tmp_path / "m.csv"
    a.to_csv(pa, index=False)
    b.to_csv(pb, index=False)
    rep, ver = CA.main(pa, pb, write=False)
    assert rep["verified_events"] == 0
    pd.DataFrame(dict(proposed_event_id=["PE_002"], merge_into=["PE_001"], decision=["merge"])).to_csv(pm, index=False)
    rep, ver = CA.main(pa, pb, write=False, merges_path=pm)
    assert rep["merges_applied"] == 1 and rep["verified_events"] == 1 and len(ver) == 4
    assert set(ver["merged_into"]) == {"PE_001"} and set(ver["proposed_event_id"]) == {"PE_001", "PE_002"}


def test_merge_map_follows_chains_and_ignores_keep_separate():
    m = pd.DataFrame(dict(proposed_event_id=["PE_003", "PE_002", "PE_009"], merge_into=["PE_002", "PE_001", "PE_001"],
                          decision=["merge", "merge", "keep_separate"]))
    assert CA.merge_map(m) == {"PE_003": "PE_001", "PE_002": "PE_001"}
