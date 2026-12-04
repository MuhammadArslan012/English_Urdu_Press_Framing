"""
Data Collection Package
=======================
Research Project: An Event-Centred Cross-Lingual Analysis of News Framing
         in English and Urdu Newspapers
"""

from .feed_config import PIPELINE_CONFIG, SOURCES, DATASET_SCHEMA, SourceConfig
from .article_extractor import extract_article
from .data_validator import validate_article_record, normalize_url
from .pipeline import NewsCollectionPipeline

__all__ = [
    "PIPELINE_CONFIG",
    "SOURCES",
    "DATASET_SCHEMA",
    "SourceConfig",
    "extract_article",
    "validate_article_record",
    "normalize_url",
    "NewsCollectionPipeline",
]
