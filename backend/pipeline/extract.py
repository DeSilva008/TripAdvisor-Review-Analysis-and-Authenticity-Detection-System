"""
extract_aspects.py

Reads reviews.csv (from parse_reviews.py) and asks an LLM to pull out, for each
review separately, what it says about food, accommodation and customer care.

Writes aspects.jsonl - one JSON object per review. Re-running skips reviews that
are already in the file, so it is safe to stop and restart.

Usage:
    set OPENROUTER_API_KEY=...          (Windows)
    python extract_aspects.py reviews.csv

Note on the pipeline: normally the fake-review filter runs BEFORE this step and
only authentic reviews reach it. That filter is skipped for now.
"""

import os
import re
import sys
import json
import time
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional
from dotenv import load_dotenv
from config import ASPECTS_FILE, REVIEWS_CSV

import requests
import pandas as pd

load_dotenv()

API_KEY = os.getenv("OPENROUTER_API_KEY", "")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = os.getenv("MODEL", "deepseek/deepseek-v4-flash-0731")

BATCH_SIZE = 20        # reviews per API call
WORKERS = 15            # calls running at the same time
OUT_FILE = str(ASPECTS_FILE)

ASPECTS = ["food", "accommodation", "customer_care"]


def emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):
    if progress_callback:
        progress_callback(message)
    else:
        print(message)

SYSTEM_PROMPT = """You read hotel reviews and record what each one says about three topics.

TOPICS
- food: restaurants, breakfast, dinner, bar, room service food, taste, variety, price of food
- accommodation: the room, bed, bathroom, cleanliness, noise, air conditioning, view, pool, grounds, facilities
- customer_care: staff behaviour, check-in and check-out, responsiveness, problem handling, booking issues

RULES
1. Judge each review on its own. Do not compare reviews or add up across them.
2. If a review says nothing about a topic, set "mentioned": false and leave the other fields empty. Most reviews do not cover all three topics. Reporting nothing is correct and expected.
3. Never infer. "Lovely stay" says nothing about food. A five-star rating says nothing about the room.
4. "quote" must be copied WORD FOR WORD from the review, maximum 20 words. Never write your own wording there.
5. "points" are short factual phrases in your own words, maximum 8 words each, at most 3 per topic.
6. sentiment is one of: positive, negative, mixed.

OUTPUT
Return ONLY a JSON array, one object per review, in the same order as given.
No markdown, no code fences, no explanation.

Each object:
{"id": "<the id given>",
 "food": {"mentioned": true, "sentiment": "negative", "points": ["breakfast repetitive"], "quote": "same eggs every morning"},
 "accommodation": {"mentioned": false, "sentiment": null, "points": [], "quote": null},
 "customer_care": {"mentioned": false, "sentiment": null, "points": [], "quote": null}}"""


def build_user_message(batch):
    parts = []
    for row in batch:
        text = str(row["text"])[:3000]
        parts.append(f'--- REVIEW id={row["review_id"]} ---\n{row["title"]}\n{text}')
    return f"Record the three topics for each of these {len(batch)} reviews.\n\n" + "\n\n".join(parts)


def call_llm(batch, attempt=1, progress_callback: Optional[Callable[[str], None]] = None):
    emit(f"    -> sending {len(batch)} reviews (attempt {attempt})", progress_callback)
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "temperature": 0,
            "max_tokens": 16000,
            "reasoning": {"enabled": False},
            "provider": {"sort": "throughput"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_message(batch)},
            ],
        },
        timeout=180,
    )
    if resp.status_code != 200:
        if attempt < 3:
            time.sleep(5 * attempt)
            return call_llm(batch, attempt + 1, progress_callback)
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")

    choice = resp.json()["choices"][0]
    content = choice["message"].get("content")
    if not content:
        reason = choice.get("finish_reason")
        if attempt < 3:
            emit(f"    empty content (finish_reason={reason}), retrying", progress_callback)
            time.sleep(3)
            return call_llm(batch, attempt + 1, progress_callback)
        raise RuntimeError(f"Empty content after 3 tries (finish_reason={reason})")
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
    
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        if attempt < 3:
            time.sleep(3)
            return call_llm(batch, attempt + 1, progress_callback)
        raise RuntimeError(f"Bad JSON after 3 tries: {content[:300]}")


def normalize(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def check_quotes(record, review_text):
    """Marks each aspect with quote_ok: is the quote really in the review?"""
    haystack = normalize(review_text)
    for aspect in ASPECTS:
        block = record.get(aspect) or {}
        quote = block.get("quote")
        if not block.get("mentioned") or not quote:
            block["quote_ok"] = None
        else:
            block["quote_ok"] = normalize(quote) in haystack
        record[aspect] = block
    return record


def already_done(path):
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    done.add(str(json.loads(line)["id"]))
                except Exception:
                    pass
    return done


def main(csv_path: str = str(REVIEWS_CSV),
         output_path: str = str(ASPECTS_FILE),
         progress_callback: Optional[Callable[[str], None]] = None):
    if not API_KEY:
        raise RuntimeError("Set OPENROUTER_API_KEY first.")

    df = pd.read_csv(csv_path)
    df["review_id"] = df["review_id"].astype(str)
    df = df[df["text"].notna() & (df["text"].str.strip() != "")]
    if "is_fake" in df.columns:
        before = len(df)
        df = df[df["is_fake"].fillna(False) != True]
        emit(f"Skipped {before - len(df)} reviews flagged as fake before extraction.", progress_callback)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    done = already_done(output_path)
    todo = df[~df["review_id"].isin(done)]
    emit(f"{len(df)} reviews, {len(done)} already done, {len(todo)} to do", progress_callback)
    if todo.empty:
        return {"written": 0, "failed": 0, "bad_quotes": 0}

    rows = todo.to_dict("records")
    batches = [rows[i:i + BATCH_SIZE] for i in range(0, len(rows), BATCH_SIZE)]
    text_by_id = {r["review_id"]: r["text"] for r in rows}

    written = failed = bad_quotes = 0
    out = open(output_path, "a", encoding="utf-8")

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(call_llm, b, 1, progress_callback): b for b in batches}
        for n, fut in enumerate(as_completed(futures), 1):
            batch = futures[fut]
            try:
                records = fut.result()
            except Exception as e:
                failed += len(batch)
                emit(f"[{n}/{len(batches)}] FAILED: {e}", progress_callback)
                continue

            for rec in records:
                rid = str(rec.get("id", ""))
                if rid not in text_by_id:
                    continue                       # model invented an id
                rec = check_quotes(rec, text_by_id[rid])
                bad_quotes += sum(
                    1 for a in ASPECTS if (rec[a] or {}).get("quote_ok") is False
                )
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                written += 1

            out.flush()
            emit(f"[{n}/{len(batches)}] {written} written", progress_callback)

    out.close()
    emit(f"Done. {written} written, {failed} reviews in failed batches.", progress_callback)
    emit(f"{bad_quotes} quotes did not appear in their review - check these.", progress_callback)
    return {"written": written, "failed": failed, "bad_quotes": bad_quotes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", nargs="?", default=str(REVIEWS_CSV))
    parser.add_argument("--output", default=str(ASPECTS_FILE))
    args = parser.parse_args()
    main(args.csv_path, output_path=args.output)