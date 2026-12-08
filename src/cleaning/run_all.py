"""
One entry point for the whole data-cleaning stage:

    python -m src.cleaning.run_all            # uses cached HTML; fetches only what is missing
    python -m src.cleaning.run_all --offline  # never touches the network (cache only)

Steps: audit (before) -> refetch -> clean -> event_review -> audit (after) -> data dictionary.
Random seeds come from src/cleaning/config.py (RANDOM_SEED).
"""

import argparse
import random

import numpy as np

from . import audit, clean, config as C, event_review, refetch
from .schema import data_dictionary_markdown


def main(offline=False):
    random.seed(C.RANDOM_SEED)
    np.random.seed(C.RANDOM_SEED)
    print("== Phase 0: baseline audit"); audit.main(after=False)
    print("== Phase 1: re-fetch"); refetch.main(offline=offline)
    print("== Phase 2: cleaning"); clean.main()
    print("== Phase 3: event review"); event_review.main()
    print("== audit after cleaning"); audit.main(after=True)
    (C.OUTPUTS_DIR / "data_dictionary.md").write_text(data_dictionary_markdown(), encoding="utf-8")
    print("wrote outputs/data_dictionary.md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    main(ap.parse_args().offline)
