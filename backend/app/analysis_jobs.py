from __future__ import annotations

import os
import re
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from config import DATA_DIR
from pipeline import classify, extract, parse, scrape, summarize
from pipeline.load import load_hotel_data

STEPS = [
    ("scraping", "Scrape reviews"),
    ("parsing", "Parse reviews"),
    ("classifying", "Classify fake reviews"),
    ("extracting", "Extract review evidence"),
    ("loading", "Load into database"),
    ("summarizing", "Generate summaries"),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hotel_id_from_url(url: str) -> str | None:
    match = re.search(r"(g\d+-d\d+)", url or "")
    return match.group(1) if match else None


def fetch_analysis_from_db(db_url: str, hotel_id: str) -> dict[str, Any]:
    conn = psycopg2.connect(db_url)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT hotel_id, name, location, ta_rating, ta_review_count,
                       last_scraped_at, last_summarised_at
                FROM hotels WHERE hotel_id = %s
                """,
                (hotel_id,),
            )
            hotel = cur.fetchone()
            if not hotel:
                return {
                    "status": "not_analysed",
                    "hotel_id": hotel_id,
                    "message": "This hotel has not been analysed yet.",
                }

            cur.execute(
                """
                SELECT aspect, summary_text, stats, n_reviews, window_start, window_end
                FROM hotel_summaries WHERE hotel_id = %s
                """,
                (hotel_id,),
            )
            rows = cur.fetchall()
            if not rows:
                return {
                    "status": "pending",
                    "hotel_id": hotel_id,
                    "hotel": {"name": hotel["name"], "location": hotel["location"]},
                    "message": "Reviews collected, summaries not generated yet.",
                }

            by_aspect = {row["aspect"]: row for row in rows}
            summaries = {}
            for aspect in ["food", "accommodation", "customer_care"]:
                row = by_aspect.get(aspect)
                if not row:
                    summaries[aspect] = None
                    continue
                stats = row["stats"] or {}
                summaries[aspect] = {
                    "text": row["summary_text"],
                    "mentions": stats.get("mentions"),
                    "positive": stats.get("positive"),
                    "negative": stats.get("negative"),
                    "mixed": stats.get("mixed"),
                    "pct_positive": stats.get("pct_positive"),
                }

            first = rows[0]
            return {
                "status": "ready",
                "hotel": {
                    "hotel_id": hotel["hotel_id"],
                    "name": hotel["name"],
                    "location": hotel["location"],
                    "site_rating": float(hotel["ta_rating"]) if hotel["ta_rating"] else None,
                    "site_review_count": hotel["ta_review_count"],
                },
                "reviews_analysed": first["n_reviews"],
                "window": {"start": first["window_start"], "end": first["window_end"]},
                "last_updated": hotel["last_summarised_at"],
                "summaries": summaries,
            }
    finally:
        conn.close()


class AnalysisJobManager:
    def __init__(self):
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_job(self, url: str) -> dict[str, Any]:
        hotel_id = hotel_id_from_url(url)
        if not hotel_id:
            raise ValueError("That does not look like a TripAdvisor hotel URL.")

        job_id = uuid.uuid4().hex
        job = {
            "job_id": job_id,
            "url": url,
            "hotel_id": hotel_id,
            "status": "queued",
            "current_stage": "queued",
            "steps": [
                {"key": key, "label": label, "status": "pending"}
                for key, label in STEPS
            ],
            "events": [],
            "analysis": None,
            "error": None,
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        with self._lock:
            self._jobs[job_id] = job

        threading.Thread(target=self._run_job, args=(job_id,), daemon=True).start()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return deepcopy(job) if job else None

    def _log(self, job_id: str, stage: str, message: str):
        with self._lock:
            job = self._jobs[job_id]
            job["events"].append({
                "stage": stage,
                "message": message,
                "timestamp": now_iso(),
            })
            job["events"] = job["events"][-50:]
            job["updated_at"] = now_iso()

    def _set_step_status(self, job_id: str, stage: str, status: str):
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running" if status == "running" else job["status"]
            job["current_stage"] = stage
            for step in job["steps"]:
                if step["key"] == stage:
                    step["status"] = status
                    break
            job["updated_at"] = now_iso()

    def _fail(self, job_id: str, stage: str, error: str):
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "failed"
            job["current_stage"] = stage
            job["error"] = error
            for step in job["steps"]:
                if step["key"] == stage:
                    step["status"] = "failed"
                    break
            job["updated_at"] = now_iso()
        self._log(job_id, stage, error)

    def _complete(self, job_id: str, analysis: dict[str, Any]):
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "completed"
            job["current_stage"] = "completed"
            job["analysis"] = analysis
            for step in job["steps"]:
                if step["status"] != "completed":
                    step["status"] = "completed"
            job["updated_at"] = now_iso()

    def _run_job(self, job_id: str):
        job = self.get_job(job_id)
        if not job:
            return

        db_url = os.getenv("DATABASE_URL", "")
        if not db_url:
            self._fail(job_id, "queued", "DATABASE_URL is not configured.")
            return

        job_dir = Path(DATA_DIR) / "jobs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        parsed_reviews_csv = job_dir / "reviews.parsed.csv"
        reviews_csv = job_dir / "reviews.csv"
        reviews_xlsx = job_dir / "reviews.xlsx"
        aspects_path = job_dir / "aspects.jsonl"

        def progress(stage: str):
            return lambda message: self._log(job_id, stage, message)

        try:
            self._set_step_status(job_id, "scraping", "running")
            hotel_folder = scrape.scrape_hotel(job["url"], progress_callback=progress("scraping"))
            self._set_step_status(job_id, "scraping", "completed")

            self._set_step_status(job_id, "parsing", "running")
            parse.main(hotel_folder, csv_output=str(parsed_reviews_csv), xlsx_output=str(reviews_xlsx), progress_callback=progress("parsing"))
            self._set_step_status(job_id, "parsing", "completed")

            self._set_step_status(job_id, "classifying", "running")
            classify.main(str(parsed_reviews_csv), output_path=str(reviews_csv), progress_callback=progress("classifying"))
            self._set_step_status(job_id, "classifying", "completed")

            self._set_step_status(job_id, "extracting", "running")
            extract.main(str(reviews_csv), output_path=str(aspects_path), progress_callback=progress("extracting"))
            self._set_step_status(job_id, "extracting", "completed")

            self._set_step_status(job_id, "loading", "running")
            load_hotel_data(
                hotel_folder,
                reviews_path=str(reviews_csv),
                aspects_path=str(aspects_path),
                db_url=db_url,
                progress_callback=progress("loading"),
            )
            self._set_step_status(job_id, "loading", "completed")

            self._set_step_status(job_id, "summarizing", "running")
            summarize.summarize_hotel(job["hotel_id"], db_url=db_url, progress_callback=progress("summarizing"))
            self._set_step_status(job_id, "summarizing", "completed")

            analysis = fetch_analysis_from_db(db_url, job["hotel_id"])
            self._complete(job_id, analysis)
        except Exception as exc:
            current_stage = self.get_job(job_id)["current_stage"] if self.get_job(job_id) else "running"
            self._fail(job_id, current_stage, str(exc))


job_manager = AnalysisJobManager()