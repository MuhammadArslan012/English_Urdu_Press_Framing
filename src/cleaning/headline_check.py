"""
Headline-vs-body consistency check (flag only, never rejects).

Question: does each article's body actually match its headline? A mismatch would
mean the wrong text was scraped under a headline (e.g. a related-story card or a
different article behind a reused URL).

Method (multilingual-e5, same model as the rest of the stage):
  * headline -> "query: <title>"; body -> "passage: <first HEADLINE_BODY_WORDS words of text_clean>"
    (body WITHOUT the title, so the headline cannot match itself).
  * own_cosine = cosine(headline_i, body_i)
  * own_rank   = rank of body_i among all bodies of the same language, ordered by
                 similarity to headline_i (1 = its own body is the best match)
  * mismatched baseline: cosine of every headline with the bodies of OTHER articles
    of the same language; its 99th percentile is the "even a wrong body can score this" level.
  * flag when own_rank > HEADLINE_BODY_MAX_RANK  AND  own_cosine < that 99th percentile.
    Both are needed: a generic headline can rank its body low among near-identical stories
    yet still be clearly about it.
"""

import numpy as np
import pandas as pd

from . import config as C
from .embed import embed_texts


def check(df, text_col="text_clean"):
    """Return DataFrame [article_id, headline_body_cosine, headline_body_rank, headline_body_flag]
    plus a dict of calibration statistics; None if embeddings are unavailable."""
    rows, stats = [], {}
    for lang, g in df.groupby("language"):
        heads = ["query: " + (t or "").strip() for t in g["title"]]
        bodies = ["passage: " + " ".join((x or "").split()[:C.HEADLINE_BODY_WORDS]) for x in g[text_col]]
        H, B = embed_texts(heads), embed_texts(bodies)
        if H is None or B is None:
            return None, {}
        S = H @ B.T                                   # headline i vs body j
        own = np.diag(S)
        rank = (S > own[:, None]).sum(axis=1) + 1     # 1 = own body is the best match
        off = S[~np.eye(len(S), dtype=bool)]
        p99 = float(np.quantile(off, 0.99))
        flag = (rank > C.HEADLINE_BODY_MAX_RANK) & (own < p99)
        stats[lang] = {"n": int(len(g)), "own_cosine_median": round(float(np.median(own)), 4),
                       "own_cosine_p5": round(float(np.quantile(own, 0.05)), 4),
                       "mismatched_cosine_median": round(float(np.median(off)), 4),
                       "mismatched_cosine_p99": round(p99, 4),
                       "own_rank_1_share": round(float((rank == 1).mean()), 4),
                       f"own_rank_le_{C.HEADLINE_BODY_MAX_RANK}_share": round(float((rank <= C.HEADLINE_BODY_MAX_RANK).mean()), 4),
                       "flagged": int(flag.sum())}
        rows.append(pd.DataFrame({"article_id": g["article_id"].to_numpy(),
                                  "headline_body_cosine": np.round(own, 4),
                                  "headline_body_rank": rank, "headline_body_flag": flag}))
    return pd.concat(rows, ignore_index=True), stats
