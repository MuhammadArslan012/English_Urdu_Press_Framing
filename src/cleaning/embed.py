"""
Multilingual embeddings with intfloat/multilingual-e5-base (CPU).

* Input = "passage: " + title + first EMBED_MAX_WORDS words of text_clean
  (e5 requires the "passage: " prefix for documents).
* L2-normalised vectors are cached in embeddings/e5/ keyed by a hash of the
  input text, so re-runs never recompute (and the cache is gitignored).
"""

import hashlib
import json

import numpy as np

from . import config as C

MODEL_NAME = "intfloat/multilingual-e5-base"
EMBED_MAX_WORDS = 300
CACHE_DIR = C.ROOT / "embeddings" / "e5"
LOCAL_WEIGHTS_BYTES = 1112201288  # size of model.safetensors on the Hub (intfloat/multilingual-e5-base)


def _input(title, text):
    words = (text or "").split()[:EMBED_MAX_WORDS]
    return "passage: " + (title or "").strip() + "\n" + " ".join(words)


def embed_articles(df, text_col="text_clean", batch_size=16):
    """Return an (n, 768) float32 array aligned with df rows, or None if the
    model cannot be loaded (caller must then fall back to entity overlap)."""
    return embed_texts([_input(t, x) for t, x in zip(df["title"], df[text_col])], batch_size)


def embed_texts(inputs, batch_size=16):
    """Embed already-prefixed strings ("query: ..." / "passage: ...") with the shared cache.
    Returns an (n, 768) float32 array or None if the model is unavailable."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    keys = [hashlib.md5((MODEL_NAME + s).encode("utf-8")).hexdigest() for s in inputs]
    cache_file = CACHE_DIR / "vectors.npz"
    cache = {}
    if cache_file.exists():
        z = np.load(cache_file)
        cache = dict(zip(z["keys"].tolist(), z["vecs"]))
    todo = [i for i, k in enumerate(keys) if k not in cache]
    if todo:
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError as e:
            print(f"[embed] sentence-transformers unavailable ({e}); embeddings skipped")
            return None
        torch.manual_seed(C.RANDOM_SEED)
        # Prefer a local copy (embeddings/models/, gitignored) - same files as the Hub model;
        # downloaded with a resumable curl because the Hub transfer kept being reset.
        local = C.ROOT / "embeddings" / "models" / "multilingual-e5-base"
        weights = local / "model.safetensors"
        src = str(local) if weights.exists() and weights.stat().st_size >= LOCAL_WEIGHTS_BYTES else MODEL_NAME
        model = SentenceTransformer(src, device="cpu")
        vecs = model.encode([inputs[i] for i in todo], batch_size=batch_size, normalize_embeddings=True,
                            show_progress_bar=True, convert_to_numpy=True)
        for i, v in zip(todo, vecs):
            cache[keys[i]] = v.astype(np.float32)
        np.savez_compressed(cache_file, keys=np.array(list(cache.keys())), vecs=np.stack(list(cache.values())))
        (CACHE_DIR / "meta.json").write_text(json.dumps({"model": MODEL_NAME, "prefix": "passage: ",
                                                         "max_words": EMBED_MAX_WORDS, "n": len(cache)}), encoding="utf-8")
    return np.stack([cache[k] for k in keys]).astype(np.float32)
