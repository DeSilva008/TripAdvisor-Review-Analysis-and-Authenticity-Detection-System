"""
aggregate.py  -  counts the extractions for one hotel, straight from Postgres.

Usage:
    python aggregate.py g297895-d306376
"""
import os, sys, json
from collections import Counter
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from config import AGGREGATE_FILE

load_dotenv()
ASPECTS = ["food", "accommodation", "customer_care"]

def build_aggregate(hotel_id):
    """Returns the counted evidence for one hotel as a dict."""
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT name, location, ta_rating, ta_review_count "
                    "FROM hotels WHERE hotel_id = %s", (hotel_id,))
        hotel = cur.fetchone()
        if not hotel:
            print(f"No hotel {hotel_id} in the database"); return

        # every extraction joined to its review's date and rating
        cur.execute("""
            SELECT a.aspect, a.sentiment, a.points, a.quote, a.quote_ok,
                   r.written_year, r.written_month, r.rating
            FROM aspect_extractions a
            JOIN reviews r ON r.review_id = a.review_id
            WHERE r.hotel_id = %s
              AND r.is_fake IS NOT TRUE          -- filter step, harmless while NULL
              AND a.mentioned
        """, (hotel_id,))
        said = cur.fetchall()

        cur.execute("""
            SELECT COUNT(*) AS n, AVG(rating) AS avg_rating,
                   MIN(written_year * 100 + written_month) AS oldest,
                   MAX(written_year * 100 + written_month) AS newest
            FROM reviews WHERE hotel_id = %s AND is_fake IS NOT TRUE
        """, (hotel_id,))
        totals = cur.fetchone()
    conn.close()

    out = {
        "hotel": hotel["name"],
        "location": hotel["location"],
        "site_rating": float(hotel["ta_rating"]) if hotel["ta_rating"] else None,
        "site_review_count": hotel["ta_review_count"],
        "reviews_analysed": totals["n"],
        "avg_rating": round(float(totals["avg_rating"]), 2) if totals["avg_rating"] else None,
        "window": f"{totals['oldest']} to {totals['newest']}",
        "aspects": {},
    }

    for aspect in ASPECTS:
        rows = [r for r in said if r["aspect"] == aspect]
        n = len(rows)
        sent = Counter(r["sentiment"] for r in rows)

        praise, complaints, mixed_pts = Counter(), Counter(), Counter()
        for r in rows:
            if r["sentiment"] == "positive":
                bucket = praise
            elif r["sentiment"] == "negative":
                bucket = complaints
            else:
                bucket = mixed_pts
            for p in (r["points"] or []):
                bucket[str(p).strip().lower()] += 1

        by_half = Counter()
        for r in rows:
            half = f"{r['written_year']}H{1 if r['written_month'] <= 6 else 2}"
            by_half[(half, r["sentiment"])] += 1

        out["aspects"][aspect] = {
            "mentions": n,
            "mention_rate": round(n / totals["n"], 3) if totals["n"] else 0,
            "positive": sent["positive"], "negative": sent["negative"], "mixed": sent["mixed"],
            "pct_positive": round(100 * sent["positive"] / n, 1) if n else None,
            "top_praise": praise.most_common(10),
            "top_complaints": complaints.most_common(10),
            "mixed_points": mixed_pts.most_common(10),
            "over_time": {f"{h}-{s}": c for (h, s), c in sorted(by_half.items())},
            "quotes": {
                "positive": [r["quote"] for r in rows
                             if r["sentiment"] == "positive" and r["quote_ok"]][:3],
                "negative": [r["quote"] for r in rows
                             if r["sentiment"] == "negative" and r["quote_ok"]][:3],
                "mixed": [r["quote"] for r in rows
                          if r["sentiment"] == "mixed" and r["quote_ok"]][:3],
            },
        }
        
    return out

if __name__ == "__main__":
    agg = build_aggregate(sys.argv[1] if len(sys.argv) > 1 else "g297895-d306376")
    with open(AGGREGATE_FILE, "w", encoding="utf-8") as f:
        json.dump(agg, f, indent=2, ensure_ascii=False)
    print(json.dumps(agg, indent=2, ensure_ascii=False))