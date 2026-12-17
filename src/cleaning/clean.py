"""
Phase 2: build data/cleaned/articles_clean_v2.csv (+ .parquet) and rejected_articles.csv.

Inputs : data/main_1000_articles.csv (never modified), data/interim/refetch_results.csv
Outputs: data/cleaned/articles_clean_v2.{csv,parquet}, data/cleaned/rejected_articles.csv,
         data/cleaned/translation_candidates.csv, outputs/cleaning_examples.md,
         outputs/cleaning_stats.json
"""

import json
import re
from collections import Counter

import numpy as np
import pandas as pd

from . import config as C
from .boilerplate import clean_boilerplate, split_paras
from .dedup import find_duplicates, translation_candidates
from .dates import event_date_from_text
from .embed import embed_articles
from .headline_check import check as headline_body_check
from .language import non_article_reason, script_shares, script_status
from .normalize import normalize_text
from .schema import COLUMN_ORDER
from .taxonomy import OPINION_LABELS, map_domain
from .utils import is_blank, load_csv, save_csv, strip_html, window_status

PKT = "Asia/Karachi"


def to_pkt_date(s):
    if is_blank(s):
        return None
    ts = pd.to_datetime(s, utc=True, errors="coerce", format="ISO8601")
    return None if pd.isna(ts) else ts.tz_convert(PKT).strftime("%Y-%m-%d")


def _days(a, b):
    if not a or not b:
        return None
    return abs((pd.Timestamp(a) - pd.Timestamp(b)).days)


def decide_refetch(row, ref):
    """Return (refetch_status, use_refetched: bool, date_ok: bool)."""
    if ref is None:
        return "not_refetched", False, False
    if ref["fetch_status"] == "failed":
        return "fetch_failed", False, False
    title_ok = (ref["title_similarity"] or 0) >= C.TITLE_MATCH_MIN
    if row["outlet"] == "Jang":
        d = ref["date_recovered"]
        date_ok = bool(d) and (ref["date_candidate_spread_days"] or 0) <= C.DATE_CONSISTENCY_MAX_DAYS \
            and d <= C.COLLECTION_END_DATE
    else:
        gap = _days(ref["date_recovered"], to_pkt_date(row["publication_date"]))
        date_ok = gap is not None and gap <= C.DATE_CONSISTENCY_MAX_DAYS
    if not title_ok:
        return "title_mismatch", False, date_ok
    if is_blank(ref["text_refetched"]) or (ref["refetched_words"] or 0) < C.REFETCH_MIN_BODY_WORDS:
        return "no_body", False, date_ok
    if not date_ok:
        return "date_inconsistent", False, date_ok
    if row["outlet"] == "Jang" or ref["stored_truncated"]:
        return "accepted", True, date_ok
    return "not_needed", False, date_ok   # stored body confirmed complete; keep it


def main(use_embeddings=True, out_dir=None):
    """out_dir=None writes the real outputs (data/cleaned/, outputs/). A preview run
    (e.g. without embeddings) passes out_dir so nothing final is overwritten."""
    clean_dir = out_dir or C.CLEAN_DIR
    rep_dir = out_dir or C.OUTPUTS_DIR
    clean_dir.mkdir(parents=True, exist_ok=True)
    df = load_csv(C.MAIN_CSV)
    rp = C.INTERIM_DIR / "refetch_results.csv"
    refs = {}
    if rp.exists():
        r = load_csv(rp)
        for c in ["title_similarity", "refetched_words", "stored_words", "date_candidate_spread_days"]:
            r[c] = pd.to_numeric(r[c], errors="coerce")
        r["stored_truncated"] = r["stored_truncated"].eq("True")
        r = r.replace({np.nan: None})
        refs = {x["article_id"]: x for x in r.to_dict("records")}

    rule_hits = Counter()
    rule_hits_by_outlet = {}
    rows, rejections = [], []

    def reject(rec, stage, reason, details=""):
        rejections.append(dict(article_id=rec["article_id"], url=rec["url"], outlet=rec["outlet"],
                               language=rec["language"], rejection_stage=stage,
                               rejection_reason=reason, details=details))

    for _, row in df.iterrows():
        rec = row.to_dict()
        ref = refs.get(row["article_id"])
        status, use_ref, date_ok = decide_refetch(row, ref)

        # text_clean
        if use_ref:
            body, hits = clean_boilerplate(ref["text_refetched"], row["outlet"], source="refetched", title=row["title"])
            src = "refetched"
        else:
            body, hits = clean_boilerplate(row["text"], row["outlet"], source="stored", title=row["title"])
            src = "stored_cleaned"
        rule_hits += hits
        rule_hits_by_outlet.setdefault(row["outlet"], Counter()).update(hits)
        tc = normalize_text(body, row["language"])
        rec.update(text_clean=tc, text_source=src, refetch_status=status,
                   text_refetched=(ref or {}).get("text_refetched"),
                   word_count=len(tc.split()), char_count=len(tc))
        rec["words_removed_vs_stored"] = len(str(row["text"]).split()) - rec["word_count"]

        # dates
        rec["publication_date_original"] = row["publication_date"]
        if row["outlet"] == "Jang":
            # the stored Jang timestamps are collection times -> only page evidence counts
            if ref and ref["fetch_status"] != "failed" and ref["date_recovered"] and status != "title_mismatch" and date_ok:
                rec.update(publication_date=ref["date_recovered"], date_source=ref["date_source"], date_raw=ref["date_raw"])
            else:
                why = status if status != "accepted" else "no_consistent_date_on_page"
                rec.update(publication_date=None, date_source="unrecoverable", date_raw=f"unrecoverable: {why}")
        else:
            rec.update(publication_date=to_pkt_date(row["publication_date"]), date_source="rss_pubdate",
                       date_raw=row["publication_date"])
        rec["in_window"] = window_status(pd.Timestamp(rec["publication_date"]) if rec["publication_date"] else None)
        # event_date stays empty: an automatic extraction was only 68% right on a full check of its 47 hits,
        # so the dates are offered as unverified CANDIDATES for the team's review (see dates.event_date_from_text)
        ev_iso, ev_raw = event_date_from_text(tc, row["language"], rec["publication_date"],
                                              C.EVENT_DATE_MAX_DAYS_BEFORE)
        rec.update(event_date=None, event_date_candidate=ev_iso, event_date_candidate_raw=ev_raw)

        # snippet status
        flagged = ref is not None and str(ref.get("selection_reason", "")).startswith(("snippet_flag", "broken_flag"))
        confirmed = status in ("accepted", "not_needed")
        rec["is_snippet"] = bool(flagged and not confirmed)

        # summary
        s = strip_html(row["summary"])
        first_para = (split_paras(tc) or [""])[0]
        if not s or (len(s.split()) >= 0.9 * max(len(str(row["text"]).split()), 1)):
            rec["summary"], rec["summary_source"] = first_para, "first_paragraph_of_text_clean"
        else:
            rec["summary"], rec["summary_source"] = s, "rss_summary_html_stripped"

        # author
        a = row["author"]
        if isinstance(a, str):
            a = re.sub(r"none@none\.com\s*", "", a).strip().strip("()").strip() or None
        rec["author"] = a

        # article type
        if rec["is_snippet"]:
            rec["article_type"] = "snippet"
        elif (row["category"] or "") in OPINION_LABELS:
            rec["article_type"] = "opinion"

        # language & relevance
        sh = script_shares(tc)["arabic_share"]
        rec["arabic_script_share"] = None if sh is None else round(sh, 4)
        rec["script_status"] = script_status(tc, row["language"])
        rec["_rejected"] = False
        if rec["script_status"] in ("wrong_language", "no_letters"):
            reject(rec, "language_check", rec["script_status"], f"arabic_script_share={rec['arabic_script_share']}")
            rec["_rejected"] = True
        else:
            why = non_article_reason(row["title"], tc, C.MIN_BODY_WORDS)
            if why:
                reject(rec, "relevance_check", why, f"word_count={rec['word_count']}; text_source={src}")
                rec["_rejected"] = True

        # taxonomy
        rec["domain_original"] = row["category"]
        rec["domain_category"], rec["domain_source"] = map_domain(row["category"], row["title"], tc)
        rec["event_id_original"] = row["event_id"]
        rec["event_id"] = None
        rows.append(rec)

    out = pd.DataFrame(rows)

    # duplicates (within language, among rows still included)
    inc = out[~out["_rejected"]]
    dups = find_duplicates(inc)
    out["duplicate_of"] = None
    for d in dups.itertuples():
        i = out.index[out["article_id"] == d.article_id][0]
        out.at[i, "duplicate_of"] = d.duplicate_of
        out.at[i, "_rejected"] = True
        reject(out.loc[i], "deduplication", d.dup_type,
               f"kept={d.duplicate_of}; similarity={d.similarity}; same_outlet={d.same_outlet}")
    save_csv(dups, C.INTERIM_DIR / "duplicates.csv")

    # length flags (per outlet, IQR on log words, included rows)
    out["length_flag"] = None
    fences = {}
    for o, g in out[~out["_rejected"]].groupby("outlet"):
        lw = np.log(g["word_count"].clip(lower=1))
        q1, q3 = lw.quantile([0.25, 0.75])
        lo, hi = q1 - C.IQR_MULTIPLIER * (q3 - q1), q3 + C.IQR_MULTIPLIER * (q3 - q1)
        fences[o] = {"low_words": round(float(np.exp(lo)), 1), "high_words": round(float(np.exp(hi)), 1)}
        out.loc[g.index, "length_flag"] = np.where(lw < lo, "too_short", np.where(lw > hi, "too_long", "normal"))

    # embeddings + translation flags
    inc = out[~out["_rejected"]].reset_index()
    emb = embed_articles(inc) if use_embeddings else None
    out["possible_translation_of"] = None
    out["translation_cosine"] = None
    tc_df = translation_candidates(inc, emb)
    if len(tc_df):
        save_csv(tc_df, clean_dir / "translation_candidates.csv")
        for p in tc_df[tc_df["flagged"]].itertuples():
            for a, b in [(p.tribune_id, p.express_id), (p.express_id, p.tribune_id)]:
                i = out.index[out["article_id"] == a][0]
                out.at[i, "possible_translation_of"] = b
                out.at[i, "translation_cosine"] = p.cosine
    # headline-vs-body consistency (flag only)
    out["headline_body_cosine"] = None
    out["headline_body_rank"] = None
    out["headline_body_flag"] = None
    hb_stats = {}
    if use_embeddings:
        hb, hb_stats = headline_body_check(inc)
        if hb is not None:
            hb_map = hb.set_index("article_id")
            for col in ["headline_body_cosine", "headline_body_rank", "headline_body_flag"]:
                out[col] = out["article_id"].map(hb_map[col])
            save_csv(hb.merge(inc[["article_id", "outlet", "language", "title"]], on="article_id")
                     .sort_values(["headline_body_flag", "headline_body_rank"], ascending=[False, False]),
                     C.INTERIM_DIR / "headline_body_check.csv")
    if emb is not None and out_dir is None:
        np.save(C.ROOT / "embeddings" / "e5" / "included_article_vectors.npy", emb)
        inc[["article_id"]].to_csv(C.ROOT / "embeddings" / "e5" / "included_article_ids.csv", index=False)

    # status / roles
    out["collection_status"] = np.where(out["_rejected"], "rejected", np.where(out["is_snippet"], "partial", "complete"))
    out["sampling_role"] = np.where(out["_rejected"], None, "background")  # updated by event_review.py
    out["proposed_event_id"] = None
    out["cleaning_version"] = C.CLEANING_VERSION

    final = out[COLUMN_ORDER]
    save_csv(final, clean_dir / "articles_clean_v2.csv")
    final.to_parquet(clean_dir / "articles_clean_v2.parquet", index=False)
    rej = pd.DataFrame(rejections, columns=["article_id", "url", "outlet", "language", "rejection_stage",
                                            "rejection_reason", "details"])
    save_csv(rej, clean_dir / "rejected_articles.csv")

    stats = build_stats(df, out, rej, rule_hits, rule_hits_by_outlet, fences, dups, tc_df, refs)
    stats["headline_body_check"] = hb_stats
    stats["headline_body_flagged_ids"] = out.loc[out["headline_body_flag"].eq(True), "article_id"].tolist()
    ii = out[~out["_rejected"]]
    stats["event_date_candidate"] = {"found": int(ii["event_date_candidate"].notna().sum()), "of_included": int(len(ii)),
                           "by_outlet": ii.groupby("outlet")["event_date_candidate"].apply(lambda s: int(s.notna().sum())).to_dict(),
                           "lag_days_publication_minus_candidate": (pd.to_datetime(ii["publication_date"]) -
                               pd.to_datetime(ii["event_date_candidate"])).dt.days.dropna().astype(int).value_counts().sort_index().to_dict()}
    (rep_dir / "cleaning_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    write_examples(df, out, rep_dir)
    print(json.dumps({k: stats[k] for k in ["final_rows_by_outlet", "rejections_by_reason", "text_source_by_outlet",
                                            "date_source_by_outlet"]}, ensure_ascii=False, indent=1, default=str))
    return final


def build_stats(df, out, rej, hits, hits_by_outlet, fences, dups, tc_df, refs):
    inc = out[~out["_rejected"]]
    s = {"config": {k: getattr(C, k) for k in dir(C) if k.isupper() and not k.endswith(("_DIR", "_CSV", "CSVS", "ROOT"))}}
    s["n_input"] = len(df)
    s["n_rejected"] = int(out["_rejected"].sum())
    s["n_final"] = int(len(inc))
    s["final_rows_by_outlet"] = inc.groupby(["outlet", "language"]).size().reset_index(name="n").to_dict("records")
    s["final_by_language"] = inc["language"].value_counts().to_dict()
    s["rejections_by_reason"] = rej.groupby(["rejection_stage", "rejection_reason"]).size().reset_index(name="n").to_dict("records")
    s["rejections_by_outlet_reason"] = rej.groupby(["outlet", "rejection_reason"]).size().reset_index(name="n").to_dict("records")
    s["boilerplate_rule_hits"] = dict(hits)
    s["boilerplate_rule_hits_by_outlet"] = {o: dict(c) for o, c in hits_by_outlet.items()}
    s["text_source_by_outlet"] = {o: g["text_source"].value_counts().to_dict() for o, g in out.groupby("outlet")}
    s["refetch_status_by_outlet"] = {o: g["refetch_status"].value_counts().to_dict() for o, g in out.groupby("outlet")}
    s["date_source_by_outlet"] = {o: g["date_source"].value_counts().to_dict() for o, g in out.groupby("outlet")}
    s["in_window_by_outlet_all_rows"] = {o: g["in_window"].value_counts().to_dict() for o, g in out.groupby("outlet")}
    s["in_window_by_outlet_final"] = {o: g["in_window"].value_counts().to_dict() for o, g in inc.groupby("outlet")}
    j = out[out["outlet"] == "Jang"]
    s["jang_words_removed"] = {
        "stored_mean_words": round(float(j["text"].str.split().str.len().mean()), 1),
        "clean_mean_words": round(float(j["word_count"].mean()), 1),
        "removed_mean": round(float(j["words_removed_vs_stored"].mean()), 1),
        "removed_median": float(j["words_removed_vs_stored"].median()),
        "removed_share_mean": round(float((j["words_removed_vs_stored"] / j["text"].str.split().str.len()).mean()), 3),
    }
    # how well the stored-text fallback reproduces the refetched body (Jang)
    from .utils import char_ngrams, jaccard
    agree = []
    for r in j.itertuples():
        ref = refs.get(r.article_id)
        if ref and not is_blank(ref.get("text_refetched")):
            stored_c, _ = clean_boilerplate(r.text, "Jang", "stored")
            ref_c, _ = clean_boilerplate(ref["text_refetched"], "Jang", "refetched")
            agree.append(jaccard(char_ngrams(normalize_text(stored_c, "Urdu")), char_ngrams(normalize_text(ref_c, "Urdu"))))
    if agree:
        a = pd.Series(agree)
        s["jang_fallback_vs_refetched_char3_jaccard"] = {"n": len(a), "mean": round(a.mean(), 3), "median": round(a.median(), 3),
                                                        "share_ge_0.9": round(float((a >= 0.9).mean()), 3)}
    s["length_by_outlet_final"] = inc.groupby("outlet")["word_count"].describe().round(1).to_dict("index")
    s["length_by_outlet_stored"] = df.assign(w=df["text"].str.split().str.len()).groupby("outlet")["w"].describe().round(1).to_dict("index")
    s["length_fences"] = fences
    s["length_flag_by_outlet"] = {o: g["length_flag"].value_counts().to_dict() for o, g in inc.groupby("outlet")}
    s["script_status"] = out["script_status"].value_counts().to_dict()
    s["mixed_script_ids"] = out.loc[out["script_status"] == "mixed_script", "article_id"].tolist()
    s["duplicates"] = {"rejected": len(dups), "by_type": dups["dup_type"].value_counts().to_dict() if len(dups) else {},
                       "cross_outlet": int((~dups["same_outlet"].astype(bool)).sum()) if len(dups) else 0}
    s["translation_flags"] = int(inc["possible_translation_of"].notna().sum() // 2) if "possible_translation_of" in inc else 0
    if len(tc_df):
        s["translation_cosine_quantiles_top1"] = tc_df.groupby("tribune_id")["cosine"].max().quantile([.5, .75, .9, .95, .99]).round(4).to_dict()
    s["domain_by_source"] = inc["domain_source"].value_counts().to_dict()
    s["domain_by_language"] = pd.crosstab(inc["domain_category"], inc["language"]).to_dict("index")
    s["article_type"] = out["article_type"].value_counts().to_dict()
    s["collection_status"] = out["collection_status"].value_counts().to_dict()
    s["is_snippet"] = int(out["is_snippet"].sum())
    s["summary_source"] = out["summary_source"].value_counts().to_dict()
    # express / english validation
    s["refetch_detail"] = {}
    for o, g in out[out["refetch_status"] != "not_refetched"].groupby("outlet"):
        ids = g["article_id"].tolist()
        rr = [refs[i] for i in ids if i in refs]
        s["refetch_detail"][o] = {
            "refetched": len(rr),
            "stored_truncated": int(sum(bool(x["stored_truncated"]) for x in rr)),
            "date_agrees_with_stored_within_1d": int(sum(
                1 for x in rr if x["date_recovered"] and (d := _days(x["date_recovered"], to_pkt_date(x["stored_publication_date"]))) is not None and d <= 1)),
            "title_similarity_mean": round(float(np.mean([x["title_similarity"] or 0 for x in rr])), 3),
        }
    return s


def write_examples(df, out, rep_dir=C.OUTPUTS_DIR, per_outlet=4):
    """Before/after examples: the rows where the most text was removed, per outlet,
    plus one row per specific rule (deterministic)."""
    L = ["# Cleaning examples (before → after)", "",
         "Generated by `src/cleaning/clean.py`. For each outlet: the articles where cleaning removed the most "
         "words, so the rules can be checked on their hardest cases. `before` = stored `text`; `after` = `text_clean`. "
         "Long texts are shortened to their beginning and end (marked `[…]`).", ""]

    def short(t, n=700):
        t = (t or "").replace("\n\n", " ¶ ")
        return t if len(t) <= 2 * n else t[:n] + " […] " + t[-n:]
    for o in ["Jang", "The Express Tribune", "Dawn", "Daily Express"]:
        g = out[out["outlet"] == o].copy()
        g = g.sort_values(["words_removed_vs_stored", "article_id"], ascending=[False, True]).head(per_outlet)
        L += [f"## {o}", ""]
        for r in g.itertuples():
            L += [f"### {r.article_id}: {r.title}", "",
                  f"- words: {len(str(r.text).split())} → {r.word_count} (removed {r.words_removed_vs_stored}); "
                  f"text_source = `{r.text_source}`; refetch_status = `{r.refetch_status}`", "",
                  "**Before (stored `text`):**", "", "> " + short(r.text), "",
                  "**After (`text_clean`):**", "", "> " + short(r.text_clean), ""]
    (rep_dir / "cleaning_examples.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-embeddings", action="store_true", help="skip e5 (translation flags stay empty)")
    ap.add_argument("--preview-dir", help="write outputs here instead of data/cleaned + outputs/")
    a = ap.parse_args()
    from pathlib import Path
    main(use_embeddings=not a.no_embeddings, out_dir=Path(a.preview_dir) if a.preview_dir else None)
