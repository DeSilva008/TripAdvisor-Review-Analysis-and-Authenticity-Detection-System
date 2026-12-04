# Local macOS Setup

This repository now has one primary runtime path: the Dockerized live analysis stack.
Nothing here needs global Python or Node installation beyond the host tools you already use to run Docker and npm.

## Recommended path: fully isolated Docker stack

If you want the current implementation exactly as intended, use:

```bash
chmod +x run-docker-stack.sh
./run-docker-stack.sh
```

That command starts the full stack from [compose.yml](/Users/gihanliyanage/Documents/personal/projects/rumesh-research/compose.yml):
- frontend on `http://127.0.0.1:5173`
- Postgres on `127.0.0.1:55432`

The backend stays on the internal Docker network and is reached through the frontend's `/api` proxy, so it does not need to bind a host port.

The backend runs the live scrape → parse → classify → extract → load → summarize pipeline when a hotel URL is pasted into the frontend results page.

The Docker stack uses `backend/.env` for model and scraping keys. `ZENROWS_API_KEY` in that file is now enough for scraping; `api_keys.xlsx` is optional.

It does not use `backend/.venv` or your host `frontend/node_modules`; dependencies are installed into containers.

## Optional path: local frontend and backend, Docker database only

Keep this only if you specifically want to run the app outside containers while still isolating Postgres.

From the repository root:

```bash
chmod +x run-local-macos.sh
./run-local-macos.sh
```

That command does these things locally inside this repo:
- creates or reuses `backend/.venv`
- installs `backend/requirements.txt` into that virtual environment
- installs frontend dependencies into `frontend/node_modules`
- starts an isolated PostgreSQL container defined in `compose.yml`
- starts the backend API and frontend dev server

It does not use `sudo`, Homebrew, or global `pip install`.
It does not connect to or modify your other local PostgreSQL databases.

The script keeps running while both services are up. Press `Ctrl-C` in that terminal to stop both.

If you only want to install dependencies:

```bash
./run-local-macos.sh --setup-only
```

If dependencies are already installed and you just want to start both services:

```bash
./run-local-macos.sh --skip-install
```

If you want the bundled sample hotel data loaded into the Docker database and summarized before startup:

```bash
./run-local-macos.sh --seed-sample
```

That is the command to use if you want the pasted sample hotel URL to return a real result in the frontend.

## Prerequisites

Before running the script, make sure Docker Desktop is running.

Then create `backend/.env` with your model and scraping keys:

```env
OPENROUTER_API_KEY=sk-or-v1-your-key-here
MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

If you want scraping without `ZENROWS_API_KEY` in `backend/.env`, you can still provide `backend/api_keys.xlsx` for ZenRows.

The startup script injects this local Docker database URL for the backend:

```env
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews
```

That keeps this project isolated from the production databases on your machine.

## Manual start, if you do not want the helper to run them

Backend API:

```bash
cd backend
source .venv/bin/activate
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews uvicorn app.api:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm run dev
```

## Logs

When started through the helper, logs are written to:

- `./.run/backend.log`
- `./.run/frontend.log`

## Docker database lifecycle

Start only the database:

```bash
docker compose up -d db
```

Stop only the database:

```bash
docker compose stop db
```

Delete the container and its stored data volume:

```bash
docker compose down -v
```

## Manual pipeline entry points

The app normally runs the pipeline through the live job API, but the underlying modules can still be executed directly from `backend/`:

```bash
python -m pipeline.scrape "<tripadvisor hotel url>"
python -m pipeline.parse data/downloaded_docs/Hotel_Review-g297895-d306376
python -m pipeline.extract
python -m pipeline.load data/downloaded_docs/Hotel_Review-g297895-d306376
python -m pipeline.summarize g297895-d306376
```

The `--seed-sample` option remains a debugging convenience for the bundled sample hotel data and runs:

```bash
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews python -m pipeline.load data/downloaded_docs/Hotel_Review-g297895-d306376
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews python -m pipeline.summarize g297895-d306376
```