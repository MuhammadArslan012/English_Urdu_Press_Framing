"""
Batch Orchestrator for 1,000-Article Corpus Collection
======================================================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers

Executes balanced batched harvesting:
- Total target: 1,000 news articles (250 Dawn, 250 Tribune, 250 Jang, 250 Express)
- Batch size: 500 articles (125 per newspaper per batch across 2 batches)
- Real-time deduplication, source-specific HTML/RSS extraction, and validation.
"""

import os
import sys
import logging
from pathlib import Path

# Moved to scripts/ in the cleaning phase: make `src` importable and keep the
# original repo-root-relative paths (data/, logs/) working from any directory.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from typing import Set
import pandas as pd

from src.data_collection.pipeline import NewsCollectionPipeline
from src.data_collection.feed_config import DATASET_SCHEMA
from src.data_collection.data_validator import validate_article_record, normalize_url
from src.data_collection.deep_discovery import (
    discover_dawn_pool,
    discover_tribune_pool,
    discover_jang_pool,
    discover_express_pool,
)

os.makedirs("logs", exist_ok=True)
os.makedirs("data", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/batch_collection.log", mode="a", encoding="utf-8"),
    ],
)
logger = logging.getLogger("BatchOrchestrator")


def run_batch(batch_num: int, target_per_outlet: int = 125) -> int:
    """
    Executes a single batch of 500 articles (125 per outlet).
    Appends to data/main_1000_articles.csv and saves data/batch_{batch_num}_500_articles.csv.
    """
    print("\n" + "=" * 75)
    print(f"STARTING BATCH {batch_num} HARVESTING (TARGET: {target_per_outlet * 4} ARTICLES, {target_per_outlet}/OUTLET)")
    print("=" * 75)

    # 1. Load existing 1,000-article corpus to ensure global deduplication
    main_csv = "data/main_1000_articles.csv"
    if os.path.exists(main_csv):
        df_existing = pd.read_csv(main_csv, encoding="utf-8")
    else:
        df_existing = pd.DataFrame(columns=DATASET_SCHEMA)

    seen_urls: Set[str] = set(df_existing["url"].dropna().apply(normalize_url).tolist())

    start_id_num = len(df_existing) + 1
    print(f"Current corpus size: {len(df_existing)} articles.")
    print(f"Existing outlet distribution:\n{df_existing['outlet'].value_counts() if not df_existing.empty else 'Empty'}")
    print(f"Next article ID will begin at M{start_id_num:04d}")

    # 2. Initialize pipeline
    pipeline = NewsCollectionPipeline()
    for u in seen_urls:
        pipeline.seen_urls.add(u)

    # 3. Discover candidate pools for each outlet
    print("\n--- Discovering Candidates ---")
    dawn_pool = discover_dawn_pool(pipeline.session, seen_urls, target_pool=target_per_outlet * 3)
    print(f" -> Discovered {len(dawn_pool)} Dawn candidates.")

    trib_pool = discover_tribune_pool(pipeline.session, seen_urls, target_pool=target_per_outlet * 3)
    print(f" -> Discovered {len(trib_pool)} Tribune candidates.")

    jang_pool = discover_jang_pool(pipeline.session, seen_urls, target_pool=target_per_outlet * 3)
    print(f" -> Discovered {len(jang_pool)} Jang candidates.")

    exp_pool = discover_express_pool(pipeline.session, seen_urls, target_pool=target_per_outlet * 3)
    print(f" -> Discovered {len(exp_pool)} Daily Express candidates.")

    # 4. Harvest each outlet up to target_per_outlet
    batch_records = []
    batch_errors = []

    pools = {
        "Dawn": dawn_pool,
        "The Express Tribune": trib_pool,
        "Jang": jang_pool,
        "Daily Express": exp_pool,
    }

    current_id = start_id_num

    for outlet, pool in pools.items():
        print(f"\nProcessing {outlet} (Target: {target_per_outlet})...")
        collected_for_outlet = 0
        for item in pool:
            if collected_for_outlet >= target_per_outlet:
                break

            url = item["url"]
            if url in pipeline.seen_urls:
                continue

            processed = pipeline.process_article(item)
            is_valid, errors, val_rec = validate_article_record(
                processed,
                pipeline.seen_urls,
                pipeline.seen_hashes,
            )

            if is_valid and val_rec.get("collection_status") == "full_text":
                val_rec["article_id"] = f"M{current_id:04d}"
                val_rec["event_id"] = ""
                batch_records.append(val_rec)
                current_id += 1
                collected_for_outlet += 1
                if collected_for_outlet % 25 == 0 or collected_for_outlet == target_per_outlet:
                    print(f"  [{outlet}] Validated {collected_for_outlet}/{target_per_outlet} full-text articles.")
            else:
                val_rec["article_id"] = f"M_ERR_{current_id:04d}"
                val_rec["errors"] = "; ".join(errors)
                batch_errors.append(val_rec)

        print(f"Completed {outlet}: Collected {collected_for_outlet}/{target_per_outlet} valid articles.")

    # 5. Compile Batch DataFrames
    df_batch = pd.DataFrame(batch_records, columns=DATASET_SCHEMA)
    df_batch_errors = pd.DataFrame(batch_errors)

    batch_filename = f"data/batch_{batch_num}_500_articles.csv"
    df_batch.to_csv(batch_filename, index=False, encoding="utf-8-sig")
    print(f"\n[SAVED] {batch_filename} ({len(df_batch)} articles)")

    # 6. Merge with Main 1,000-Article Dataset
    df_combined = pd.concat([df_existing, df_batch], ignore_index=True)
    df_combined["article_id"] = [f"M{i:04d}" for i in range(1, len(df_combined) + 1)]

    df_combined.to_csv("data/main_1000_articles.csv", index=False, encoding="utf-8-sig")
    print(f"[UPDATED] data/main_1000_articles.csv (Total Corpus: {len(df_combined)} articles)")

    # Log any errors in logs/
    if not df_batch_errors.empty:
        err_path = "logs/collection_errors.csv"
        if os.path.exists(err_path):
            df_old_err = pd.read_csv(err_path)
            df_all_err = pd.concat([df_old_err, df_batch_errors], ignore_index=True)
        else:
            df_all_err = df_batch_errors
        df_all_err.to_csv(err_path, index=False, encoding="utf-8-sig")
        print(f"[UPDATED] {err_path} (Total Errors/Duplicates logged: {len(df_all_err)})")

    print("\n" + "=" * 75)
    print(f"BATCH {batch_num} COMPLETED SUCCESSFULLY | New Corpus Total: {len(df_combined)}")
    print(df_combined["outlet"].value_counts())
    print("=" * 75)
    return len(df_batch)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        b_num = int(sys.argv[1])
        run_batch(b_num, target_per_outlet=125)
    else:
        print("Usage: python batch_orchestrator.py <batch_number>  (1 or 2; 500 articles per batch)")
