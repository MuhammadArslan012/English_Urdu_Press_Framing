"""
Baseline (or post-cleaning) audit of the article corpus and event clusters.

Usage:
    python -m src.cleaning.audit                # audits the original data -> audit_before.*
    python -m src.cleaning.audit --after        # audits data/cleaned/articles_clean_v2.csv -> audit_after.*
"""

import argparse
import ast
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from . import config as C
from .language import script_shares
from .utils import (char_ngrams, is_blank, jaccard, load_csv, md5_norm,
                    parse_pub_date, strip_html, window_status)

OUTLET_ORDER = ["Dawn", "The Express Tribune", "Jang", "Daily Express"]


# ── helpers ───────────────────────────────────────────────────────────────────

def _len_stats(s: pd.Series) -> dict:
    s = s.astype(float)
    return {
        "mean": round(s.mean(), 1), "median": round(s.median(), 1),
        "min": int(s.min()), "max": int(s.max()),
        "p5": round(s.quantile(0.05), 1), "p95": round(s.quantile(0.95), 1),
    }


def _repeated_paragraph_share(text: str) -> float:
    """Share of characters that sit in paragraphs occurring 2+ times in the same text.
    Jang's 'latest news' ticker repeats each headline+lede card, so this is a
    direct indicator of ticker leakage."""
    if is_blank(text):
        return 0.0
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    cnt = Counter(paras)
    rep = sum(len(p) for p in paras if cnt[p] > 1)
    return rep / max(sum(len(p) for p in paras), 1)


def load_event_specs(path: Path):
    """Read EVENT_SPECS from refine_and_link_1000_events.py without executing it
    (the script overwrites data/ files at import time)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == "EVENT_SPECS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError("EVENT_SPECS not found")


def reproduce_event_linking(df: pd.DataFrame, specs) -> dict:
    """Exact re-implementation of the matching loop in refine_and_link_1000_events.py."""
    cluster_articles = {s["id"]: [] for s in specs}
    for _, row in df.iterrows():
        title = row["title"] if isinstance(row["title"], str) else "nan"
        summary = row["summary"] if isinstance(row["summary"], str) else "nan"
        text = row["text"] if isinstance(row["text"], str) else ""
        content = f"{title} {summary} {text[:1000]}".lower()
        lang = str(row["language"]).strip().title()
        for s in specs:
            pats = s["en_terms"] if lang == "English" else s["ur_terms"] if lang == "Urdu" else []
            flags = re.IGNORECASE if lang == "English" else 0
            if any(re.search(p, content, flags) for p in pats):
                cluster_articles[s["id"]].append(row["article_id"])
    return cluster_articles


# ── audit ─────────────────────────────────────────────────────────────────────

def audit(df: pd.DataFrame, clusters: pd.DataFrame | None, batches=None,
          text_col: str = "text", event_specs_path: Path | None = None) -> dict:
    out = {}
    df = df.copy()
    out["n_rows"] = len(df)
    out["columns"] = list(df.columns)
    out["dtypes"] = {c: str(t) for c, t in df.dtypes.items()}
    out["duplicate_article_ids"] = int(df["article_id"].duplicated().sum())
    out["duplicate_urls"] = int(df["url"].duplicated().sum())

    # batches
    if batches is not None:
        b = pd.concat(batches, ignore_index=True)
        merged = b.merge(df[["url", "article_id"]], on="url", how="left", suffixes=("_batch", "_main"))
        out["batches"] = {
            "rows_per_batch": [len(x) for x in batches],
            "sum_rows": len(b),
            "batch_url_overlap": int(batches[0]["url"].isin(batches[1]["url"]).sum()),
            "batch_urls_found_in_main": int(merged["article_id_main"].notna().sum()),
            "main_urls_found_in_batches": int(df["url"].isin(b["url"]).sum()),
            "same_article_id_as_main": int((merged["article_id_batch"] == merged["article_id_main"]).sum()),
            "batch_id_ranges": [[x["article_id"].min(), x["article_id"].max()] for x in batches],
            "batch_duplicate_ids_across_batches": int(batches[0]["article_id"].isin(batches[1]["article_id"]).sum()),
        }

    # counts
    out["per_outlet_language"] = (df.groupby(["outlet", "language"]).size()
                                  .reset_index(name="n").to_dict("records"))
    out["per_language"] = df["language"].value_counts().to_dict()
    out["collection_method_by_outlet"] = {
        o: g["collection_method"].value_counts().to_dict() for o, g in df.groupby("outlet")}
    for c in ["collection_status", "article_type"]:
        if c in df:
            out[f"{c}_values"] = df[c].value_counts(dropna=False).to_dict()

    # missing (NaN or blank) per column per outlet
    miss = df.apply(lambda col: col.map(is_blank)).groupby(df["outlet"]).sum()
    out["missing_by_outlet"] = {o: {c: int(v) for c, v in r.items() if v} for o, r in miss.iterrows()}

    # dates
    df["_pub"] = df["publication_date"].map(parse_pub_date)
    df["_win"] = df["_pub"].map(window_status)
    df["_has_micro"] = df["publication_date"].fillna("").str.contains(r"\.\d{6}")
    dates = {}
    for o, g in df.groupby("outlet"):
        vc = g["_win"].value_counts()
        dates[o] = {
            "in_window": int(vc.get("True", 0)),
            "out_of_window": int(vc.get("False", 0)),
            "missing": int(vc.get("unknown", 0)),
            "min": str(g["_pub"].min()) if g["_pub"].notna().any() else None,
            "max": str(g["_pub"].max()) if g["_pub"].notna().any() else None,
            "timestamps_with_microseconds": int(g["_has_micro"].sum()),
            "distinct_minutes": int(g["_pub"].dropna().dt.floor("min").nunique()),
        }
        oow = g[g["_win"] == "False"]["_pub"]
        if len(oow):
            dates[o]["out_of_window_by_year_month"] = oow.dt.strftime("%Y-%m").value_counts().sort_index().to_dict()
        inw = g[g["_win"] == "True"]["_pub"]
        if len(inw):
            dates[o]["in_window_by_month"] = inw.dt.strftime("%Y-%m").value_counts().sort_index().to_dict()
    out["dates"] = dates

    # lengths
    df["_words"] = df[text_col].map(lambda s: len(s.split()) if isinstance(s, str) else 0)
    df["_chars"] = df[text_col].map(lambda s: len(s) if isinstance(s, str) else 0)
    out["length"] = {o: {"words": _len_stats(g["_words"]), "chars": _len_stats(g["_chars"])}
                     for o, g in df.groupby("outlet")}

    # boilerplate indicators
    df["_rep_share"] = df[text_col].map(_repeated_paragraph_share)
    tail = df[text_col].fillna("").str[-300:]
    out["boilerplate_indicators"] = {
        o: {
            "articles_with_repeated_paragraphs": int((g["_rep_share"] > 0).sum()),
            "mean_repeated_char_share": round(float(g["_rep_share"].mean()), 3),
            "text_ends_with_COMMENTS": int(tail[g.index].str.strip().str.endswith("COMMENTS").sum()),
            "mentions_comments_faq": int(g[text_col].fillna("").str.contains("Comments FAQ|Comments are moderated").sum()),
        } for o, g in df.groupby("outlet")}

    # snippet suspects
    summ = df["summary"].map(strip_html) if "summary" in df else pd.Series("", index=df.index)
    df["_sum_sim"] = [jaccard(char_ngrams(t or ""), char_ngrams(s)) if s else np.nan
                      for t, s in zip(df[text_col].fillna(""), summ)]
    df["_sum_words"] = summ.map(lambda s: len(s.split()))
    sn = {}
    for o, g in df.groupby("outlet"):
        sn[o] = {
            "summary_present": int((g["_sum_words"] > 0).sum()),
            "text_near_identical_to_summary": int((g["_sum_sim"] >= C.SNIPPET_SUMMARY_SIMILARITY).sum()),
            "text_starts_with_summary": int(sum(
                bool(s) and isinstance(t, str) and t.strip().startswith(s[:80])
                for t, s in zip(g[text_col], summ[g.index]))),
            f"text_below_{C.SNIPPET_MAX_WORDS}_words": int((g["_words"] < C.SNIPPET_MAX_WORDS).sum()),
            "text_words_le_summary_words_x2": int(((g["_sum_words"] > 0) & (g["_words"] <= 2 * g["_sum_words"])).sum()),
            "collection_method_rss_fallback": int(g["collection_method"].fillna("").str.contains("fallback").sum()),
        }
    out["snippet_check"] = sn

    # script
    sh = df[text_col].map(lambda t: script_shares(t)["arabic_share"])
    df["_ar"] = sh
    sc = {}
    for (o, l), g in df.groupby(["outlet", "language"]):
        s = g["_ar"].dropna()
        bad = (s < C.URDU_MIN_ARABIC_SHARE) if l == "Urdu" else (s > C.ENGLISH_MAX_ARABIC_SHARE)
        sc[o] = {"language": l, "arabic_share_min": round(float(s.min()), 3),
                 "arabic_share_median": round(float(s.median()), 3),
                 "arabic_share_max": round(float(s.max()), 3),
                 "script_mismatches": int(bad.sum()),
                 "mismatch_ids": g.loc[bad[bad].index, "article_id"].tolist()}
    out["script_check"] = sc
    out["_per_article_script"] = df[["article_id", "_ar"]].rename(columns={"_ar": "arabic_share"})

    # duplicates
    h = df[text_col].fillna("").map(md5_norm)
    out["exact_duplicate_texts"] = int(h.duplicated().sum())
    out["exact_duplicate_titles"] = int(df["title"].fillna("").map(md5_norm).duplicated().sum())
    nd = {}
    for lang, g in df.groupby("language"):
        X = TfidfVectorizer(analyzer="char_wb", ngram_range=C.CHAR_NGRAM_RANGE, min_df=1,
                            sublinear_tf=True).fit_transform(g[text_col].fillna(""))
        S = cosine_similarity(X)
        iu = np.triu_indices_from(S, k=1)
        sims = S[iu]
        mask = sims >= C.NEAR_DUP_COSINE
        ids = g["article_id"].to_numpy()
        pairs = [(ids[i], ids[j], round(float(S[i, j]), 3))
                 for i, j in zip(iu[0][mask], iu[1][mask])]
        nd[lang] = {"pairs_at_or_above_threshold": int(mask.sum()),
                    "articles_involved": len({p[0] for p in pairs} | {p[1] for p in pairs}),
                    "pairs": pairs[:50]}
    out["near_duplicates"] = {"threshold_cosine": C.NEAR_DUP_COSINE, "by_language": nd}

    # schema
    out["schema"] = {
        "designed_fields": C.DESIGNED_SCHEMA,
        "missing_from_csv": [c for c in C.DESIGNED_SCHEMA if c not in df.columns],
        "extra_in_csv": [c for c in df.columns if c not in C.DESIGNED_SCHEMA and not c.startswith("_")],
    }

    # clusters
    if clusters is not None:
        out["clusters"] = audit_clusters(df, clusters, event_specs_path)
    return out


def audit_clusters(df, clusters, event_specs_path):
    res = {}
    m = clusters.assign(aid=clusters["article_ids"].fillna("").str.split(";")).explode("aid")
    m = m[m["aid"] != ""]
    m = m.merge(df[["article_id", "language", "outlet", "_pub"]], left_on="aid",
                right_on="article_id", how="left")
    res["n_clusters"] = int(clusters["event_id"].nunique())
    res["assignments_in_cluster_file"] = int(len(m))
    res["unique_articles_in_cluster_file"] = int(m["aid"].nunique())
    res["sum_total_articles_column"] = int(clusters["total_articles"].astype(int).sum())
    res["ids_not_found_in_main"] = int(m["article_id"].isna().sum())
    per_art = m.groupby("aid").size()
    res["articles_in_more_than_one_cluster"] = int((per_art > 1).sum())
    res["clusters_per_article_distribution"] = {int(k): int(v) for k, v in per_art.value_counts().sort_index().items()}
    res["extra_assignments_from_multi_membership"] = int(len(m) - m["aid"].nunique())

    ev = df["event_id"].fillna("") if "event_id" in df else pd.Series("", index=df.index)
    res["main_csv_articles_with_event_id"] = int((ev != "").sum())
    res["main_csv_event_id_assignments"] = int(ev[ev != ""].str.split(";").map(len).sum())

    multi = set(per_art[per_art > 1].index)
    rows = []
    for eid, g in m.groupby("event_id"):
        pub = g["_pub"].dropna()
        rows.append({
            "event_id": eid,
            "event_title": clusters.loc[clusters["event_id"] == eid, "event_title"].iloc[0],
            "domain_category": clusters.loc[clusters["event_id"] == eid, "domain_category"].iloc[0],
            "n_articles": int(len(g)),
            "english": int((g["language"] == "English").sum()),
            "urdu": int((g["language"] == "Urdu").sum()),
            "n_outlets": int(g["outlet"].nunique()),
            "date_min": str(pub.min().date()) if len(pub) else None,
            "date_max": str(pub.max().date()) if len(pub) else None,
            "date_span_days": int((pub.max() - pub.min()).days) if len(pub) else None,
            "n_missing_dates": int(g["_pub"].isna().sum()),
            "members_in_other_clusters": int(g["aid"].isin(multi).sum()),
        })
    res["per_cluster"] = rows
    res["domain_labels"] = clusters["domain_category"].value_counts().to_dict()

    # reproduce linking on current data
    if event_specs_path is not None and event_specs_path.exists():
        specs = load_event_specs(event_specs_path)
        rep = reproduce_event_linking(df, specs)
        rep_assign = sum(len(v) for v in rep.values())
        rep_unique = len({a for v in rep.values() for a in v})
        stored = {r.event_id: set(str(r.article_ids).split(";")) for r in clusters.itertuples()}
        identical = sum(set(rep[k]) == stored.get(k, set()) for k in rep)
        res["reproduction"] = {
            "method": "re-ran the EVENT_SPECS keyword matching from refine_and_link_1000_events.py on data/main_1000_articles.csv",
            "reproduced_assignments": rep_assign,
            "reproduced_unique_articles": rep_unique,
            "clusters_with_identical_membership": int(identical),
            "report_claim_assignments": 787,
            "report_claim_unique": 526,
        }
    return res


# ── markdown rendering ────────────────────────────────────────────────────────

def _tbl(rows, cols):
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |")
    return "\n".join(lines)


def to_markdown(a: dict, title: str) -> str:
    L = [f"# {title}", "", f"Generated by `src/cleaning/audit.py`. Rows: **{a['n_rows']}**, columns: {len(a['columns'])}.", ""]
    L += [f"- Duplicate `article_id`s: {a['duplicate_article_ids']}; duplicate URLs: {a['duplicate_urls']}"]
    if "batches" in a:
        b = a["batches"]
        L += [f"- Batches: rows {b['rows_per_batch']} (sum {b['sum_rows']}); URL overlap between batches: {b['batch_url_overlap']}; "
              f"batch URLs found in main: {b['batch_urls_found_in_main']}; main URLs found in batches: {b['main_urls_found_in_batches']}",
              f"- **Batch `article_id`s equal to main's for the same URL: {b['same_article_id_as_main']} of {b['sum_rows']}.** "
              f"Batch ID ranges: {b['batch_id_ranges']}; IDs reused across the two batches: {b['batch_duplicate_ids_across_batches']}"]
    L += ["", "## Counts", _tbl(a["per_outlet_language"], ["outlet", "language", "n"]), ""]
    L += ["Collection method by outlet: " + "; ".join(f"{o}: {v}" for o, v in a["collection_method_by_outlet"].items()), ""]
    for c in ["collection_status_values", "article_type_values"]:
        if c in a:
            L.append(f"- `{c[:-7]}` values: {a[c]}")
    L += ["", "## Missing / blank values per outlet"]
    for o, d in a["missing_by_outlet"].items():
        L.append(f"- **{o}**: {d if d else 'none'}")
    L += ["", "## Publication-date coverage (window " + f"{C.WINDOW_START} – {C.WINDOW_END})"]
    rows = [{"outlet": o, **{k: v for k, v in d.items() if not isinstance(v, dict)}} for o, d in a["dates"].items()]
    L.append(_tbl(rows, ["outlet", "in_window", "out_of_window", "missing", "min", "max",
                         "timestamps_with_microseconds", "distinct_minutes"]))
    for o, d in a["dates"].items():
        if "out_of_window_by_year_month" in d:
            L.append(f"- {o} out-of-window by month: {d['out_of_window_by_year_month']}")
        if "in_window_by_month" in d:
            L.append(f"- {o} in-window by month: {d['in_window_by_month']}")
    L += ["", "## Length per outlet"]
    rows = []
    for o, d in a["length"].items():
        rows.append({"outlet": o, **{f"w_{k}": v for k, v in d["words"].items()},
                     **{f"c_{k}": v for k, v in d["chars"].items()}})
    L.append(_tbl(rows, ["outlet"] + [f"w_{k}" for k in ["mean", "median", "min", "max", "p5", "p95"]]
                  + [f"c_{k}" for k in ["mean", "median", "min", "max", "p5", "p95"]]))
    L += ["", "(`w_` = words, `c_` = characters)", "", "## Boilerplate indicators"]
    L.append(_tbl([{"outlet": o, **d} for o, d in a["boilerplate_indicators"].items()],
                  ["outlet", "articles_with_repeated_paragraphs", "mean_repeated_char_share",
                   "text_ends_with_COMMENTS", "mentions_comments_faq"]))
    L += ["", "## Snippet check"]
    cols = list(next(iter(a["snippet_check"].values())).keys())
    L.append(_tbl([{"outlet": o, **d} for o, d in a["snippet_check"].items()], ["outlet"] + cols))
    L += ["", "## Script check (Arabic-script share of letters)"]
    L.append(_tbl([{"outlet": o, **d} for o, d in a["script_check"].items()],
                  ["outlet", "language", "arabic_share_min", "arabic_share_median", "arabic_share_max", "script_mismatches", "mismatch_ids"]))
    L += ["", "## Duplicates",
          f"- Exact duplicate texts (MD5 of whitespace-normalised, lower-cased text): {a['exact_duplicate_texts']}",
          f"- Exact duplicate titles: {a['exact_duplicate_titles']}"]
    for lang, d in a["near_duplicates"]["by_language"].items():
        L.append(f"- Near-duplicates {lang} (char {C.CHAR_NGRAM_RANGE} TF-IDF cosine ≥ {C.NEAR_DUP_COSINE}): "
                 f"{d['pairs_at_or_above_threshold']} pairs, {d['articles_involved']} articles; first pairs: {d['pairs'][:10]}")
    L += ["", "## Schema diff vs designed 16 fields",
          f"- Missing from CSV: {a['schema']['missing_from_csv']}",
          f"- Extra in CSV: {a['schema']['extra_in_csv']}"]
    if "clusters" in a:
        c = a["clusters"]
        L += ["", "## Event clusters",
              f"- Clusters: {c['n_clusters']}; assignments in cluster file: {c['assignments_in_cluster_file']}; "
              f"sum of `total_articles`: {c['sum_total_articles_column']}; unique articles: {c['unique_articles_in_cluster_file']}",
              f"- Articles in >1 cluster: {c['articles_in_more_than_one_cluster']}; extra assignments from multi-membership: "
              f"{c['extra_assignments_from_multi_membership']}; clusters-per-article: {c['clusters_per_article_distribution']}",
              f"- main CSV `event_id`: {c['main_csv_articles_with_event_id']} articles, {c['main_csv_event_id_assignments']} assignments",
              f"- Cluster IDs not found in main: {c['ids_not_found_in_main']}"]
        if "reproduction" in c:
            r = c["reproduction"]
            L += [f"- Reproduction ({r['method']}): {r['reproduced_assignments']} assignments, "
                  f"{r['reproduced_unique_articles']} unique articles; clusters with identical membership: "
                  f"{r['clusters_with_identical_membership']}/{c['n_clusters']} (report claims {r['report_claim_assignments']} / {r['report_claim_unique']})"]
        L += ["", f"Domain labels: {c['domain_labels']}", ""]
        L.append(_tbl(c["per_cluster"], ["event_id", "event_title", "n_articles", "english", "urdu", "n_outlets",
                                         "date_min", "date_max", "date_span_days", "n_missing_dates", "members_in_other_clusters"]))
    return "\n".join(L) + "\n"


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    return str(o)


def main(after: bool = False):
    C.OUTPUTS_DIR.mkdir(exist_ok=True)
    if after:
        df = load_csv(C.CLEAN_DIR / "articles_clean_v2.csv")
        a = audit(df, None, text_col="text_clean")
        name, title = "audit_after", "Audit after cleaning (text_clean)"
    else:
        df = load_csv(C.MAIN_CSV)
        batches = [load_csv(p) for p in C.BATCH_CSVS]
        clusters = load_csv(C.CLUSTERS_CSV)
        a = audit(df, clusters, batches, event_specs_path=C.ROOT / "refine_and_link_1000_events.py"
                  if (C.ROOT / "refine_and_link_1000_events.py").exists()
                  else C.ROOT / "scripts" / "refine_and_link_1000_events.py")
        name, title = "audit_before", "Baseline audit (before cleaning)"
    a.pop("_per_article_script").to_csv(C.OUTPUTS_DIR / f"{name}_script_per_article.csv", index=False, encoding="utf-8-sig")
    (C.OUTPUTS_DIR / f"{name}.json").write_text(json.dumps(a, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")
    (C.OUTPUTS_DIR / f"{name}.md").write_text(to_markdown(a, title), encoding="utf-8")
    print(f"wrote outputs/{name}.json and outputs/{name}.md")
    return a


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--after", action="store_true")
    main(ap.parse_args().after)
