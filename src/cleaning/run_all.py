"""
One entry point for the whole data-cleaning stage:

    python -m src.cleaning.run_all                       # uses cached HTML; fetches only what is missing
    python -m src.cleaning.run_all --offline             # never touches the network (cache + local model only)
    python -m src.cleaning.run_all --offline --notebook  # ... and rebuild + execute notebooks/eda_cleaned_data.ipynb

Steps: audit (before) -> refetch -> clean -> event_review -> audit (after) -> data dictionary [-> EDA notebook].
Random seeds come from src/cleaning/config.py (RANDOM_SEED).
"""

import argparse
import os
import random
import subprocess
import sys


def main(offline=False, notebook=False):
    if offline:  # must be set before transformers / huggingface_hub are imported
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import numpy as np

    from . import audit, clean, config as C, event_review, refetch
    from .schema import data_dictionary_markdown

    random.seed(C.RANDOM_SEED)
    np.random.seed(C.RANDOM_SEED)
    print("== Phase 0: baseline audit"); audit.main(after=False)
    print("== Phase 1: re-fetch"); refetch.main(offline=offline)
    print("== Phase 2: cleaning"); clean.main()
    print("== Phase 3: event review"); event_review.main()
    print("== audit after cleaning"); audit.main(after=True)
    (C.OUTPUTS_DIR / "data_dictionary.md").write_text(data_dictionary_markdown(), encoding="utf-8")
    print("wrote outputs/data_dictionary.md")
    if notebook:
        print("== Phase 4: EDA notebook")
        subprocess.run([sys.executable, str(C.ROOT / "scripts" / "build_eda_notebook.py")], check=True)
        subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace",
                        str(C.ROOT / "notebooks" / "eda_cleaned_data.ipynb")], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="no network: re-fetch from cache, model from local files")
    ap.add_argument("--notebook", action="store_true", help="also rebuild and execute notebooks/eda_cleaned_data.ipynb")
    a = ap.parse_args()
    main(a.offline, a.notebook)
