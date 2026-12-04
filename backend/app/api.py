"""
api.py

Serves the stored summaries to the frontend.

    GET /api/analyse?url=<tripadvisor hotel url>
    GET /api/hotels
    GET /api/hotels/{hotel_id}/reviews?page=1&size=20

Run:
    uvicorn api:app --reload --port 8000
"""

import os
import re

import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import SimpleConnectionPool
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from pydantic import BaseModel

from app.analysis_jobs import job_manager

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "")
ASPECTS = ["food", "accommodation", "customer_care"]

app = FastAPI(title="Hotel Review Summaries")

# Vite dev server. Tighten this before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

pool: SimpleConnectionPool | None = None


class AnalysisJobRequest(BaseModel):
    url: str


@app.on_event("startup")
def startup():
    global pool
    pool = SimpleConnectionPool(1, 10, DB_URL)


@app.on_event("shutdown")
def shutdown():
    if pool:
        pool.closeall()


def query(sql, params=(), one=False):
    conn = pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()
    finally:
        pool.putconn(conn)


def hotel_id_from_url(url: str) -> str | None:
    """'...Hotel_Review-g297895-d306376-Reviews-...' -> 'g297895-d306376'"""
    m = re.search(r"(g\d+-d\d+)", url or "")
    return m.group(1) if m else None


@app.get("/api/analyse")
def analyse(url: str = Query(..., description="TripAdvisor hotel URL")):
    hotel_id = hotel_id_from_url(url)
    if not hotel_id:
        raise HTTPException(400, "That does not look like a TripAdvisor hotel URL.")

    return analysis_for_hotel(hotel_id)


def analysis_for_hotel(hotel_id: str):
    hotel = query("""
        SELECT hotel_id, name, location, ta_rating, ta_review_count,
               last_scraped_at, last_summarised_at
        FROM hotels WHERE hotel_id = %s
    """, (hotel_id,), one=True)

    if not hotel:
        return {"status": "not_analysed", "hotel_id": hotel_id,
                "message": "This hotel has not been analysed yet."}

    rows = query("""
        SELECT aspect, summary_text, stats, n_reviews, window_start, window_end
        FROM hotel_summaries WHERE hotel_id = %s
    """, (hotel_id,))

    if not rows:
        return {"status": "pending", "hotel_id": hotel_id,
                "hotel": {"name": hotel["name"], "location": hotel["location"]},
                "message": "Reviews collected, summaries not generated yet."}

    by_aspect = {r["aspect"]: r for r in rows}
    summaries = {}
    for aspect in ASPECTS:
        r = by_aspect.get(aspect)
        if not r:
            summaries[aspect] = None
            continue
        s = r["stats"] or {}
        summaries[aspect] = {
            "text": r["summary_text"],
            "mentions": s.get("mentions"),
            "positive": s.get("positive"),
            "negative": s.get("negative"),
            "mixed": s.get("mixed"),
            "pct_positive": s.get("pct_positive"),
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


@app.post("/api/analysis-jobs")
def start_analysis_job(payload: AnalysisJobRequest):
    try:
        return job_manager.start_job(payload.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/analysis-jobs/{job_id}")
def get_analysis_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(404, "Analysis job not found.")
    return job


@app.get("/api/hotels")
def list_hotels():
    return query("""
        SELECT h.hotel_id, h.name, h.location, h.ta_rating,
               h.last_summarised_at, COUNT(r.review_id) AS reviews_stored
        FROM hotels h
        LEFT JOIN reviews r ON r.hotel_id = h.hotel_id
        GROUP BY h.hotel_id
        ORDER BY h.name
    """)


@app.get("/api/hotels/{hotel_id}/reviews")
def hotel_reviews(hotel_id: str,
                  page: int = Query(1, ge=1),
                  size: int = Query(20, ge=1, le=100)):
    """Raw reviews behind a summary, so a user can check the evidence."""
    total = query("""
        SELECT COUNT(*) AS n FROM reviews
        WHERE hotel_id = %s AND is_fake IS NOT TRUE
    """, (hotel_id,), one=True)["n"]

    items = query("""
        SELECT review_id, title, body, rating, written_year, written_month, trip_type
        FROM reviews
        WHERE hotel_id = %s AND is_fake IS NOT TRUE
        ORDER BY written_year DESC, written_month DESC, review_id DESC
        LIMIT %s OFFSET %s
    """, (hotel_id, size, (page - 1) * size))

    return {"total": total, "page": page, "size": size, "items": items}


@app.get("/api/health")
def health():
    query("SELECT 1")
    return {"ok": True}