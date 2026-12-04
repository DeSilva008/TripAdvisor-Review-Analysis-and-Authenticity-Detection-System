"""Shared paths and settings. Import this instead of hardcoding file names."""

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

DOCS_DIR     = DATA_DIR / "downloaded_docs"
REVIEWS_CSV  = DATA_DIR / "reviews.csv"
REVIEWS_XLSX = DATA_DIR / "reviews.xlsx"
ASPECTS_FILE = DATA_DIR / "aspects.jsonl"
AGGREGATE_FILE = DATA_DIR / "aggregate.json"
KEYS_FILE    = ROOT / "api_keys.xlsx"

DB_URL  = os.getenv("DATABASE_URL", "")
API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL = os.getenv("MODEL", "deepseek/deepseek-v4-flash-0731")          # aspect extraction
SUMMARY_MODEL = os.getenv("SUMMARY_MODEL", "openai/gpt-4-turbo")       # final summaries

CUTOFF_YEARS = 2
ASPECTS = ["food", "accommodation", "customer_care"]