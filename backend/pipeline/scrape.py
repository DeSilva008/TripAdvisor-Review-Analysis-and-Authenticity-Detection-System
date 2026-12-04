# Drop-in replacement for backend/pipeline/scrape.py.
# Each account key receives up to SCRAPE_WORKERS concurrent review pages.
# Pages are processed and saved in order for the original date cutoff behavior.
import requests

import os

import json

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import pandas as pd

from urllib.parse import urlparse

import re

import sys

from datetime import date

from typing import Optional, Dict, Any, List, Callable

from config import KEYS_FILE, DOCS_DIR

# --- Configuration (override via environment variables if needed) ---

OUTPUT_FOLDER = str(DOCS_DIR)

DEFAULT_DELAY = float(os.getenv("DEFAULT_DELAY", "2"))           # Wait time between batches with new downloads (seconds)

HOTEL_URL   = os.getenv("HOTEL_URL", "")   # or pass as sys.argv[1]

CUTOFF_YEARS = 2

PER_PAGE     = 10          # TripAdvisor shows 10 reviews per review page

MAX_PAGES    = 300        # hard safety stop

OLD_PAGES_TO_STOP = 2      # stop after this many consecutive fully-old pages

# --- The "Waterfall" Strategy List ---

# Ordered from cheapest to most expensive ZenRows request mode. Each page

# starts at the top and only escalates if the previous attempt fails.

STRATEGIES: List[Dict[str, Any]] = [

    {"name": "1. Premium Proxy + JS Rendering", "params": {"premium_proxy": "true", "js_render": "true"}},

    {"name": "2. Auto Mode (Most Expensive/Reliable)", "params": {"mode": "auto"}},

]

LAST_GOOD = 0   # index in STRATEGIES that worked last time
LAST_GOOD_LOCK = Lock()
SCRAPE_WORKERS = max(1, min(4, int(os.getenv("SCRAPE_WORKERS", "3"))))
ZENROWS_KEY_WORKERS = max(1, min(8, int(os.getenv("ZENROWS_KEY_WORKERS", "3"))))
ZENROWS_429_RETRIES = max(0, min(5, int(os.getenv("ZENROWS_429_RETRIES", "3"))))
ZENROWS_429_BACKOFF = max(0.0, float(os.getenv("ZENROWS_429_BACKOFF", "5")))

# --- Custom Errors for Control Flow ---

class UsageLimitError(Exception):

    """Raised when the current API key has hit its ZenRows usage limit (HTTP 402)."""

    pass

class RateLimitError(Exception):
    """Raised when ZenRows rejects too many concurrent requests (HTTP 429)."""

    pass

class ConnectionLostError(Exception):

    """Raised when a request fails due to a local connectivity issue (DNS/no internet)."""

    pass

def emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):

    if progress_callback:

        progress_callback(message)

    else:

        print(message)

# --- Helper Functions for API Keys ---

def get_scrape_keys(progress_callback: Optional[Callable[[str], None]] = None):
    """Return distinct active keys and their source, without logging secrets.

    ZENROWS_API_KEYS takes priority over the single-key ZENROWS_API_KEY setting.
    When neither is set, use active rows in the optional Excel key file.
    """
    multiple = os.getenv("ZENROWS_API_KEYS", "").strip()
    if multiple:
        keys = list(dict.fromkeys(key.strip() for key in multiple.split(",") if key.strip()))
        return keys, "environment"

    single = os.getenv("ZENROWS_API_KEY", "").strip()
    if single:
        return [single], "environment"

    if not os.path.exists(KEYS_FILE):
        emit(f"Error: {KEYS_FILE} not found. Add active keys or set ZENROWS_API_KEYS.",
             progress_callback)
        return [], "excel"
    try:
        df = pd.read_excel(KEYS_FILE)
        if "status" not in df.columns:
            df["status"] = "active"
        active = df[df["status"].fillna("active") != "USED"]
        keys = list(dict.fromkeys(str(value).strip() for value in active["api_key"].dropna()
                                  if str(value).strip()))
        return keys, "excel"
    except Exception as exc:
        emit(f"Error reading key file: {exc}", progress_callback)
        return [], "excel"

def get_next_available_key(progress_callback: Optional[Callable[[str], None]] = None) -> Optional[str]:

    """Reads the Excel file and returns the first key that is NOT marked as USED."""

    try:

        env_key = os.getenv("ZENROWS_API_KEY", "").strip()

        if env_key:

            return env_key

        if not os.path.exists(KEYS_FILE):

            emit(f"Error: {KEYS_FILE} not found. Please create it with an 'api_key' column.", progress_callback)

            return None

        df = pd.read_excel(KEYS_FILE)

        # Ensure 'status' column exists, fill nan with 'active'

        if "status" not in df.columns:

            df["status"] = "active"

        else:

            df["status"] = df["status"].fillna("active")

        # Find first active key

        active_keys = df[df["status"] != "USED"]

        if not active_keys.empty:

            # Return the key as a string, stripped of whitespace

            return str(active_keys.iloc[0]["api_key"]).strip()

        else:

            return None

    except Exception as e:

        emit(f"Error reading Key file: {e}", progress_callback)

        return None

def mark_key_as_used(expired_key: str, progress_callback: Optional[Callable[[str], None]] = None) -> None:

    """Updates the Excel file to mark the given key as USED."""

    try:

        env_key = os.getenv("ZENROWS_API_KEY", "").strip()

        if env_key and env_key == str(expired_key).strip():

            emit("ZENROWS_API_KEY from environment is exhausted.", progress_callback)

            return

        df = pd.read_excel(KEYS_FILE)

        if "status" not in df.columns:

            df["status"] = "active"

        # Update the specific key

        # We convert to string to ensure matching works even if Excel stored it as text/number

        df.loc[df["api_key"].astype(str).str.strip() == str(expired_key).strip(), "status"] = "USED"

        # Save back to Excel

        df.to_excel(KEYS_FILE, index=False)

        emit(f"Updated {KEYS_FILE}: Marked key ending in ...{str(expired_key)[-4:]} as USED.", progress_callback)

    except Exception as e:

        emit(f"Error updating Key file: {e}", progress_callback)

# --- Core Scraping Logic ---

def clean_url(url: str) -> str:

    """Helper: Adds https:// if missing and trims whitespace."""

    url = str(url).strip()

    if not url.startswith(("http://", "https://")):

        url = f"https://{url}"

    return url

def make_page_url(base_url: str, offset: int) -> str:

    """Page 1 is the plain URL; later pages insert -or10-, -or20-, ... after -Reviews."""

    url = re.sub(r"-or\d+-", "-", clean_url(base_url))   # strip any offset already there

    if offset == 0:

        return url

    return url.replace("-Reviews-", f"-Reviews-or{offset}-", 1)

MONTHS = ("Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"

          "Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?")

DATE_RE = re.compile(rf"\b({MONTHS})\s+(\d{{4}})\b", re.IGNORECASE)

MONTH_NUM = {m: i + 1 for i, m in enumerate(

    ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"])}

WROTE_RE = re.compile(r"wrote a review\s+([A-Za-z]+)(?:\s+(\d{1,4}))?", re.IGNORECASE)

def page_dates(markdown: str):

    """Returns [(year, month), ...] for the dates reviews were WRITTEN.

    Only reads the 'wrote a review ...' pattern. Bare month-year strings are

    ignored: they are the date of stay or noise from the booking widget.

    TripAdvisor writes this date four ways:

        'wrote a review Jul 2026'   -> (2026, 7)

        'wrote a review Aug 21'     -> recent, no year given

        'wrote a review Yesterday'  -> recent

        'wrote a review Today'      -> recent

    Anything without a 4-digit year is one of the newest reviews, so it is

    counted as the current month.

    """

    now = (date.today().year, date.today().month)

    out = []

    for word, num in WROTE_RE.findall(markdown):

        key = word[:3].lower()

        if key in MONTH_NUM and num and len(num) == 4:

            out.append((int(num), MONTH_NUM[key]))

        else:

            out.append(now)

    return out

def cutoff_pair():

    today = date.today()

    return (today.year - CUTOFF_YEARS, today.month)

def scrape_and_save(raw_url: str,

                    current_api_key: str,

                    progress_callback: Optional[Callable[[str], None]] = None) -> Optional[str]:

    """

    Tries each strategy in STRATEGIES, cheapest first, until one succeeds.

    Raises:

        UsageLimitError: the current API key returned HTTP 402 (credits exhausted)

        ConnectionLostError: a request failed due to a local connectivity issue

    Returns:

        The scraped content as a string on success, None if every strategy failed for this URL.

    """

    global LAST_GOOD

    target_url = clean_url(raw_url)

    api_url = "https://api.zenrows.com/v1/"

    emit(f"--> Processing: {target_url}", progress_callback)

    with LAST_GOOD_LOCK:
        preferred = LAST_GOOD
    order = list(range(preferred, len(STRATEGIES))) + list(range(0, preferred))

    for idx in order:

        strategy = STRATEGIES[idx]

        emit(f"    Trying {strategy['name']}...", progress_callback)

        current_params = {

            "url": target_url,

            "apikey": current_api_key,

            "response_type": "markdown",

        }

        current_params.update(strategy["params"])

        try:

            timeout = 120 if strategy["params"].get("js_render") or strategy["params"].get("mode") else 45

            response = requests.get(api_url, params=current_params, timeout=timeout)

            # --- 1. CHECK FOR 402 USAGE LIMIT ---

            if response.status_code == 402:

                # We assume 402 is always a limit issue

                emit("CREDITS EXHAUSTED (402).", progress_callback)

                raise UsageLimitError("Account usage limit reached.")

            if response.status_code == 429:
                emit("ZenRows rate limit (429). Pausing before retry.", progress_callback)
                raise RateLimitError("Too many concurrent ZenRows requests.")

            # --- 2. SUCCESS ---

            if response.status_code == 200:

                cost = (

                    response.headers.get("In-Credits-Usage")

                    or response.headers.get("Zenrows-Credits-Usage")

                    or "?"

                )

                emit(f"    Success! (Cost: {cost} credits)", progress_callback)

                with LAST_GOOD_LOCK:
                    LAST_GOOD = idx

                return response.text

            # --- 3. GENERIC FAILURE (404, 403, 500) ---

            else:

                emit(f"    Failed ({response.status_code}).", progress_callback)

        # --- 4. CATCH CONNECTION ERRORS (No Internet / DNS Fail) ---

        except requests.exceptions.ConnectionError:

            emit("Connection Failed (Possible Internet/DNS issue).", progress_callback)

            raise ConnectionLostError()

        except (UsageLimitError, RateLimitError):

            raise  # Pass this up to main loop

        except Exception as e:

            emit(f"    Error: {e}", progress_callback)

    emit(f"All strategies failed for {target_url}", progress_callback)

    return None

def save_page(hotel_slug: str, offset: int, content: str) -> str:

    folder = os.path.join(OUTPUT_FOLDER, hotel_slug)

    os.makedirs(folder, exist_ok=True)

    path = os.path.join(folder, f"or{offset:05d}.md")

    with open(path, "w", encoding="utf-8") as f:

        f.write(content)

    return path

def fetch_page(hotel_url: str, hotel_slug: str, offset: int, key: str):
    """Fetch one page. Return messages for the main thread to report in order."""
    path = os.path.join(OUTPUT_FOLDER, hotel_slug, f"or{offset:05d}.md")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as f:
            return f.read(), False, [f"[or{offset}] already downloaded, skipping fetch"], None

    messages = []
    try:
        text = scrape_and_save(make_page_url(hotel_url, offset), key, messages.append)
        return text, True, messages, None
    except (UsageLimitError, RateLimitError, ConnectionLostError) as exc:
        return None, True, messages, exc

def scrape_hotel(hotel_url: str, progress_callback: Optional[Callable[[str], None]] = None) -> str:
    hotel_url = hotel_url.strip()
    if not hotel_url:
        raise ValueError("Give a hotel URL: python -m pipeline.scrape <url>")

    hotel_slug = urlparse(clean_url(hotel_url)).path.strip("/").split("-Reviews")[0].replace("/", "_")
    configured_keys, key_source = get_scrape_keys(progress_callback)
    if not configured_keys:
        raise RuntimeError("No active API keys.")
    active_keys = configured_keys[:ZENROWS_KEY_WORKERS]
    spare_keys = configured_keys[ZENROWS_KEY_WORKERS:]

    cutoff = cutoff_pair()
    emit(f"Hotel: {hotel_slug}", progress_callback)
    emit(f"Cutoff: {cutoff[0]}-{cutoff[1]:02d}", progress_callback)
    emit(f"Fetching up to {len(active_keys)} keys × {SCRAPE_WORKERS} pages "
         f"= {len(active_keys) * SCRAPE_WORKERS} concurrent pages.", progress_callback)

    offset, old_streak, no_date_streak, saved = 0, 0, 0, 0
    interactive = progress_callback is None
    stop = False

    def next_key(exhausted_key: str, page_offset: int) -> str:
        if exhausted_key in active_keys:
            if key_source == "excel":
                mark_key_as_used(exhausted_key, progress_callback)
            active_keys.remove(exhausted_key)
            if spare_keys:
                active_keys.append(spare_keys.pop(0))
        if not active_keys:
            raise RuntimeError("STOPPED: all API keys exhausted.")
        replacement = active_keys[(page_offset // PER_PAGE) % len(active_keys)]
        emit(f"An exhausted key was removed; retrying page with another key "
             f"(...{replacement[-4:]}).", progress_callback)
        return replacement

    # Keep a bounded batch so that at most key_count * SCRAPE_WORKERS - 1
    # pages are requested
    # beyond the cutoff. Only pages examined in order are written to disk.
    with ThreadPoolExecutor(max_workers=ZENROWS_KEY_WORKERS * SCRAPE_WORKERS) as pool:
        while offset < MAX_PAGES * PER_PAGE and not stop:
            batch_size = len(active_keys) * SCRAPE_WORKERS
            offsets = list(range(offset, min(offset + batch_size * PER_PAGE,
                                             MAX_PAGES * PER_PAGE), PER_PAGE))
            assignments = {page_offset: active_keys[index // SCRAPE_WORKERS]
                           for index, page_offset in enumerate(offsets)}
            futures = {page_offset: pool.submit(fetch_page, hotel_url, hotel_slug,
                                                page_offset, assignments[page_offset])
                       for page_offset in offsets}
            # Finish the batch before rotating keys, so retries cannot exceed
            # the configured number of requests in flight on another key.
            results = {page_offset: futures[page_offset].result() for page_offset in offsets}
            new_in_batch = False

            for page_offset in offsets:
                text, needs_save, messages, error = results[page_offset]
                for message in messages:
                    emit(message, progress_callback)

                retry_key = assignments[page_offset]
                if isinstance(error, UsageLimitError):
                    retry_key = next_key(retry_key, page_offset)
                elif retry_key not in active_keys:
                    retry_key = active_keys[(page_offset // PER_PAGE) % len(active_keys)]

                if error is not None:
                    # A parallel request may have used a now-exhausted key.
                    # Retry it on the main thread, which owns key rotation.
                    rate_failures = 1 if isinstance(error, RateLimitError) else 0
                    while True:
                        if rate_failures:
                            if rate_failures > ZENROWS_429_RETRIES:
                                raise RuntimeError(
                                    "ZenRows kept returning 429. Lower SCRAPE_WORKERS "
                                    "or check your plan's concurrency limit."
                                )
                            delay = min(60.0, ZENROWS_429_BACKOFF * 2 ** (rate_failures - 1))
                            emit(f"ZenRows 429: retrying page after {delay:g} seconds.",
                                 progress_callback)
                            time.sleep(delay)
                        try:
                            text = scrape_and_save(make_page_url(hotel_url, page_offset),
                                                   retry_key, progress_callback)
                            break
                        except UsageLimitError:
                            retry_key = next_key(retry_key, page_offset)
                        except RateLimitError:
                            rate_failures += 1
                        except ConnectionLostError as exc:
                            if interactive:
                                input("Internet lost. Press [ENTER] to resume...")
                            else:
                                raise RuntimeError("Internet lost while scraping.") from exc

                if text is None:
                    raise RuntimeError(f"All strategies failed at offset {page_offset}.")

                if needs_save:
                    save_page(hotel_slug, page_offset, text)
                    saved += 1
                    new_in_batch = True

                # Keep date-based stopping decisions in review-page order.
                dates = page_dates(text)
                if not dates:
                    no_date_streak += 1
                    emit(f"    no dates found ({no_date_streak})", progress_callback)
                    if no_date_streak >= 3:
                        emit("Three pages with no dates — probably past the last page. Stopping.",
                             progress_callback)
                        stop = True
                else:
                    no_date_streak = 0
                    newest = max(dates)
                    emit(f"    newest date on page: {newest[0]}-{newest[1]:02d}",
                         progress_callback)
                    if newest < cutoff:
                        old_streak += 1
                        if old_streak >= OLD_PAGES_TO_STOP:
                            emit("Reached reviews older than the cutoff. Done.", progress_callback)
                            stop = True
                    else:
                        old_streak = 0

                offset = page_offset + PER_PAGE
                if stop:
                    break

            # The old code waited after every new page. Wait once per batch.
            if new_in_batch and not stop and offset < MAX_PAGES * PER_PAGE:
                time.sleep(DEFAULT_DELAY)

    emit(f"Finished. {saved} new pages saved under {OUTPUT_FOLDER}/{hotel_slug}/",
         progress_callback)
    return os.path.join(OUTPUT_FOLDER, hotel_slug)

# --- Main Execution ---

if __name__ == "__main__":

    try:

        scrape_hotel((sys.argv[1] if len(sys.argv) > 1 else HOTEL_URL).strip())

    except Exception as exc:

        print(exc)

        raise
