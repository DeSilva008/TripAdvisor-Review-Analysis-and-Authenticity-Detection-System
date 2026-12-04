
# TripAdvisor-Review-Analysis-and-Authenticity-Detection-System

This repository is a live hotel-review analysis application. A user pastes a
TripAdvisor hotel URL into the frontend, the backend starts an analysis job,
and the UI shows progress while the pipeline runs.

## Current architecture

The stack is:

1. React frontend on port `5173`
2. FastAPI backend on the internal Docker network
3. Postgres on port `55432`

The backend orchestrates these stages for each submitted hotel URL:

1. scrape TripAdvisor pages through ZenRows
2. parse the downloaded pages into structured reviews
3. screen reviews with the review authenticity classifier
4. extract aspect evidence from accepted reviews
5. load hotel, review, and extraction data into Postgres
6. generate final summaries from the stored results

Per-job artifacts are written under `backend/data/jobs/<job_id>/`.

## Fastest way to run it

Use the fully isolated Docker stack from the repository root:

```bash
chmod +x run-docker-stack.sh
./run-docker-stack.sh
```

Then open `http://127.0.0.1:5173` and paste a TripAdvisor hotel URL.

## Required configuration

Create `backend/.env` with at least:

```env
OPENROUTER_API_KEY=sk-or-v1-your-key-here
ZENROWS_API_KEY=your-zenrows-key-here
MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

Notes:

- `DATABASE_URL` is injected automatically by Docker Compose for the isolated stack.
- `backend/api_keys.xlsx` is optional. If present, the scraper can still use it, but the live implementation can run from `ZENROWS_API_KEY` alone.

## Main runtime entry points

- `compose.yml`: full frontend + backend + Postgres stack
- `run-docker-stack.sh`: one-command Docker launcher
- `run-local-macos.sh`: optional local helper that still uses Docker only for Postgres
- `backend/app/api.py`: FastAPI app and job endpoints
- `backend/app/analysis_jobs.py`: live job orchestration
- `frontend/src/Pages/Result.tsx`: progress UI and result handoff

## Notes on older material

Some pipeline modules still support direct CLI execution for debugging, but the
main path is the live job flow started from the frontend. If you are trying to
understand or run the current implementation, follow the Docker path above.
