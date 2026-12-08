"""
Duplicate detection.

Within language (rejecting):
  * exact: MD5 of the normalised, lower-cased, whitespace-collapsed text_clean
  * near:  char_wb n-gram TF-IDF (C.CHAR_NGRAM_RANGE) cosine >= C.NEAR_DUP_COSINE;
           connected components of the >=threshold graph form duplicate groups
  In each group one copy is kept (priority: in-window date > longer text > lower
  article_id) and the others are rejected with `duplicate_of` = the kept ID.

Across languages, Tribune <-> Daily Express (flag only, never reject):
  possible_translation_of is set when ALL of
    * publication dates at most C.TRANSLATION_MAX_DAY_GAP days apart
    * multilingual-e5 cosine >= C.TRANSLATION_MIN_COSINE
    * shared numbers >= C.TRANSLATION_MIN_SHARED_NUMBERS, or both articles contain
      fewer than 2 numbers and gazetteer-entity Jaccard >= C.TRANSLATION_MIN_ENTITY_JACCARD
    * the pair is a mutual best match (each is the other's most similar candidate)
"""

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from . import config as C
from .entities import entities, jaccard, numbers
from .utils import md5_norm


def _components(n, edges):
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, j in edges:
        parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return [g for g in groups.values() if len(g) > 1]


def _priority(df):
    # sort key: in-window first, then longer, then lower id
    return (df["in_window"].ne("True").astype(int), -df["word_count"], df["article_id"])


def find_duplicates(df, text_col="text_clean"):
    """Return DataFrame [article_id, dup_type, duplicate_of, similarity, same_outlet]
    for the copies to reject. `df` must hold only currently-included rows."""
    out = []
    for lang, g in df.groupby("language"):
        g = g.copy()
        g["_k0"], g["_k1"], g["_k2"] = _priority(g)
        g = g.sort_values(["_k0", "_k1", "_k2"]).reset_index(drop=True)
        # one graph: exact-hash edges + near-duplicate edges; one survivor per component
        h = g[text_col].fillna("").map(md5_norm).tolist()
        X = TfidfVectorizer(analyzer="char_wb", ngram_range=C.CHAR_NGRAM_RANGE,
                            sublinear_tf=True).fit_transform(g[text_col].fillna(""))
        S = cosine_similarity(X)
        np.fill_diagonal(S, 0)
        ii, jj = np.where(np.triu(S) >= C.NEAR_DUP_COSINE)
        edges = list(zip(ii, jj))
        first = {}
        for i, hv in enumerate(h):
            if hv in first:
                edges.append((first[hv], i))
            else:
                first[hv] = i
        for comp in _components(len(g), edges):
            keep = min(comp)  # rows are already in priority order
            for i in comp:
                if i != keep:
                    exact = h[i] == h[keep]
                    out.append(dict(article_id=g.at[i, "article_id"],
                                    dup_type="exact_duplicate" if exact else "near_duplicate",
                                    duplicate_of=g.at[keep, "article_id"],
                                    similarity=1.0 if exact else round(float(S[i, keep]), 3),
                                    same_outlet=g.at[i, "outlet"] == g.at[keep, "outlet"]))
    return pd.DataFrame(out, columns=["article_id", "dup_type", "duplicate_of", "similarity", "same_outlet"])


def translation_candidates(df, emb, text_col="text_clean"):
    """Return DataFrame of Tribune<->Daily Express pairs with all signals, and a flag."""
    idx = {a: i for i, a in enumerate(df["article_id"])}
    t = df[df["outlet"] == "The Express Tribune"]
    e = df[df["outlet"] == "Daily Express"]
    rows = []
    if emb is None or t.empty or e.empty:
        return pd.DataFrame()
    ti = [idx[a] for a in t["article_id"]]
    ei = [idx[a] for a in e["article_id"]]
    S = emb[ti] @ emb[ei].T
    tdate = pd.to_datetime(t["publication_date"], errors="coerce").to_numpy()
    edate = pd.to_datetime(e["publication_date"], errors="coerce").to_numpy()
    tn = [numbers(x) for x in t[text_col]]
    en = [numbers(x) for x in e[text_col]]
    tent = [entities(a + " " + b, "English") for a, b in zip(t["title"], t[text_col])]
    eent = [entities(a + " " + b, "Urdu") for a, b in zip(e["title"], e[text_col])]
    best_t = S.argmax(axis=1)
    best_e = S.argmax(axis=0)
    for a in range(len(ti)):
        for b in np.argsort(-S[a])[:3]:
            gap = None
            if not (pd.isna(tdate[a]) or pd.isna(edate[b])):
                gap = abs(int((tdate[a] - edate[b]) / np.timedelta64(1, "D")))
            shared_num = len(tn[a] & en[b])
            ent_j = jaccard(tent[a], eent[b])
            mutual = best_t[a] == b and best_e[b] == a
            num_ok = shared_num >= C.TRANSLATION_MIN_SHARED_NUMBERS or (
                len(tn[a]) < 2 and len(en[b]) < 2 and ent_j >= C.TRANSLATION_MIN_ENTITY_JACCARD)
            flag = bool(gap is not None and gap <= C.TRANSLATION_MAX_DAY_GAP
                        and S[a, b] >= C.TRANSLATION_MIN_COSINE and num_ok and mutual)
            rows.append(dict(tribune_id=t["article_id"].iloc[a], express_id=e["article_id"].iloc[b],
                             cosine=round(float(S[a, b]), 4), day_gap=gap, shared_numbers=shared_num,
                             shared_number_values=";".join(sorted(tn[a] & en[b])[:10]),
                             entity_jaccard=round(ent_j, 3), shared_entities=";".join(sorted(tent[a] & eent[b])),
                             mutual_best=bool(mutual), flagged=flag,
                             tribune_title=t["title"].iloc[a], express_title=e["title"].iloc[b]))
    return pd.DataFrame(rows)
