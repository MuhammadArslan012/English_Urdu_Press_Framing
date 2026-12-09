"""
Phase 3: event-verification SUPPORT. Everything produced here is a proposal for
human review; no final event IDs are assigned.

1. Score each of the 28 original keyword clusters (size, language balance,
   outlets, date span, shared anchors, mean pairwise e5 cosine, mean pairwise
   anchor Jaccard, multi-cluster members) and flag topic-like clusters.
2. Pool the included members of all 28 clusters and group them into proposed
   events. Two articles are *linked* only when
     - their publication dates are <= SUBEVENT_MAX_DAY_GAP days apart, AND
     - (>= SUBEVENT_MIN_SHARED_ANCHORS shared specific anchors AND e5 cosine >= SUBEVENT_MIN_COSINE)
       OR (>= 1 shared specific anchor AND e5 cosine >= SUBEVENT_STRONG_COSINE).
   Specific anchors = gazetteer entities that are not GENERIC_ENTITIES, plus numbers.
   Groups are formed by average-linkage agglomerative clustering on the 0/1 link
   matrix (merge while mean link >= SUBEVENT_LINK_THRESHOLD), which avoids the
   chaining of plain connected components. Embeddings and anchors are separate,
   both-required signals; neither is used alone.
3. Write the review sheet, the stratified pair sample for Cohen's kappa, the
   per-cluster report and the balance-rule check, and set sampling_role in
   articles_clean_v2.
"""

import itertools
import json
import random
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering

from . import config as C
from .embed import embed_articles
from .entities import entities, numbers
from .utils import load_csv, save_csv

# entities so frequent in this corpus that sharing them says nothing about the occurrence
GENERIC_ENTITIES = {
    "usa", "india", "china", "iran", "saudi_arabia", "israel", "afghanistan", "islamabad", "karachi",
    "lahore", "punjab", "sindh", "kp", "balochistan", "pti", "pmln", "ppp", "un", "shehbaz_sharif",
    "imran_khan", "trump", "uae", "russia",
}


def anchors(row):
    ents = entities(f"{row['title']} {row['text_clean']}", row["language"])
    return (ents - GENERIC_ENTITIES), set(numbers(row["text_clean"])), ents


def _top(counter, n=None):
    """Counter.most_common with ties broken by name, so outputs do not depend on set iteration order
    (which changes between runs with Python's string-hash randomisation)."""
    return sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))[:n]


def _span(dates):
    d = pd.to_datetime(pd.Series(dates), errors="coerce").dropna()
    if d.empty:
        return None, None, None
    return d.min().date().isoformat(), d.max().date().isoformat(), int((d.max() - d.min()).days)


def _pairwise_mean(M, idx):
    if len(idx) < 2:
        return None
    sub = M[np.ix_(idx, idx)]
    iu = np.triu_indices(len(idx), 1)
    return float(sub[iu].mean())


def build(df, emb):
    n = len(df)
    spec_ent, nums, all_ent = zip(*[anchors(r) for r in df.to_dict("records")])
    spec = [e | {f"#{x}" for x in nm} for e, nm in zip(spec_ent, nums)]
    dates = pd.to_datetime(df["publication_date"], errors="coerce").to_numpy()
    raw = emb @ emb.T if emb is not None else np.zeros((n, n))
    cos, gap_info = calibrate(raw, df["language"].to_numpy())
    shared = np.zeros((n, n), dtype=int)
    jac = np.zeros((n, n))
    gap = np.full((n, n), 999)
    for i in range(n):
        for j in range(i + 1, n):
            s = len(spec[i] & spec[j])
            u = len(spec[i] | spec[j])
            shared[i, j] = shared[j, i] = s
            jac[i, j] = jac[j, i] = s / u if u else 0.0
            if not (pd.isna(dates[i]) or pd.isna(dates[j])):
                gap[i, j] = gap[j, i] = abs(int((dates[i] - dates[j]) / np.timedelta64(1, "D")))
    np.fill_diagonal(gap, 0)
    link = ((gap <= C.SUBEVENT_MAX_DAY_GAP) &
            (((shared >= C.SUBEVENT_MIN_SHARED_ANCHORS) & (cos >= C.SUBEVENT_MIN_COSINE)) |
             ((shared >= 1) & (cos >= C.SUBEVENT_STRONG_COSINE)))).astype(float)
    np.fill_diagonal(link, 1.0)
    return dict(spec=spec, all_ent=all_ent, nums=nums, cos=cos, raw_cos=raw, calibration=gap_info,
                shared=shared, jac=jac, gap=gap, link=link)


def calibrate(raw, lang):
    """Add the measured language gap to cross-lingual cosines so that one set of thresholds
    means the same thing for EN-EN, UR-UR and EN-UR pairs. Returns (calibrated matrix, info)."""
    n = len(lang)
    if not C.CROSS_LINGUAL_CALIBRATION or n < 2 or not raw.any():
        return raw, {"applied": False}
    iu = np.triu_indices(n, 1)
    cross = lang[iu[0]] != lang[iu[1]]
    if cross.all() or not cross.any():
        return raw, {"applied": False}
    v = raw[iu]
    mono_med, cross_med = float(np.median(v[~cross])), float(np.median(v[cross]))
    gap = mono_med - cross_med
    cal = raw.copy()
    xl = lang[:, None] != lang[None, :]
    cal[xl] = np.minimum(raw[xl] + gap, 1.0)
    return cal, {"applied": True, "median_same_language": round(mono_med, 4),
                 "median_cross_lingual": round(cross_med, 4), "gap_added_to_cross_lingual": round(gap, 4)}


def cluster_report(df, clusters, M):
    pos = {a: i for i, a in enumerate(df["article_id"])}
    multi = Counter(a for ids in clusters["article_ids"] for a in str(ids).split(";"))
    rows = []
    for c in clusters.itertuples():
        orig = [a for a in str(c.article_ids).split(";") if a]
        mem = [a for a in orig if a in pos]
        idx = [pos[a] for a in mem]
        g = df.iloc[idx]
        dmin, dmax, span = _span(g["publication_date"])
        ent_c = Counter(e for i in idx for e in M["all_ent"][i])
        num_c = Counter(x for i in idx for x in M["nums"][i])
        mean_cos = _pairwise_mean(M["cos"], idx)
        mean_jac = _pairwise_mean(M["jac"], idx)
        multi_share = float(np.mean([multi[a] > 1 for a in mem])) if mem else 0.0
        reasons = []
        if span is not None and span > C.TOPIC_MAX_DATE_SPAN_DAYS:
            reasons.append(f"date_span>{C.TOPIC_MAX_DATE_SPAN_DAYS}d")
        if len(mem) > C.TOPIC_MAX_ARTICLES:
            reasons.append(f"size>{C.TOPIC_MAX_ARTICLES}")
        if mean_jac is not None and mean_jac < C.TOPIC_MIN_MEAN_ENTITY_JACCARD:
            reasons.append(f"anchor_jaccard<{C.TOPIC_MIN_MEAN_ENTITY_JACCARD}")
        if mean_cos is not None and mean_cos < C.TOPIC_MIN_MEAN_COSINE:
            reasons.append(f"mean_cosine<{C.TOPIC_MIN_MEAN_COSINE}")
        if multi_share > C.TOPIC_MAX_MULTI_CLUSTER_SHARE:
            reasons.append(f"multi_cluster_share>{C.TOPIC_MAX_MULTI_CLUSTER_SHARE}")
        rows.append(dict(
            event_id=c.event_id, event_title=c.event_title, n_original=len(orig), n_included=len(mem),
            n_rejected_in_cleaning=len(orig) - len(mem),
            english=int((g["language"] == "English").sum()), urdu=int((g["language"] == "Urdu").sum()),
            outlets=", ".join(sorted(g["outlet"].unique())), n_outlets=int(g["outlet"].nunique()),
            date_min=dmin, date_max=dmax, date_span_days=span,
            n_missing_dates=int(g["publication_date"].isna().sum()),
            top_entities="; ".join(f"{e}({k})" for e, k in _top(ent_c, 6)),
            top_shared_numbers="; ".join(f"{x}({k})" for x, k in _top(num_c, 6) if k >= 2),
            mean_pairwise_cosine=None if mean_cos is None else round(mean_cos, 4),
            mean_pairwise_anchor_jaccard=None if mean_jac is None else round(mean_jac, 4),
            members_in_other_clusters=int(sum(multi[a] > 1 for a in mem)),
            multi_cluster_share=round(multi_share, 3),
            topic_like=bool(reasons), topic_reasons="; ".join(reasons)))
    return pd.DataFrame(rows)


def propose_events(df, M, cand_idx):
    sub = M["link"][np.ix_(cand_idx, cand_idx)]
    if len(cand_idx) < 2:
        return {}
    model = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                    distance_threshold=1 - C.SUBEVENT_LINK_THRESHOLD + 1e-9)
    labels = model.fit_predict(1 - sub)
    groups = {}
    for i, lab in zip(cand_idx, labels):
        groups.setdefault(lab, []).append(i)
    return [sorted(g) for g in groups.values() if len(g) >= 2]


def describe(df, M, g):
    """One line: representative headline (English if any) + date span + key anchors."""
    cos = M["cos"][np.ix_(g, g)]
    order = np.argsort(-cos.mean(axis=1))
    rep = next((g[k] for k in order if df.iloc[g[k]]["language"] == "English"), g[order[0]])
    dmin, dmax, _ = _span(df.iloc[g]["publication_date"])
    span = dmin if dmin == dmax else f"{dmin} to {dmax}"
    cnt = Counter(a for i in g for a in M["spec"][i])
    key = [a for a, k in _top(cnt, 5) if k >= 2]
    return f"{df.iloc[rep]['title'].strip()} | {span} | anchors: {', '.join(key) if key else 'none shared'}", rep, key


def main():
    rng = random.Random(C.RANDOM_SEED)
    np.random.seed(C.RANDOM_SEED)
    full = load_csv(C.CLEAN_DIR / "articles_clean_v2.csv")
    df = full[full["collection_status"] != "rejected"].reset_index(drop=True)
    clusters = load_csv(C.CLUSTERS_CSV)
    emb = embed_articles(df)
    signal = "e5_cosine+anchors" if emb is not None else "anchors_only"
    if emb is None:
        print("[event_review] embeddings unavailable: using anchors only")
    M = build(df, emb)
    pos = {a: i for i, a in enumerate(df["article_id"])}

    rep = cluster_report(df, clusters, M)
    save_csv(rep, C.OUTPUTS_DIR / "event_cluster_review.csv")

    # candidates = included members of any original cluster
    cand = sorted({pos[a] for ids in clusters["article_ids"] for a in str(ids).split(";") if a in pos})
    groups = propose_events(df, M, cand)
    groups = sorted(groups, key=lambda g: (-len(g), df.iloc[g[0]]["article_id"]))
    orig_of = {}
    for c in clusters.itertuples():
        for a in str(c.article_ids).split(";"):
            orig_of.setdefault(a, []).append(c.event_id)

    sheet, events = [], []
    member_event, keys = {}, {}
    for k, g in enumerate(groups, 1):
        pe = f"PE_{k:03d}"
        desc, rep_i, key = describe(df, M, g)
        keys[pe] = set(key)
        core = set(g)
        sub = df.iloc[g]
        dmin, dmax, span = _span(sub["publication_date"])
        en, ur = int((sub["language"] == "English").sum()), int((sub["language"] == "Urdu").sum())
        src = Counter(e for i in g for e in orig_of.get(df.iloc[i]["article_id"], []))
        events.append(dict(proposed_event_id=pe, proposed_event_description=desc, n_articles=len(g), english=en, urdu=ur,
                           outlets=", ".join(sorted(sub["outlet"].unique())), date_min=dmin, date_max=dmax,
                           date_span_days=span, source_clusters="; ".join(f"{e}({n})" for e, n in _top(src)),
                           meets_balance_rule=en >= C.BALANCE_MIN_ENGLISH and ur >= C.BALANCE_MIN_URDU,
                           cross_lingual=en > 0 and ur > 0))
        for i in g:
            member_event[i] = pe
            others = [j for j in core if j != i]
            mean_cos = float(np.mean(M["cos"][i, others]))
            max_shared = max(M["shared"][i, j] for j in others)
            shared_with_key = sorted(M["spec"][i] & set(key))
            strong = mean_cos >= C.CONFIRM_MIN_COSINE and len(shared_with_key) >= C.CONFIRM_MIN_ANCHORS
            sheet.append(_sheet_row(df.iloc[i], pe, desc, mean_cos, shared_with_key, max_shared,
                                    "confirmed_same_event" if strong else "uncertain_needs_review",
                                    orig_of.get(df.iloc[i]["article_id"], [])))
    # cluster members not placed in any proposed event: list against the most similar event
    ev_members = {}
    for i, pe in member_event.items():
        ev_members.setdefault(pe, []).append(i)
    for i in cand:
        if i in member_event or not ev_members:
            continue
        best = max(ev_members, key=lambda pe: float(np.mean(M["cos"][i, ev_members[pe]])))
        mem = ev_members[best]
        desc = next(e["proposed_event_description"] for e in events if e["proposed_event_id"] == best)
        key = set().union(*[M["spec"][j] for j in mem])
        sheet.append(_sheet_row(df.iloc[i], best, desc, float(np.mean(M["cos"][i, mem])),
                                sorted(M["spec"][i] & key)[:8], max(M["shared"][i, j] for j in mem),
                                "different_events", orig_of.get(df.iloc[i]["article_id"], [])))

    sheet_df = pd.DataFrame(sheet).sort_values(["proposed_event_id", "proposed_status", "language", "article_id"])
    save_csv(sheet_df, C.CLEAN_DIR / "event_review_sheet.csv")
    ev_df = pd.DataFrame(events)
    save_csv(ev_df, C.CLEAN_DIR / "proposed_events.csv")

    pairs = pair_sample(df, M, member_event, cand, rng)
    save_csv(pairs, C.CLEAN_DIR / "event_pair_sample.csv")
    save_csv(blind_pairs(pairs), C.CLEAN_DIR / "event_pair_sample_blind.csv")
    merges = merge_suggestions(df, M, ev_df, {e: [i for i, x in member_event.items() if x == e] for e in ev_df["proposed_event_id"]}, keys)
    save_csv(merges, C.CLEAN_DIR / "proposed_event_merges.csv")
    sheet_df = add_review_priority(sheet_df, merges)
    save_csv(sheet_df, C.CLEAN_DIR / "event_review_sheet.csv")
    balance = balance_report(ev_df)
    (C.OUTPUTS_DIR / "event_balance_report.md").write_text(balance["markdown"], encoding="utf-8")

    # sampling_role in the clean table
    in_event = {df.iloc[i]["article_id"]: pe for i, pe in member_event.items()}
    control = (set(pairs["article_id_en"]) | set(pairs["article_id_ur"])) - set(in_event)
    inc = full["collection_status"] != "rejected"
    full.loc[inc, "sampling_role"] = "background"
    full.loc[full["article_id"].isin(control) & inc, "sampling_role"] = "control"
    full.loc[full["article_id"].isin(in_event), "sampling_role"] = "event_candidate"
    full["proposed_event_id"] = full["article_id"].map(in_event)
    save_csv(full, C.CLEAN_DIR / "articles_clean_v2.csv")
    full.to_parquet(C.CLEAN_DIR / "articles_clean_v2.parquet", index=False)

    summary = {
        "signal": signal, "cross_lingual_calibration": M["calibration"], "n_included": len(df), "n_candidates_from_clusters": len(cand),
        "clusters_topic_like": int(rep["topic_like"].sum()), "clusters_total": len(rep),
        "topic_reason_counts": dict(Counter(r for s in rep["topic_reasons"] for r in s.split("; ") if r)),
        "proposed_events": len(ev_df),
        "proposed_events_cross_lingual": int(ev_df["cross_lingual"].sum()) if len(ev_df) else 0,
        "proposed_events_meeting_balance_rule": int(ev_df["meets_balance_rule"].sum()) if len(ev_df) else 0,
        "balance_breakdown": balance["counts"],
        "merge_suggestions": len(merges),
        "merge_suggestions_that_would_meet_balance_rule": int(merges["merged_meets_balance_rule"].sum()) if len(merges) else 0,
        "articles_in_proposed_events": len(member_event),
        "cluster_members_not_placed": len(cand) - len(member_event),
        "review_sheet_rows": len(sheet_df),
        "review_status_counts": sheet_df["proposed_status"].value_counts().to_dict(),
        "review_priority_rows": sheet_df["review_priority"].value_counts().sort_index().to_dict(),
        "review_priority_1_events": int(sheet_df.loc[sheet_df["review_priority"] == 1, "proposed_event_id"].nunique()),
        "pair_sample_total": len(pairs),
        "pair_sample": pairs.groupby(["stratum", "proposed_label"]).size().reset_index(name="n").to_dict("records"),
        "sampling_role": full["sampling_role"].value_counts(dropna=False).to_dict(),
        "thresholds": {k: getattr(C, k) for k in dir(C) if k.startswith(("TOPIC_", "SUBEVENT_", "CONFIRM_", "BALANCE_", "PAIR_"))},
        "cosine_distribution": cosine_distribution(df, M, member_event),
    }
    (C.OUTPUTS_DIR / "event_review_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("thresholds",)}, ensure_ascii=False, indent=1, default=str))
    return summary


def _sheet_row(r, pe, desc, mean_cos, shared, max_shared, status, orig):
    return dict(proposed_event_id=pe, proposed_event_description=desc, article_id=r["article_id"],
                outlet=r["outlet"], language=r["language"], title=r["title"], publication_date=r["publication_date"],
                key_evidence=f"shared anchors: {', '.join(a for a in shared) or 'none'}; "
                             f"mean e5 cosine to event members (cross-lingual calibrated): {mean_cos:.3f}; max shared anchors with one member: {max_shared}; "
                             f"original clusters: {';'.join(orig) or '-'}",
                mean_cosine_to_event=round(mean_cos, 4), proposed_status=status, proposed_by="auto_e5_anchors",
                human_status="", annotator="", notes="")


def cosine_distribution(df, M, member_event):
    """Quantiles of RAW e5 cosine for same-proposed-event vs all cross-lingual pairs."""
    en = [i for i in range(len(df)) if df.iloc[i]["language"] == "English"]
    ur = [i for i in range(len(df)) if df.iloc[i]["language"] == "Urdu"]
    C_ = M["raw_cos"][np.ix_(en, ur)]
    same = [C_[a, b] for a, i in enumerate(en) for b, j in enumerate(ur)
            if i in member_event and member_event.get(i) == member_event.get(j)]
    q = [0.05, 0.25, 0.5, 0.75, 0.95, 0.99]
    return {"all_en_ur_pairs": {str(k): round(float(v), 4) for k, v in zip(q, np.quantile(C_, q))},
            "same_proposed_event_en_ur": {str(k): round(float(v), 4) for k, v in zip(q, np.quantile(same, q))} if same else {}}


def add_review_priority(sheet, merges):
    """review_priority 1 = the row's proposed event can still meet the balance rule: its sheet rows (any proposed
    status) include >= BALANCE_MIN_ENGLISH English and >= BALANCE_MIN_URDU Urdu articles, or it is in a merge
    suggestion. 2 = it cannot become a verified event whatever the labels, so label these last."""
    cnt = sheet.groupby("proposed_event_id")["language"].value_counts().unstack(fill_value=0)
    en = cnt["English"] if "English" in cnt else 0
    ur = cnt["Urdu"] if "Urdu" in cnt else 0
    ok = set(cnt.index[(en >= C.BALANCE_MIN_ENGLISH) & (ur >= C.BALANCE_MIN_URDU)])
    ok |= set(merges["proposed_event_id"]) | set(merges["merge_into"])
    out = sheet.copy()
    out.insert(out.columns.get_loc("proposed_status") + 1, "review_priority",
               out["proposed_event_id"].isin(ok).map({True: 1, False: 2}))
    return out


MERGE_COLUMNS = ["proposed_event_id", "merge_into", "english_a", "urdu_a", "english_b", "urdu_b", "merged_meets_balance_rule",
                 "mean_cosine_between", "shared_key_anchors", "date_range_a", "date_range_b", "description_a", "description_b",
                 "decision", "notes"]


def merge_suggestions(df, M, ev, members, keys):
    """Pairs of proposed events that may be one occurrence split by language (e.g. an English-only and an
    Urdu-only proposal of the same story). Evidence only: the team decides (`decision` = merge | keep_separate)
    and compute_agreement.py --merges applies agreed merges before the balance rule.
    Suggested when: the union has both languages and at least one side is single-language; date ranges are
    within SUBEVENT_MAX_DAY_GAP days; mean calibrated cosine between the two groups >= SUBEVENT_MIN_COSINE;
    and their key anchors share a named entity or >= 2 anchors (one shared number alone is not enough)."""
    meta = ev.set_index("proposed_event_id")
    rows = []
    for a, b in itertools.combinations(sorted(members), 2):
        ea, eb = meta.loc[a], meta.loc[b]
        langs = lambda e: {l for l, n in (("English", e.english), ("Urdu", e.urdu)) if n > 0}
        langs_a, langs_b = langs(ea), langs(eb)
        if (langs_a | langs_b) != {"English", "Urdu"} or (len(langs_a) == 2 and len(langs_b) == 2):
            continue
        if not all(isinstance(x, str) for x in (ea.date_min, ea.date_max, eb.date_min, eb.date_max)):
            continue
        gap = max(0, (max(pd.Timestamp(ea.date_min), pd.Timestamp(eb.date_min)) -
                      min(pd.Timestamp(ea.date_max), pd.Timestamp(eb.date_max))).days)
        if gap > C.SUBEVENT_MAX_DAY_GAP:
            continue
        cos = float(M["cos"][np.ix_(members[a], members[b])].mean())
        shared = sorted(keys[a] & keys[b])
        # a single shared number (e.g. "#10") is weak evidence: need a named entity or >= 2 anchors
        if cos < C.SUBEVENT_MIN_COSINE or not (len(shared) >= 2 or any(not x.startswith("#") for x in shared)):
            continue
        en, ur = int(ea.english + eb.english), int(ea.urdu + eb.urdu)
        rows.append(dict(proposed_event_id=b, merge_into=a, english_a=int(ea.english), urdu_a=int(ea.urdu),
                         english_b=int(eb.english), urdu_b=int(eb.urdu),
                         merged_meets_balance_rule=en >= C.BALANCE_MIN_ENGLISH and ur >= C.BALANCE_MIN_URDU,
                         mean_cosine_between=round(cos, 4), shared_key_anchors=", ".join(shared),
                         date_range_a=f"{ea.date_min} to {ea.date_max}", date_range_b=f"{eb.date_min} to {eb.date_max}",
                         description_a=ea.proposed_event_description.split(" | ")[0],
                         description_b=eb.proposed_event_description.split(" | ")[0], decision="", notes=""))
    out = pd.DataFrame(rows, columns=MERGE_COLUMNS)
    return out.sort_values(["mean_cosine_between", "merge_into"], ascending=[False, True]).reset_index(drop=True)


BLIND_COLUMNS = ["pair_id", "article_id_en", "outlet_en", "date_en", "title_en",
                 "article_id_ur", "outlet_ur", "date_ur", "title_ur", "label", "annotator", "notes"]


def blind_pairs(pairs):
    """Copy of the pair sample for annotators: no stratum, proposed label or similarity scores,
    so the proposal cannot anchor the judgement. Each annotator fills `label` in their own copy."""
    b = pairs.assign(label="", annotator="", notes="")
    return b[BLIND_COLUMNS].sort_values("pair_id").reset_index(drop=True)


def balance_report(ev):
    """Balance rule: an event is usable for EN-vs-UR framing comparison only with
    >= BALANCE_MIN_ENGLISH English and >= BALANCE_MIN_URDU Urdu articles."""
    E, U = C.BALANCE_MIN_ENGLISH, C.BALANCE_MIN_URDU
    if not len(ev):
        return {"counts": {}, "markdown": "# Balance-rule report\n\nNo proposed events.\n"}
    cat = np.select([ev["meets_balance_rule"], ev["cross_lingual"], ev["urdu"].eq(0)],
                    ["meets rule", "cross-lingual, one side short", "English only"], "Urdu only")
    ev = ev.assign(category=cat)
    counts = ev["category"].value_counts().reindex(["meets rule", "cross-lingual, one side short", "English only", "Urdu only"],
                                                   fill_value=0).to_dict()
    arts = ev.groupby("category")["n_articles"].sum().to_dict()
    L = ["# Balance-rule report (proposed events, before human review)", "",
         f"Rule: a proposed event can become a verified event only with at least {E} English and {U} Urdu articles "
         "confirmed by both annotators (`compute_agreement.py` applies it again after review). Generated by "
         "`src/cleaning/event_review.py`; these are proposals, not verified events.", "",
         "| Category | Proposed events | Articles |", "|---|---|---|"]
    L += [f"| {k} | {v} | {arts.get(k, 0)} |" for k, v in counts.items()]
    L += [f"| **Total** | **{len(ev)}** | **{int(ev['n_articles'].sum())}** |", "",
          "## Events that meet the rule", "", "| Proposed event | English | Urdu | Outlets | Dates | Description |", "|---|---|---|---|---|---|"]
    for r in ev[ev["category"] == "meets rule"].itertuples():
        d = r.date_min if r.date_min == r.date_max else f"{r.date_min} to {r.date_max}"
        L.append(f"| {r.proposed_event_id} | {r.english} | {r.urdu} | {r.outlets} | {d} | {r.proposed_event_description.split(' | ')[0]} |")
    near = ev[ev["category"] == "cross-lingual, one side short"]
    L += ["", f"## Cross-lingual but one side short ({len(near)})", "",
          "Reviewers may still confirm extra articles for these from the review sheet rows marked `different_events`.", "",
          "| Proposed event | English | Urdu | Description |", "|---|---|---|---|"]
    L += [f"| {r.proposed_event_id} | {r.english} | {r.urdu} | {r.proposed_event_description.split(' | ')[0]} |" for r in near.itertuples()]
    return {"counts": {k: int(v) for k, v in counts.items()}, "markdown": "\n".join(L) + "\n"}


def pair_sample(df, M, member_event, cand, rng):
    """~PAIR_SAMPLE_SIZE cross-lingual (English, Urdu) pairs, stratified:
       A  proposed match         : both in the same proposed event              (40%)
       B  hard negative          : same original cluster, different/no proposed event (30%)
       C  similar, unlinked      : top-cosine EN-UR pairs not in the same proposed event (15%)
       D  random negative        : random EN-UR pair                             (15%)
    Annotators label without seeing proposed_label (hide that column when sharing)."""
    n = C.PAIR_SAMPLE_SIZE
    quota = {"A_proposed_match": int(n * .40), "B_same_cluster_hard_negative": int(n * .30),
             "C_high_similarity_unlinked": int(n * .15)}
    quota["D_random_negative"] = n - sum(quota.values())
    en = [i for i in range(len(df)) if df.iloc[i]["language"] == "English"]
    ur = [i for i in range(len(df)) if df.iloc[i]["language"] == "Urdu"]
    clus = {}
    for i in cand:
        for c in str(df.iloc[i]["event_id_original"] or "").split(";"):
            if c:
                clus.setdefault(i, set()).add(c)
    same_ev = lambda i, j: i in member_event and member_event.get(i) == member_event.get(j)
    pools = {
        "A_proposed_match": [(i, j) for i in en for j in ur if same_ev(i, j)],
        "B_same_cluster_hard_negative": [(i, j) for i in en for j in ur
                                         if clus.get(i, set()) & clus.get(j, set()) and not same_ev(i, j)],
    }
    cosp = sorted(((M["cos"][i, j], i, j) for i in en for j in ur if not same_ev(i, j)), reverse=True)
    pools["C_high_similarity_unlinked"] = [(i, j) for _, i, j in cosp[:400]]
    pools["D_random_negative"] = [(i, j) for i, j in ((rng.choice(en), rng.choice(ur)) for _ in range(5000))
                                  if not same_ev(i, j)]
    used, rows = set(), []
    carry = 0  # quota a stratum cannot fill passes to the next stratum (order A -> B -> C -> D)
    for stratum, q in quota.items():
        q += carry
        pool = [p for p in dict.fromkeys(pools[stratum]) if p not in used]
        # spread over events / articles: shuffle, then cap 3 pairs per English article
        rng.shuffle(pool)
        per_art = Counter()
        take = []
        for p in pool:
            if per_art[p[0]] < 3 and per_art[p[1]] < 3:
                take.append(p)
                per_art[p[0]] += 1
                per_art[p[1]] += 1
            if len(take) == q:
                break
        carry = q - len(take)
        for i, j in take:
            used.add((i, j))
            a, b = df.iloc[i], df.iloc[j]
            rows.append(dict(stratum=stratum, article_id_en=a["article_id"], article_id_ur=b["article_id"],
                             outlet_en=a["outlet"], outlet_ur=b["outlet"], title_en=a["title"], title_ur=b["title"],
                             date_en=a["publication_date"], date_ur=b["publication_date"],
                             e5_cosine=round(float(M["raw_cos"][i, j]), 4),
                             e5_cosine_calibrated=round(float(M["cos"][i, j]), 4), shared_specific_anchors=int(M["shared"][i, j]),
                             proposed_label="same_event" if same_ev(i, j) else "different_event",
                             annotator_1_label="", annotator_2_label="", notes=""))
    out = pd.DataFrame(rows).sample(frac=1, random_state=C.RANDOM_SEED).reset_index(drop=True)
    out.insert(0, "pair_id", [f"P{k:03d}" for k in range(1, len(out) + 1)])
    return out


if __name__ == "__main__":
    main()
