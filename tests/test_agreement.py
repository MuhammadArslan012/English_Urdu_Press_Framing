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
