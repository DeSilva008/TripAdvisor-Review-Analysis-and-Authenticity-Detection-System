-- Schema for the hotel review summarisation system.
-- Apply with:  psql -U postgres -d hotel_reviews -f sql/schema.sql
-- or paste into pgAdmin's Query Tool.

CREATE TABLE IF NOT EXISTS hotels (
    hotel_id           TEXT PRIMARY KEY,        -- 'g297895-d306376', from the TripAdvisor URL
    name               TEXT NOT NULL,
    url                TEXT NOT NULL,
    location           TEXT,
    ta_rating          NUMERIC(2,1),            -- TripAdvisor's own average
    ta_review_count    INTEGER,                 -- how many reviews the site claims
    last_scraped_at    TIMESTAMPTZ,
    last_summarised_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS reviews (
    review_id     TEXT PRIMARY KEY,             -- TripAdvisor's own review id
    hotel_id      TEXT NOT NULL REFERENCES hotels(hotel_id) ON DELETE CASCADE,
    reviewer      TEXT,
    profile_url   TEXT,
    written_year  SMALLINT NOT NULL,            -- date WRITTEN, not date of stay
    written_month SMALLINT NOT NULL,
    rating        NUMERIC(2,1),
    title         TEXT,
    body          TEXT NOT NULL,
    stay_month    TEXT,                         -- 'August 2026', month precision only
    trip_type     TEXT,
    source_file   TEXT,                         -- which or*.md page it came from
    is_fake       BOOLEAN,                      -- NULL = not yet judged, not "clean"
    spam_score    NUMERIC,
    scraped_at    TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_reviews_hotel_date
    ON reviews (hotel_id, written_year, written_month);

-- One row per review per aspect per model, so two models can be compared
-- without deleting either one's results.
CREATE TABLE IF NOT EXISTS aspect_extractions (
    review_id    TEXT NOT NULL REFERENCES reviews(review_id) ON DELETE CASCADE,
    aspect       TEXT NOT NULL,                 -- food | accommodation | customer_care
    mentioned    BOOLEAN NOT NULL,              -- false = the review did not discuss it
    sentiment    TEXT,                          -- positive | negative | mixed | NULL
    points       JSONB,                         -- short phrases, model's own wording
    quote        TEXT,                          -- verbatim from the review
    quote_ok     BOOLEAN,                       -- did the quote really appear? hallucination check
    model        TEXT NOT NULL,
    extracted_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (review_id, aspect, model)
);

CREATE INDEX IF NOT EXISTS idx_aspect_lookup
    ON aspect_extractions (aspect, sentiment) WHERE mentioned;

-- stats holds the exact counts the summary was written from, so any summary
-- can be audited against its evidence.
CREATE TABLE IF NOT EXISTS hotel_summaries (
    hotel_id     TEXT NOT NULL REFERENCES hotels(hotel_id) ON DELETE CASCADE,
    aspect       TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    stats        JSONB NOT NULL,
    n_reviews    INTEGER NOT NULL,
    window_start DATE,
    window_end   DATE,
    model        TEXT NOT NULL,
    created_at   TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (hotel_id, aspect)
);