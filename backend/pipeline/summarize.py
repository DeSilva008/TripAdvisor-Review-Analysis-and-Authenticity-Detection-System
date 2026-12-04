"""
summarize.py

Turns the counted evidence for one hotel into three short written summaries
(food, accommodation, customer care) and stores them in hotel_summaries.

The model is given ONLY the counts and a few verified quotes - never the raw
reviews. So it cannot invent a statistic: every number in the summary comes
from the database.

Usage:
    python summarize.py g297895-d306376
"""

import os
import re
import sys
import json
import datetime
from typing import Callable, Optional

import requests
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from dotenv import load_dotenv
from config import AGGREGATE_FILE
from pipeline.aggregate import build_aggregate
from config import SUMMARY_MODEL as MODEL

load_dotenv()

API_KEY = os.getenv("OPENROUTER_API_KEY", "")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
DB_URL = os.getenv("DATABASE_URL", "")

ASPECTS = ["food", "accommodation", "customer_care"]
LABEL = {"food": "food and dining",
         "accommodation": "rooms and facilities",
         "customer_care": "staff and service"}

SYSTEM_PROMPT = """You write short, honest summaries of what hotel guests said about one topic.

You are given COUNTED EVIDENCE, not reviews. Someone has already read every review
and tallied it up. Your job is to put those tallies into plain English.

RULES
1. Use only the numbers you are given. Never estimate, round differently, or invent a figure.
2. Say how many reviews actually discussed the topic. "18 of 30 reviews mentioned the food"
   tells the reader how much the summary rests on. Always include this.
3. Report complaints even when there are few. A reader deciding on a hotel needs the
   downside. If there are no complaints in the evidence, say so plainly - do not imply
   the topic is flawless, say that no reviewer raised a problem.
4. If fewer than 5 reviews discussed the topic, say the evidence is thin.
5. If the split by time period shows a clear change, mention it. Otherwise ignore it.
6. No marketing language. Not "nestled", not "a true gem", not "elevates". Write the way
   you would tell a friend what people said.
7. Do not add a closing verdict. The evidence gives counts, not severity, so you cannot
   say how serious anything is. Never end with a sentence starting "The evidence
   suggests", "Overall", or "Despite". Never describe complaints as few, minor, small,
   or isolated - give the number and stop. Your last sentence must state a fact from
   the evidence, not a judgement about it.
8. Vary how you open. Do not start every summary with "Out of 321 reviews analysed".
9. Three to five sentences. No headings, no bullet points, no preamble.
10. Plain text only. No markdown, no asterisks, no bold, no quotation marks around the whole summary.

Return ONLY the summary text."""


def emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):
    if progress_callback:
        progress_callback(message)
    else:
        print(message)


def build_prompt(hotel, aspect, stats):
    return (
        f"Hotel: {hotel['hotel']} in {hotel['location']}\n"
        f"Topic: {LABEL[aspect]}\n"
        f"Reviews analysed in total: {hotel['reviews_analysed']} "
        f"(period {hotel['window']})\n\n"
        f"COUNTED EVIDENCE:\n{json.dumps(stats, indent=2, ensure_ascii=False)}\n\n"
        f"Write the summary for {LABEL[aspect]}."
    )


def call_llm(prompt, attempt=1):
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "temperature": 0.3,
            "max_tokens": 4000,
            "reasoning": {"enabled": False},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=120,
    )
    if resp.status_code != 200:
        if attempt < 3:
            return call_llm(prompt, attempt + 1)
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")

    content = resp.json()["choices"][0]["message"].get("content")
    if not content:
        if attempt < 3:
            return call_llm(prompt, attempt + 1)
        raise RuntimeError("Empty content after 3 tries")
    text = content.strip()
    text = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", text)   # **bold** / *italic*
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)  # stray headings
    return text.strip()


def check_numbers(summary, stats, total):
    """Flags any number in the summary that is not in the evidence.

    Catches invented statistics. Percentages are allowed a little slack because
    the model may round.
    """
    allowed = {total, stats["mentions"], stats["positive"],
               stats["negative"], stats["mixed"]}
    if stats.get("pct_positive") is not None:
        allowed |= {round(stats["pct_positive"]), int(stats["pct_positive"])}
    for c in stats.get("over_time", {}).values():
        allowed.add(c)

    suspect = []
    for token in re.findall(r"\b\d+(?:\.\d+)?\b", summary):
        val = float(token)
        if val.is_integer() and int(val) in allowed:
            continue
        if 1900 < val < 2100:            # a year
            continue
        suspect.append(token)
    return suspect


def summarize_hotel(hotel_id: str,
                    db_url: Optional[str] = None,
                    api_key: Optional[str] = None,
                    progress_callback: Optional[Callable[[str], None]] = None):
    db_url = db_url or DB_URL
    api_key = api_key or API_KEY
    if not api_key or not db_url:
        raise RuntimeError("OPENROUTER_API_KEY or DATABASE_URL missing from .env")

    agg = build_aggregate(hotel_id)
    if agg is None:
        raise RuntimeError(f"No data for {hotel_id}")

    conn = psycopg2.connect(db_url)
    today = datetime.date.today()
    summaries = {}

    for aspect in ASPECTS:
        stats = agg["aspects"][aspect]
        emit("=" * 70, progress_callback)
        emit(f"{LABEL[aspect].upper()}  ({stats['mentions']} of {agg['reviews_analysed']} reviews)", progress_callback)

        if stats["mentions"] == 0:
            text = "No reviewer in this period commented on this topic."
        else:
            text = call_llm(build_prompt(agg, aspect, stats))
            bad = check_numbers(text, stats, agg["reviews_analysed"])
            if bad:
                emit(f"  !! numbers not found in the evidence: {bad}", progress_callback)

        emit(text, progress_callback)
        summaries[aspect] = text

        with conn, conn.cursor() as cur:
            cur.execute("""
                INSERT INTO hotel_summaries (hotel_id, aspect, summary_text, stats,
                                             n_reviews, window_start, window_end, model)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (hotel_id, aspect) DO UPDATE SET
                    summary_text = EXCLUDED.summary_text,
                    stats        = EXCLUDED.stats,
                    n_reviews    = EXCLUDED.n_reviews,
                    window_end   = EXCLUDED.window_end,
                    model        = EXCLUDED.model,
                    created_at   = now();
            """, (hotel_id, aspect, text, Json(stats), agg["reviews_analysed"],
                  today.replace(year=today.year - 2), today, MODEL))

    with conn, conn.cursor() as cur:
        cur.execute("UPDATE hotels SET last_summarised_at = now() WHERE hotel_id = %s",
                    (hotel_id,))
    conn.close()
    emit("Saved to hotel_summaries.", progress_callback)
    return summaries


def main(hotel_id):
    summarize_hotel(hotel_id)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "g297895-d306376")