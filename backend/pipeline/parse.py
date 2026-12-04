"""
parse_reviews.py

Reads the markdown pages saved by TripAdvisor_review_scraper.py and extracts
one row per review.

Usage:
    python parse_reviews.py downloaded_docs/Hotel_Review-g297895-d306376

Output:
    reviews.xlsx  (and reviews.csv) in the current folder
"""

import os
import re
import sys
import glob
import html
import hashlib
import argparse
from datetime import date
from typing import Callable, Optional
from config import REVIEWS_XLSX, REVIEWS_CSV

import pandas as pd

MONTHS = ("Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
          "Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?")
MONTH_NUM = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

# Start of a review block: "[Name](profile url) wrote a review Aug 10"
BLOCK_RE = re.compile(
    r"\[([^\]]+)\]\((http://www\.tripadvisor\.com/Profile/[^)]+)\)\s*wrote a review\s+([^\r\n]+)"
)
# "5 of 5 bubbles" -> overall rating
RATING_RE = re.compile(r"(\d(?:\.\d)?)\s+of\s+5\s+bubbles")
# "### [Title](.../ShowUserReviews-...-r1072512459-...)"
TITLE_RE = re.compile(r"###\s*\[([^\]]*)\]\(([^)]*-r(\d+)-[^)]*)\)")
# "Date of stay:" then a blank line then "August 2026"
STAY_RE = re.compile(rf"Date of stay:\s*({MONTHS})\s+(\d{{4}})", re.IGNORECASE | re.DOTALL)
TRIP_RE = re.compile(r"Trip type:\s*([^\r\n]+)", re.DOTALL)


def parse_written(token: str, today: date):
    """Turn the text after 'wrote a review' into (year, month).

    TripAdvisor writes it four ways:
        'Jul 2026'  -> (2026, 7)
        'Aug 10'    -> day of the current year
        'Yesterday' -> today
        'Today'     -> today
    A date with no year that lands in the future belongs to last year
    (e.g. 'Dec 15' seen in January).
    """
    token = token.strip()
    m = re.match(rf"({MONTHS})\s+(\d{{1,4}})", token, re.IGNORECASE)
    if m:
        month = MONTH_NUM[m.group(1)[:3].lower()]
        num = m.group(2)
        if len(num) == 4:                      # a year
            return (int(num), month)
        year = today.year                      # a day-of-month
        if (year, month) > (today.year, today.month):
            year -= 1
        return (year, month)
    return (today.year, today.month)           # Today / Yesterday / anything else


def clean(text: str) -> str:
    """Undo HTML entities, drop markdown images and links, tidy whitespace."""
    text = html.unescape(text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)      # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)   # links -> their text
    text = text.replace("\r", " ")
    text = re.sub(r"\\([\\_*`\[\]])", r"\1", text)   # markdown escapes
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def parse_page(markdown: str, today: date):
    """Returns a list of review dicts found on one saved page."""
    markdown = markdown.replace("\r\n", "\n")
    starts = [(m.start(), m) for m in BLOCK_RE.finditer(markdown)]
    rows = []

    for i, (pos, m) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(markdown)
        block = markdown[pos:end]

        title_m = TITLE_RE.search(block)

        # Some reviews are posted with no title. Then the body starts right
        # after the overall rating line instead of after the title heading.
        head = block[:title_m.start()] if title_m else block
        rating_m = RATING_RE.search(head)

        if title_m:
            body_start = title_m.end()
        elif rating_m:
            body_start = rating_m.end()
        else:
            continue                            # no title and no rating: not a review

        after = block[body_start:]
        cut = re.search(r"\n\s*Read more\s*\n", after)
        if not cut:
            cut = re.search(r"\n\s*Date of stay:", after)
        body = after[:cut.start()] if cut else after

        if not body.strip():
            continue  

        stay_m = STAY_RE.search(block)
        trip_m = TRIP_RE.search(block)
        year, month = parse_written(m.group(3), today)

        # Untitled reviews have no id in the page, so build a stable one from
        # the reviewer, the date and the text. Same review -> same id on every
        # re-scrape, even if it has moved to a different page.
        if title_m:
            review_id = title_m.group(3)
        else:
            seed = f'{m.group(2)}|{m.group(3)}|{clean(body)[:200]}'
            review_id = "syn" + hashlib.md5(seed.encode("utf-8")).hexdigest()[:13]

        rows.append({
            "review_id":     review_id,
            "reviewer":      clean(m.group(1)),
            "profile_url":   m.group(2),
            "written_raw":   m.group(3).strip(),
            "written_year":  year,
            "written_month": month,
            "rating":        float(rating_m.group(1)) if rating_m else None,
            "title":         clean(title_m.group(1)) if title_m else "",
            "text":          clean(body),
            "stay_month":    (f"{stay_m.group(1)} {stay_m.group(2)}" if stay_m else None),
            "trip_type":     clean(trip_m.group(1)) if trip_m else None,
        })

    return rows


def _emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):
    if progress_callback:
        progress_callback(message)
    else:
        print(message)


def main(folder: str,
         csv_output: str = str(REVIEWS_CSV),
         xlsx_output: str = str(REVIEWS_XLSX),
         progress_callback: Optional[Callable[[str], None]] = None):
    today = date.today()
    paths = sorted(glob.glob(os.path.join(folder, "or*.md")))
    if not paths:
        raise FileNotFoundError(f"No or*.md files found in {folder}")

    all_rows = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            rows = parse_page(f.read(), today)
        _emit(f"{os.path.basename(path)}: {len(rows)} reviews", progress_callback)
        for r in rows:
            r["source_file"] = os.path.basename(path)
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    before = len(df)
    df = df.drop_duplicates(subset="review_id", keep="first")
    _emit(f"{before} rows, {before - len(df)} duplicates removed -> {len(df)} reviews", progress_callback)

    # keep only the last CUTOFF_YEARS
    cutoff = (today.year - 2, today.month)
    in_window = df.apply(lambda r: (r["written_year"], r["written_month"]) >= cutoff, axis=1)
    _emit(f"{(~in_window).sum()} reviews older than {cutoff[0]}-{cutoff[1]:02d} dropped", progress_callback)
    df = df[in_window]

    os.makedirs(os.path.dirname(csv_output), exist_ok=True)
    os.makedirs(os.path.dirname(xlsx_output), exist_ok=True)
    df.to_excel(xlsx_output, index=False)
    df.to_csv(csv_output, index=False, encoding="utf-8")
    _emit(f"Saved {xlsx_output} / {csv_output} with {len(df)} rows", progress_callback)

    _emit("Empty fields:", progress_callback)
    _emit(str(df.replace("", pd.NA).isna().sum()), progress_callback)
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", help="folder with or*.md files")
    parser.add_argument("--csv", default=str(REVIEWS_CSV))
    parser.add_argument("--xlsx", default=str(REVIEWS_XLSX))
    args = parser.parse_args()
    main(args.folder, csv_output=args.csv, xlsx_output=args.xlsx)