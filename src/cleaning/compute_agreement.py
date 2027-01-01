"""
Inter-annotator agreement and final event verification.

Inputs (filled in by the team; nothing here is generated automatically):
  * two copies of data/cleaned/event_review_sheet.csv, one per annotator, each with
    `human_status` in {confirmed_same_event, uncertain_needs_review, different_events}
    and `annotator` filled in;
  * data/cleaned/event_pair_sample.csv with `annotator_1_label` and
    `annotator_2_label` in {same_event, different_event};
  * optional: an `adjudicated_status` column in annotator A's sheet that resolves
    disagreements (written after the two annotators discuss them).

Outputs:
  * outputs/agreement_report.json / .md: Cohen's kappa on the review sheet and on the pair sample
  * data/cleaned/review_disagreements.csv: rows the annotators disagree on (adjudicate these)
  * data/cleaned/verified_events.csv: one row per (verified event, article),
    containing ONLY confirmed events, with final IDs EV_001, EV_002, ...
  * data/cleaned/articles_clean_v2.{csv,parquet}: confirmed members ->
    sampling_role = event_verified and event_id = EV_###; proposed members that
    were not confirmed -> background.

Final rule: an article belongs to a verified event when its final status
(adjudicated if present, else the status both annotators agree on) is
confirmed_same_event. A proposed event is verified only if its confirmed members
include >= BALANCE_MIN_ENGLISH English and >= BALANCE_MIN_URDU Urdu articles.

Usage (Excel workbooks from annotation_workbooks.py: the usual route):
  python -m src.cleaning.compute_agreement --workbook-a data/annotation/annotator_A.xlsx \
      --workbook-b data/annotation/annotator_B.xlsx \
      [--adjudication data/annotation/adjudication.xlsx] [--merges data/annotation/team_merges.xlsx]
  The first run also writes data/annotation/adjudication.xlsx (the disagreements, to be resolved together);
  it is never overwritten once it exists.

Usage (CSV copies):
  python -m src.cleaning.compute_agreement --sheet-a A.csv --sheet-b B.csv \
      [--pairs-blind-1 pairs_A.csv --pairs-blind-2 pairs_B.csv]   # filled copies of event_pair_sample_blind.csv
      [--merges proposed_event_merges.csv]                         # with the team's merge decisions
"""

import argparse
import json

import pandas as pd
from sklearn.metrics import cohen_kappa_score

from . import config as C
from .annotation_workbooks import (ADJUDICATION_SHEET, ANNOTATION_DIR, MERGES_SHEET, PAIRS_SHEET, REVIEW_SHEET,
                                   build_adjudication_workbook, read_table)
from .utils import is_blank, load_csv, save_csv

STATUSES = {"confirmed_same_event", "uncertain_needs_review", "different_events"}
PAIR_LABELS = {"same_event", "different_event"}


def kappa(a, b):
    a, b = list(a), list(b)
    if len(a) < 2:
        return None
    if len(set(a) | set(b)) == 1:
        return 1.0  # perfect agreement on a single label (kappa undefined; reported as 1)
    return round(float(cohen_kappa_score(a, b)), 4)


def _validate(series, allowed, name):
    bad = sorted(set(series.dropna()) - allowed - {""})
    if bad:
        raise ValueError(f"{name}: unexpected labels {bad}; allowed {sorted(allowed)}")


def sheet_agreement(a: pd.DataFrame, b: pd.DataFrame):
    key = ["proposed_event_id", "article_id"]
    extra = [c for c in ["notes"] if c in a.columns and c in b.columns]
    m = a.merge(b[key + ["human_status", "annotator"] + extra], on=key, suffixes=("_a", "_b"))
    m = m[~m["human_status_a"].map(is_blank) & ~m["human_status_b"].map(is_blank)]
    _validate(m["human_status_a"], STATUSES, "sheet A human_status")
    _validate(m["human_status_b"], STATUSES, "sheet B human_status")
    res = {"rows_labelled_by_both": len(m),
           "kappa_3_class": kappa(m["human_status_a"], m["human_status_b"]),
           "raw_agreement": round(float((m["human_status_a"] == m["human_status_b"]).mean()), 4) if len(m) else None}
    binary = lambda s: (s == "confirmed_same_event").map({True: "same", False: "not_same"})
    res["kappa_binary_confirmed_vs_rest"] = kappa(binary(m["human_status_a"]), binary(m["human_status_b"]))
    return res, m


def pair_agreement(p: pd.DataFrame):
    p = p[~p["annotator_1_label"].map(is_blank) & ~p["annotator_2_label"].map(is_blank)]
    _validate(p["annotator_1_label"], PAIR_LABELS, "annotator_1_label")
    _validate(p["annotator_2_label"], PAIR_LABELS, "annotator_2_label")
    res = {"pairs_labelled_by_both": len(p), "kappa": kappa(p["annotator_1_label"], p["annotator_2_label"]),
           "raw_agreement": round(float((p["annotator_1_label"] == p["annotator_2_label"]).mean()), 4) if len(p) else None}
    if len(p) and "proposed_label" in p:
        agreed = p[p["annotator_1_label"] == p["annotator_2_label"]]
        res["proposal_accuracy_on_agreed_pairs"] = round(float((agreed["proposed_label"] == agreed["annotator_1_label"]).mean()), 4) if len(agreed) else None
        res["kappa_by_stratum"] = {s: kappa(g["annotator_1_label"], g["annotator_2_label"]) for s, g in p.groupby("stratum")}
    return res


def merge_blind_labels(pairs: pd.DataFrame, blind_1: pd.DataFrame, blind_2: pd.DataFrame):
    """Copy `label` from each annotator's blind file (event_pair_sample_blind.csv) into
    annotator_1_label / annotator_2_label of the full pair sample, matched on pair_id."""
    p = pairs.copy()
    for col, b in [("annotator_1_label", blind_1), ("annotator_2_label", blind_2)]:
        if not set(b["pair_id"]) <= set(p["pair_id"]):
            raise ValueError(f"{col}: blind file has pair_ids not in the pair sample")
        p[col] = p["pair_id"].map(dict(zip(b["pair_id"], b["label"]))).fillna("")
    return p


MERGE_DECISIONS = {"merge", "keep_separate"}


def merge_map(merges: pd.DataFrame | None):
    """proposed_event_id -> event it is merged into, following chains (A->B, B->C gives A->C).
    Only rows with decision == 'merge' count; the team fills `decision` together after discussing."""
    if merges is None or not len(merges):
        return {}
    _validate(merges["decision"], MERGE_DECISIONS, "merges decision")
    parent = {}
    root = lambda x: x if x not in parent else root(parent[x])
    for r in merges[merges["decision"] == "merge"].itertuples():
        a, b = root(r.proposed_event_id), root(r.merge_into)
        if a != b:
            parent[max(a, b)] = min(a, b)   # deterministic: keep the lower PE id
    return {x: root(x) for x in parent}


def final_status(m: pd.DataFrame, adjudicated: pd.Series | None):
    agree = m["human_status_a"] == m["human_status_b"]
    status = m["human_status_a"].where(agree, other=None)
    if adjudicated is not None:
        adj = m.set_index(["proposed_event_id", "article_id"]).index.map(adjudicated.to_dict())
        adj = pd.Series(adj, index=m.index)
        status = adj.where(~adj.map(is_blank), status)
    return status


def main(sheet_a, sheet_b, pairs_path=None, clean_path=None, write=True, pairs_blind_1=None, pairs_blind_2=None,
         merges_path=None, adjudication_path=None):
    a, b = read_table(sheet_a, REVIEW_SHEET), read_table(sheet_b, REVIEW_SHEET)
    report = {}
    report["review_sheet"], m = sheet_agreement(a, b)
    if pairs_blind_1 and pairs_blind_2:
        pairs_path = pairs_path or C.CLEAN_DIR / "event_pair_sample.csv"
        p = merge_blind_labels(load_csv(pairs_path), read_table(pairs_blind_1, PAIRS_SHEET),
                               read_table(pairs_blind_2, PAIRS_SHEET))
        report["pair_sample"] = pair_agreement(p)
        if write:
            save_csv(p, C.CLEAN_DIR / "event_pair_sample_labelled.csv")
    elif pairs_path:
        report["pair_sample"] = pair_agreement(load_csv(pairs_path))

    adjudicated = None
    if "adjudicated_status" in a.columns and a["adjudicated_status"].map(lambda s: not is_blank(s)).any():
        _validate(a["adjudicated_status"], STATUSES, "adjudicated_status")
        adjudicated = a.set_index(["proposed_event_id", "article_id"])["adjudicated_status"]
    if adjudication_path:
        adj = read_table(adjudication_path, ADJUDICATION_SHEET)
        adj = adj[adj["adjudicated_status"].map(lambda s: not is_blank(s))]
        _validate(adj["adjudicated_status"], STATUSES, "adjudication file adjudicated_status")
        adj = adj.set_index(["proposed_event_id", "article_id"])["adjudicated_status"]
        adjudicated = adj if adjudicated is None else adjudicated.where(~adjudicated.map(is_blank)).combine_first(adj)
        report["adjudicated_rows"] = len(adj)
    m["final_status"] = final_status(m, adjudicated)
    disagree = m[m["final_status"].isna()]
    report["unresolved_disagreements"] = len(disagree)

    conf = m[m["final_status"] == "confirmed_same_event"].copy()
    mm = merge_map(read_table(merges_path, MERGES_SHEET) if merges_path else None)
    report["merges_applied"] = len(mm)
    conf["final_group"] = conf["proposed_event_id"].map(lambda x: mm.get(x, x))
    ev_rows, k = [], 0
    for pe, g in conf.groupby("final_group", sort=True):
        en, ur = int((g["language"] == "English").sum()), int((g["language"] == "Urdu").sum())
        if en < C.BALANCE_MIN_ENGLISH or ur < C.BALANCE_MIN_URDU:
            continue
        k += 1
        eid = f"EV_{k:03d}"
        for r in g.itertuples():
            ev_rows.append(dict(event_id=eid, proposed_event_id=r.proposed_event_id, merged_into=pe,
                                event_description=r.proposed_event_description,
                                article_id=r.article_id, outlet=r.outlet, language=r.language, title=r.title,
                                publication_date=r.publication_date, annotator_a=r.annotator_a, annotator_b=r.annotator_b))
    ver = pd.DataFrame(ev_rows, columns=["event_id", "proposed_event_id", "merged_into", "event_description", "article_id", "outlet",
                                         "language", "title", "publication_date", "annotator_a", "annotator_b"])
    report["verified_events"] = int(ver["event_id"].nunique()) if len(ver) else 0
    report["verified_articles"] = len(ver)
    report["confirmed_events_failing_balance_rule"] = int(conf["final_group"].nunique() - report["verified_events"])

    if write:
        save_csv(disagree, C.CLEAN_DIR / "review_disagreements.csv")
        # every (proposed event, article) row with both statuses and the final one: the negative
        # examples for evaluating event clustering (Module 1) come from final_status == different_events
        keep = [c for c in ["proposed_event_id", "article_id", "language", "outlet", "publication_date",
                            "human_status_a", "human_status_b", "final_status"] if c in m.columns]
        save_csv(m[keep], C.CLEAN_DIR / "review_final_status.csv")
        adj_xlsx = ANNOTATION_DIR / "adjudication.xlsx"
        if len(disagree) and not adjudication_path and not adj_xlsx.exists():
            build_adjudication_workbook(adj_xlsx, disagree, load_csv(clean_path or C.CLEAN_DIR / "articles_clean_v2.csv"))
            print(f"wrote {adj_xlsx}: {len(disagree)} disagreements to resolve together")
        elif len(disagree) and adj_xlsx.exists() and not adjudication_path:
            print(f"kept {adj_xlsx} (exists; not overwritten). Pass it with --adjudication.")
        save_csv(ver, C.CLEAN_DIR / "verified_events.csv")
        clean_path = clean_path or C.CLEAN_DIR / "articles_clean_v2.csv"
        full = load_csv(clean_path)
        member = full["sampling_role"].isin(["event_candidate", "event_verified"])
        full.loc[member, "sampling_role"] = "background"
        full.loc[member, "event_id"] = None
        emap = dict(zip(ver["article_id"], ver["event_id"]))
        hit = full["article_id"].isin(emap)
        full.loc[hit, "sampling_role"] = "event_verified"
        full.loc[hit, "event_id"] = full.loc[hit, "article_id"].map(emap)
        save_csv(full, clean_path)
        full.to_parquet(clean_path.with_suffix(".parquet"), index=False)
        (C.OUTPUTS_DIR / "agreement_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        md = ["# Annotation agreement report", "", "Generated by `src/cleaning/compute_agreement.py`.", "",
              "```json", json.dumps(report, indent=2, default=str), "```", ""]
        (C.OUTPUTS_DIR / "agreement_report.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return report, ver


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workbook-a", help="annotator A's filled annotator_A.xlsx (review + pairs)")
    ap.add_argument("--workbook-b", help="annotator B's filled annotator_B.xlsx (review + pairs)")
    ap.add_argument("--adjudication", help="adjudication.xlsx (or .csv) with adjudicated_status filled")
    ap.add_argument("--sheet-a")
    ap.add_argument("--sheet-b")
    ap.add_argument("--pairs", help="event_pair_sample.csv with annotator_1_label / annotator_2_label filled")
    ap.add_argument("--pairs-blind-1", help="annotator 1's filled copy of event_pair_sample_blind.csv")
    ap.add_argument("--pairs-blind-2", help="annotator 2's filled copy of event_pair_sample_blind.csv")
    ap.add_argument("--merges", help="proposed_event_merges.csv with the team's `decision` (merge | keep_separate)")
    a = ap.parse_args()
    sheet_a, sheet_b = a.sheet_a or a.workbook_a, a.sheet_b or a.workbook_b
    if not (sheet_a and sheet_b):
        ap.error("give --workbook-a and --workbook-b (or --sheet-a and --sheet-b)")
    p1, p2 = a.pairs_blind_1 or a.workbook_a, a.pairs_blind_2 or a.workbook_b
    main(sheet_a, sheet_b, a.pairs, pairs_blind_1=p1, pairs_blind_2=p2, merges_path=a.merges,
         adjudication_path=a.adjudication)
