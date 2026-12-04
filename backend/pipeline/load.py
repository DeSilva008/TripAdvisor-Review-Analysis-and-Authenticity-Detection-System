"""
load_db.py

Loads one hotel's scraped data into Postgres:
    hotel details   <- the header of the first saved .md page
    reviews         <- reviews.csv    (from parse_reviews.py)
    aspects         <- aspects.jsonl  (from extract_aspects.py)

Safe to run again. Existing rows are updated, not duplicated.

Usage:
    python load_db.py downloaded_docs/Hotel_Review-g297895-d306376
    python load_db.py <folder> --reviews reviews.csv --aspects aspects.jsonl
"""

import os
import re
import sys
import glob
import json
import argparse
from typing import Callable, Optional

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values, Json
from dotenv import load_dotenv
from config import REVIEWS_CSV, ASPECTS_FILE

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "")
ASPECTS = ["food", "accommodation", "customer_care"]


def emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):
    if progress_callback:
        progress_callback(message)
    else:
        print(message)


# ---------------------------------------------------------------- hotel meta

def hotel_id_from_folder(folder: str) -> str:
    """'downloaded_docs/Hotel_Review-g297895-d306376' -> 'g297895-d306376'"""
    base = os.path.basename(os.path.normpath(folder))
    m = re.search(r"(g\d+-d\d+)", base)
    if not m:
        raise ValueError(f"No g<id>-d<id> found in folder name: {base}")
    return m.group(1)


def read_hotel_meta(folder: str) -> dict:
    """Pulls name / rating / review count / location from a saved page header."""
    paths = sorted(glob.glob(os.path.join(folder, "or*.md")))
    if not paths:
        raise FileNotFoundError(f"No or*.md files in {folder}")

    with open(paths[0], encoding="utf-8") as f:
        head = f.read().replace("\r\n", "\n")[:8000]

    name = re.search(r"^# (.+)$", head, re.M)
    rating = re.search(r"([\d.]+) of 5 bubbles", head)
    count = re.search(r"\(([\d,]+) reviews\)", head)
    locs = re.findall(r"\[([^\]]+)\]\(http://www\.tripadvisor\.com/Tourism-g\d+-[^)]+\)", head)

    return {
        "hotel_id": hotel_id_from_folder(folder),
        "name": name.group(1).strip() if name else os.path.basename(folder),
        "url": f"https://www.tripadvisor.com/Hotel_Review-{hotel_id_from_folder(folder)}.html",
        "location": locs[-1] if locs else None,
        "ta_rating": float(rating.group(1)) if rating else None,
        "ta_review_count": int(count.group(1).replace(",", "")) if count else None,
    }


# ---------------------------------------------------------------- upserts

def upsert_hotel(cur, meta: dict):
    cur.execute("""
        INSERT INTO hotels (hotel_id, name, url, location, ta_rating,
                            ta_review_count, last_scraped_at)
        VALUES (%(hotel_id)s, %(name)s, %(url)s, %(location)s, %(ta_rating)s,
                %(ta_review_count)s, now())
        ON CONFLICT (hotel_id) DO UPDATE SET
            name            = EXCLUDED.name,
            location        = EXCLUDED.location,
            ta_rating       = EXCLUDED.ta_rating,
            ta_review_count = EXCLUDED.ta_review_count,
            last_scraped_at = now();
    """, meta)


def none_if_nan(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or pd.isna(v) else v


def upsert_reviews(cur, df: pd.DataFrame, hotel_id: str) -> int:
    rows = []
    for r in df.to_dict("records"):
        rows.append((
            str(r["review_id"]), hotel_id,
            none_if_nan(r.get("reviewer")), none_if_nan(r.get("profile_url")),
            int(r["written_year"]), int(r["written_month"]),
            none_if_nan(r.get("rating")),
            none_if_nan(r.get("title")), str(r["text"]),
            none_if_nan(r.get("stay_month")), none_if_nan(r.get("trip_type")),
            none_if_nan(r.get("source_file")),
            none_if_nan(r.get("is_fake")),
            none_if_nan(r.get("spam_score")),
        ))

    execute_values(cur, """
        INSERT INTO reviews (review_id, hotel_id, reviewer, profile_url,
                             written_year, written_month, rating, title, body,
                             stay_month, trip_type, source_file, is_fake, spam_score)
        VALUES %s
        ON CONFLICT (review_id) DO UPDATE SET
            body       = EXCLUDED.body,
            title      = EXCLUDED.title,
            rating     = EXCLUDED.rating,
            trip_type  = EXCLUDED.trip_type,
            stay_month = EXCLUDED.stay_month,
            is_fake    = EXCLUDED.is_fake,
            spam_score = EXCLUDED.spam_score;
    """, rows)
    return len(rows)


def upsert_aspects(cur, records: list, model: str, known_ids: set) -> tuple:
    rows, skipped = [], 0
    for rec in records:
        rid = str(rec.get("id", ""))
        if rid not in known_ids:
            skipped += 1                      # extraction with no matching review
            continue
        for aspect in ASPECTS:
            block = rec.get(aspect) or {}
            rows.append((
                rid, aspect,
                bool(block.get("mentioned")),
                block.get("sentiment"),
                Json(block.get("points") or []),
                block.get("quote"),
                block.get("quote_ok"),
                model,
            ))

    execute_values(cur, """
        INSERT INTO aspect_extractions (review_id, aspect, mentioned, sentiment,
                                        points, quote, quote_ok, model)
        VALUES %s
        ON CONFLICT (review_id, aspect, model) DO UPDATE SET
            mentioned    = EXCLUDED.mentioned,
            sentiment    = EXCLUDED.sentiment,
            points       = EXCLUDED.points,
            quote        = EXCLUDED.quote,
            quote_ok     = EXCLUDED.quote_ok,
            extracted_at = now();
    """, rows)
    return len(rows), skipped


# ---------------------------------------------------------------- main

def load_hotel_data(folder: str,
                    reviews_path: str = str(REVIEWS_CSV),
                    aspects_path: str = str(ASPECTS_FILE),
                    model: Optional[str] = None,
                    db_url: Optional[str] = None,
                    progress_callback: Optional[Callable[[str], None]] = None):
    db_url = db_url or DB_URL
    model = model or os.getenv("MODEL", "deepseek/deepseek-v4-flash-0731")

    if not db_url:
        raise RuntimeError("DATABASE_URL is not set in .env")

    meta = read_hotel_meta(folder)
    emit(f"Hotel: {meta['name']}  ({meta['hotel_id']})", progress_callback)
    emit(f"  location {meta['location']} | TA rating {meta['ta_rating']} | {meta['ta_review_count']} reviews on the site", progress_callback)

    df = pd.read_csv(reviews_path)
    df["review_id"] = df["review_id"].astype(str)
    df = df[df["text"].notna() & (df["text"].astype(str).str.strip() != "")]

    records = []
    if os.path.exists(aspects_path):
        with open(aspects_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))

    conn = psycopg2.connect(db_url)
    try:
        with conn, conn.cursor() as cur:
            upsert_hotel(cur, meta)
            n_rev = upsert_reviews(cur, df, meta["hotel_id"])
            emit(f"  reviews loaded: {n_rev}", progress_callback)

            if records:
                n_asp, skipped = upsert_aspects(
                    cur, records, model, set(df["review_id"]))
                emit(f"  aspect rows loaded: {n_asp} ({len(records)} extractions)", progress_callback)
                if skipped:
                    emit(f"  WARNING: {skipped} extractions had no matching review, skipped", progress_callback)
            else:
                emit("  no aspects file found, skipped", progress_callback)

        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.hotel_id, COUNT(DISTINCT r.review_id),
                       COUNT(DISTINCT a.review_id)
                FROM reviews r
                LEFT JOIN aspect_extractions a ON a.review_id = r.review_id
                WHERE r.hotel_id = %s
                GROUP BY r.hotel_id;
            """, (meta["hotel_id"],))
            row = cur.fetchone()
            if row:
                emit(f"In database now: {row[1]} reviews, {row[2]} of them with aspects extracted", progress_callback)
    finally:
        conn.close()
    return meta["hotel_id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="folder holding the or*.md pages for one hotel")
    ap.add_argument("--reviews", default=str(REVIEWS_CSV))
    ap.add_argument("--aspects", default=str(ASPECTS_FILE))
    ap.add_argument("--model", default=os.getenv("MODEL", "deepseek/deepseek-v4-flash-0731"))
    args = ap.parse_args()
    load_hotel_data(args.folder, reviews_path=args.reviews, aspects_path=args.aspects, model=args.model)


if __name__ == "__main__":
    main()