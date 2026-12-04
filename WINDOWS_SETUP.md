# Windows Setup

This guide explains how to set up and run this project on a Windows laptop.

The recommended path is the fully isolated Docker stack. That is the closest
match to the current implementation and avoids installing backend or frontend
dependencies globally on your machine.

## What this project runs

The application has three parts:

1. a React frontend on `http://127.0.0.1:5173`
2. a FastAPI backend inside Docker
3. a PostgreSQL database on `127.0.0.1:55432`

When you paste a TripAdvisor hotel URL into the frontend, the backend runs this
pipeline:

1. scrape TripAdvisor review pages through ZenRows
2. parse the pages into structured reviews
3. screen reviews with the review authenticity classifier
4. extract aspect evidence from accepted reviews
5. load the results into PostgreSQL
6. generate final hotel summaries

## Recommended path: Docker on Windows

### Prerequisites

Install these on Windows first:

1. Docker Desktop for Windows
2. Git for Windows

Use PowerShell for the commands below.

Before continuing, make sure Docker Desktop is open and running.

### Step 1: clone the repository

```powershell
git clone <your-repo-url>
cd TripAdvisor-Review-Analysis-and-Authenticity-Detection-System
```

If you already have the repository, open PowerShell in the repository root.

### Step 2: create the backend environment file

Create a file named `backend/.env`.

Minimum required contents:

```env
OPENROUTER_API_KEY=sk-or-v1-your-key-here
ZENROWS_API_KEY=your-zenrows-key-here
MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

Notes:

- Do not add `DATABASE_URL` for the Docker setup. Docker Compose injects the correct internal database connection automatically.
- `ZENROWS_API_KEY` is required if you want to scrape a new hotel URL.
- `backend/api_keys.xlsx` is optional. The scraper can run from `ZENROWS_API_KEY` alone.

### Step 3: start the full stack

From the repository root, run:

```powershell
docker compose -f compose.yml up --build
```

What this does:

1. starts PostgreSQL in Docker
2. builds the backend image from `backend/Dockerfile`
3. builds the frontend image from `frontend/Dockerfile`
4. starts the backend and frontend containers

The first build can take a while, especially the backend image.

### Step 4: open the application

When the containers are up, open:

```text
http://127.0.0.1:5173
```

Paste a TripAdvisor hotel URL into the UI and start the analysis.

### Step 5: stop the stack

If `docker compose up` is running in the foreground, stop it with:

```powershell
Ctrl+C
```

If you started it in detached mode later, stop it with:

```powershell
docker compose -f compose.yml down
```

If you also want to remove the Postgres data volume:

```powershell
docker compose -f compose.yml down -v
```
### Step 6: Start again docker

Start docker after stoped using `ctrl + c`:

```powershell
docker compose -f compose.yml up
```
If any changes done to code:

```powershell
docker compose -f compose.yml up --build
```

## Useful Docker commands

### Start in detached mode

```powershell
docker compose -f compose.yml up --build -d
```

### See container status

```powershell
docker compose -f compose.yml ps
```

### View logs for all services

```powershell
docker compose -f compose.yml logs
```

### View logs for one service

```powershell
docker compose -f compose.yml logs backend
docker compose -f compose.yml logs frontend
docker compose -f compose.yml logs db
```

### Rebuild after code changes

```powershell
docker compose -f compose.yml up --build
```

## Verifying the stack

### Frontend

Open this in your browser:

```text
http://127.0.0.1:5173
```

### Database port

Postgres is exposed on:

```text
127.0.0.1:55432
```

### Backend

The backend stays on Docker's internal network and is normally reached through
the frontend's `/api` proxy. It does not need to be opened directly from the
host for normal use.

## Optional path: run backend and frontend locally on Windows, keep Postgres in Docker

Use this only if you explicitly want to run Python and Node on the host instead
of in containers.

### Extra prerequisites for the local path

Install these on Windows:

1. Python 3.11
2. Node.js 20 and npm

Keep Docker Desktop running because the database still runs in Docker.

### Fast local helper on Windows

This repository now includes a PowerShell helper similar to the macOS script:

```powershell
.\run-local-windows.ps1
```

Supported options:

```powershell
.\run-local-windows.ps1 -SetupOnly
.\run-local-windows.ps1 -SkipInstall
.\run-local-windows.ps1 -SeedSample
```

What it does:

1. creates or reuses `backend/.venv`
2. installs backend dependencies into that virtual environment
3. installs frontend dependencies into `frontend/node_modules`
4. starts the Docker Postgres container
5. optionally seeds the bundled sample hotel
6. starts the backend and frontend locally
7. writes logs to `.run/backend.log` and `.run/frontend.log`

Use the manual steps below only if you do not want to use the helper script.

### Step 1: start only the database

From the repository root:

```powershell
docker compose -f compose.yml up -d db
```

### Step 2: create a Python virtual environment

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks the activation script, run this in the same PowerShell window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate again:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 3: install frontend dependencies

Open a second PowerShell window in the repository root and run:

```powershell
cd frontend
npm install
```

### Step 4: prepare backend environment variables for local run

For the local Windows path, `backend/.env` should include the same keys as the
Docker path plus a local Docker database URL:

```env
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews
OPENROUTER_API_KEY=sk-or-v1-your-key-here
ZENROWS_API_KEY=your-zenrows-key-here
MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

### Step 5: start the backend locally

In the PowerShell window where the backend virtual environment is activated:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.api:app --reload --port 8000
```

### Step 6: start the frontend locally

In the second PowerShell window:

```powershell
cd frontend
npm run dev
```

Then open:

```text
http://127.0.0.1:5173
```

### Stop the local path

1. Stop the backend terminal with `Ctrl+C`
2. Stop the frontend terminal with `Ctrl+C`
3. Stop the database container with:

```powershell
docker compose -f compose.yml stop db
```

## Optional manual pipeline commands

The normal user path is through the frontend, but the underlying pipeline
modules can still be run manually from `backend/`.

Activate the backend environment first:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
```

Then you can run:

```powershell
python -m pipeline.scrape "<tripadvisor hotel url>"
python -m pipeline.parse data/downloaded_docs/Hotel_Review-g297895-d306376
python -m pipeline.extract
python -m pipeline.load data/downloaded_docs/Hotel_Review-g297895-d306376
python -m pipeline.summarize g297895-d306376
```

For these manual commands, make sure `backend/.env` includes:

```env
DATABASE_URL=postgresql://hotel_app:hotel_app_dev@127.0.0.1:55432/hotel_reviews
OPENROUTER_API_KEY=sk-or-v1-your-key-here
ZENROWS_API_KEY=your-zenrows-key-here
MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

## Common issues on Windows

### Docker Desktop is not running

Symptom:

- `docker` or `docker compose` commands fail

Fix:

1. start Docker Desktop
2. wait until Docker shows that the engine is running
3. rerun the command

### `OPENROUTER_API_KEY` missing

Symptom:

- backend container exits on startup
- analysis cannot proceed

Fix:

1. open `backend/.env`
2. add a valid `OPENROUTER_API_KEY`
3. restart the stack

### `ZENROWS_API_KEY` missing

Symptom:

- scraping a new hotel fails

Fix:

1. add `ZENROWS_API_KEY` to `backend/.env`
2. restart the stack if needed

### PowerShell blocks virtual environment activation

Symptom:

- `Activate.ps1` cannot be loaded

Fix in the current window only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Port `5173` or `55432` is already in use

Symptom:

- Docker reports a port binding error

Fix:

1. stop the process already using that port, or
2. change the host-side port mapping in `compose.yml`

### Frontend starts but API calls fail

If you are using the local Windows path, make sure:

1. the backend is running on port `8000`
2. the frontend is running from `frontend/`
3. the database container is up
4. `backend/.env` contains the local `DATABASE_URL`

## Which setup path should you use?

Use Docker if you want:

1. the simplest setup
2. the most isolated runtime
3. the closest match to the current project architecture

Use the local Windows path only if you need to debug Python or React directly
outside containers.