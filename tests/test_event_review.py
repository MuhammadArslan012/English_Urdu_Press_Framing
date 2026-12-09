"""Tests for the event-review helpers on small synthetic inputs (never real data)."""

import random

import numpy as np
import pandas as pd

from src.cleaning import compute_agreement as CA
from src.cleaning import config as C
from src.cleaning import event_review as ER


def test_calibration_adds_measured_gap_only_to_cross_lingual_pairs():
    lang = np.array(["English", "English", "Urdu", "Urdu"])
    raw = np.array([[1.0, 0.80, 0.70, 0.72],
                    [0.80, 1.0, 0.74, 0.76],
                    [0.70, 0.74, 1.0, 0.82],
                    [0.72, 0.76, 0.82, 1.0]])
    cal, info = ER.calibrate(raw, lang)
    gap = np.median([0.80, 0.82]) - np.median([0.70, 0.72, 0.74, 0.76])
    assert info["applied"] and abs(info["gap_added_to_cross_lingual"] - round(gap, 4)) < 1e-9
    assert cal[0, 1] == raw[0, 1] and cal[2, 3] == raw[2, 3]            # same language unchanged
    assert abs(cal[0, 2] - (raw[0, 2] + gap)) < 1e-12                    # cross-lingual shifted
    assert np.allclose(cal, cal.T) and (np.diag(cal) == 1).all()


def test_calibration_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(C, "CROSS_LINGUAL_CALIBRATION", False)
    raw = np.array([[1.0, 0.7], [0.7, 1.0]])
    cal, info = ER.calibrate(raw, np.array(["English", "Urdu"]))
    assert not info["applied"] and (cal == raw).all()


def _toy(n_en=6, n_ur=6):
    rows = [dict(article_id=f"E{k}", language="English", outlet="Dawn", title=f"en {k}", publication_date="2026-11-28",
                 event_id_original="EVT_01") for k in range(n_en)]
    rows += [dict(article_id=f"U{k}", language="Urdu", outlet="Jang", title=f"ur {k}", publication_date="2026-11-28",
                  event_id_original="EVT_01") for k in range(n_ur)]
    df = pd.DataFrame(rows)
    n = len(df)
    M = {"cos": np.full((n, n), 0.8), "raw_cos": np.full((n, n), 0.76), "shared": np.zeros((n, n), dtype=int)}
    return df, M


def test_pair_sample_backfills_unfilled_quota(monkeypatch):
    monkeypatch.setattr(C, "PAIR_SAMPLE_SIZE", 20)
    df, M = _toy()
    member_event = {0: "PE_001", 6: "PE_001"}   # only one proposed EN-UR match exists
    pairs = ER.pair_sample(df, M, member_event, list(range(len(df))), random.Random(0))
    assert len(pairs) == 20                                   # A could give 1 of 8; the rest is carried forward
    assert (pairs["stratum"] == "A_proposed_match").sum() == 1
    assert pairs["pair_id"].is_unique
    assert {"e5_cosine", "e5_cosine_calibrated"} <= set(pairs.columns)


def test_blind_pairs_hide_proposal_and_scores():
    df, M = _toy()
    pairs = ER.pair_sample(df, M, {0: "PE_001", 6: "PE_001"}, list(range(len(df))), random.Random(0))
    blind = ER.blind_pairs(pairs)
    assert list(blind.columns) == ER.BLIND_COLUMNS
    assert not {"stratum", "proposed_label", "e5_cosine", "e5_cosine_calibrated", "shared_specific_anchors"} & set(blind.columns)


def test_merge_blind_labels_into_pair_sample():
    pairs = pd.DataFrame(dict(pair_id=["P001", "P002"], proposed_label=["same_event", "different_event"],
                              stratum=["A", "D"], annotator_1_label="", annotator_2_label=""))
    b1 = pd.DataFrame(dict(pair_id=["P002", "P001"], label=["different_event", "same_event"]))
    b2 = pd.DataFrame(dict(pair_id=["P001", "P002"], label=["same_event", "same_event"]))
    p = CA.merge_blind_labels(pairs, b1, b2)
    assert p["annotator_1_label"].tolist() == ["same_event", "different_event"]
    assert p["annotator_2_label"].tolist() == ["same_event", "same_event"]
    res = CA.pair_agreement(p)
    assert res["pairs_labelled_by_both"] == 2 and res["raw_agreement"] == 0.5


def test_balance_report_categories():
    ev = pd.DataFrame(dict(proposed_event_id=["PE_001", "PE_002", "PE_003", "PE_004"], english=[2, 3, 4, 0], urdu=[2, 1, 0, 3],
                           n_articles=[4, 4, 4, 3], outlets="x", date_min="2026-11-28", date_max="2026-11-28",
                           proposed_event_description="desc | d | anchors"))
    ev["meets_balance_rule"] = (ev.english >= 2) & (ev.urdu >= 2)
    ev["cross_lingual"] = (ev.english > 0) & (ev.urdu > 0)
    r = ER.balance_report(ev)
    assert r["counts"] == {"meets rule": 1, "cross-lingual, one side short": 1, "English only": 1, "Urdu only": 1}
    assert "PE_001" in r["markdown"]


def test_top_breaks_ties_by_name():
    from collections import Counter
    assert ER._top(Counter({"b": 2, "a": 2, "c": 3})) == [("c", 3), ("a", 2), ("b", 2)]
    assert ER._top(Counter({"b": 1, "a": 1}), 1) == [("a", 1)]


def test_merge_suggestions_need_language_complement_and_entity_evidence():
    df = pd.DataFrame(dict(language=["English", "English", "Urdu", "Urdu", "Urdu", "Urdu"]))
    ev = pd.DataFrame(dict(proposed_event_id=["PE_001", "PE_002", "PE_003"], english=[2, 0, 0], urdu=[0, 2, 2],
                           date_min="2026-11-28", date_max="2026-11-28", proposed_event_description=["a | x", "b | x", "c | x"]))
    members = {"PE_001": [0, 1], "PE_002": [2, 3], "PE_003": [4, 5]}
    M = {"cos": np.full((6, 6), 0.86)}
    keys = {"PE_001": {"baloch_colony", "#10"}, "PE_002": {"baloch_colony"}, "PE_003": {"#10"}}
    out = ER.merge_suggestions(df, M, ev, members, keys)
    # PE_002 shares an entity -> suggested; PE_003 shares only one number -> not; PE_002/PE_003 both Urdu -> not
    assert out[["proposed_event_id", "merge_into"]].values.tolist() == [["PE_002", "PE_001"]]
    assert bool(out["merged_meets_balance_rule"].iloc[0])


def test_review_priority_marks_events_that_can_meet_balance_rule():
    sheet = pd.DataFrame(dict(proposed_event_id=["PE_001"] * 4 + ["PE_002"] * 2 + ["PE_003"] * 2,
                              language=["English", "English", "Urdu", "Urdu", "English", "English", "Urdu", "Urdu"],
                              proposed_status="uncertain_needs_review"))
    merges = pd.DataFrame(dict(proposed_event_id=["PE_003"], merge_into=["PE_009"]))
    out = ER.add_review_priority(sheet, merges)
    assert out.groupby("proposed_event_id")["review_priority"].first().to_dict() == {"PE_001": 1, "PE_002": 2, "PE_003": 1}
