#!/bin/zsh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="$BACKEND_DIR/.venv"
RUN_DIR="$ROOT_DIR/.run"
BACKEND_LOG="$RUN_DIR/backend.log"
FRONTEND_LOG="$RUN_DIR/frontend.log"
COMPOSE_FILE="$ROOT_DIR/compose.yml"
DB_HOST_PORT="55432"
DB_NAME="hotel_reviews"
DB_USER="hotel_app"
DB_PASSWORD="hotel_app_dev"
DOCKER_DATABASE_URL="postgresql://${DB_USER}:${DB_PASSWORD}@127.0.0.1:${DB_HOST_PORT}/${DB_NAME}"
DEFAULT_HOTEL_FOLDER="$BACKEND_DIR/data/downloaded_docs/Hotel_Review-g297895-d306376"
DEFAULT_HOTEL_ID="g297895-d306376"
BACKEND_PID=""
FRONTEND_PID=""
SETUP_ONLY=0
SKIP_INSTALL=0
SEED_SAMPLE=0
HOTEL_FOLDER="$DEFAULT_HOTEL_FOLDER"
HOTEL_ID="$DEFAULT_HOTEL_ID"
ENV_FILE="$BACKEND_DIR/.env"
STARTED_DB=0

print_step() {
  printf '\n[%s] %s\n' "$1" "$2"
}

usage() {
  cat <<EOF
Usage: ./run-local-macos.sh [--setup-only] [--skip-install]

  --setup-only   Install dependencies but do not start the backend/frontend
  --skip-install Reuse existing installs and start services immediately
  --seed-sample  Load bundled review artifacts into Docker DB and generate summaries before startup
EOF
}

cleanup() {
  local exit_code=$?

  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
    kill "$BACKEND_PID" >/dev/null 2>&1 || true
  fi

  if [[ -n "$FRONTEND_PID" ]] && kill -0 "$FRONTEND_PID" >/dev/null 2>&1; then
    kill "$FRONTEND_PID" >/dev/null 2>&1 || true
  fi

  if (( STARTED_DB )); then
    docker compose -f "$COMPOSE_FILE" stop db >/dev/null 2>&1 || true
  fi

  trap - INT TERM EXIT
  exit $exit_code
}

require_env_key() {
  local key="$1"

  if ! grep -Eq "^${key}=.+" "$ENV_FILE"; then
    echo "Missing ${key} in $ENV_FILE" >&2
    exit 1
  fi
}

wait_for_db() {
  local attempts=20
  local count=1

  while (( count <= attempts )); do
    if docker compose -f "$COMPOSE_FILE" exec -T db \
      pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1; then
      return 0
    fi

    sleep 1
    count=$((count + 1))
  done

  echo "Docker Postgres did not become ready in time." >&2
  docker compose -f "$COMPOSE_FILE" logs db >&2 || true
  exit 1
}

wait_for_backend() {
  local attempts=20
  local count=1

  while (( count <= attempts )); do
    if ! kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
      echo "Backend exited during startup. Last log lines:" >&2
      tail -n 30 "$BACKEND_LOG" >&2 || true
      exit 1
    fi

    if command -v curl >/dev/null 2>&1 \
      && curl --silent --fail http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
      return 0
    fi

    sleep 1
    count=$((count + 1))
  done

  echo "Backend did not become healthy in time. Last log lines:" >&2
  tail -n 30 "$BACKEND_LOG" >&2 || true
  exit 1
}

seed_sample_data() {
  if [[ ! -d "$HOTEL_FOLDER" ]]; then
    echo "Sample hotel folder not found: $HOTEL_FOLDER" >&2
    exit 1
  fi

  print_step 6 "Loading bundled sample hotel into Docker Postgres"
  cd "$BACKEND_DIR"
  DATABASE_URL="$DOCKER_DATABASE_URL" python -m pipeline.load "$HOTEL_FOLDER"

  print_step 7 "Generating summaries for bundled sample hotel"
  DATABASE_URL="$DOCKER_DATABASE_URL" python -m pipeline.summarize "$HOTEL_ID"
}

for arg in "$@"; do
  case "$arg" in
    --setup-only)
      SETUP_ONLY=1
      ;;
    --skip-install)
      SKIP_INSTALL=1
      ;;
    --seed-sample)
      SEED_SAMPLE=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      usage >&2
      exit 1
      ;;
  esac
done

trap cleanup INT TERM EXIT

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required but was not found." >&2
  exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
  echo "npm is required but was not found." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required but was not found." >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "docker compose is required but was not found." >&2
  exit 1
fi

if [[ ! -f "$BACKEND_DIR/.env" ]]; then
  echo "Missing backend/.env. Create it before running this script." >&2
  exit 1
fi

require_env_key "OPENROUTER_API_KEY"

print_step 1 "Creating or reusing backend virtual environment"
if [[ ! -d "$VENV_DIR" ]]; then
  python3 -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"

if (( ! SKIP_INSTALL )); then
  print_step 2 "Installing backend dependencies into backend/.venv"
  python -m pip install --upgrade pip
  python -m pip install -r "$BACKEND_DIR/requirements.txt"

  print_step 3 "Installing frontend dependencies into frontend/node_modules"
  cd "$FRONTEND_DIR"
  npm install
else
  print_step 2 "Skipping dependency installation"
fi

if (( SETUP_ONLY )); then
  print_step 4 "Setup finished"
  cat <<EOF

Nothing was installed globally.
Python packages are inside backend/.venv and frontend packages are inside frontend/node_modules.
The Docker database will be created only when you run the full startup command.

To start both services later without reinstalling:
  ./run-local-macos.sh --skip-install
EOF
  exit 0
fi

mkdir -p "$RUN_DIR"

print_step 4 "Starting Docker Postgres"
docker compose -f "$COMPOSE_FILE" up -d db
STARTED_DB=1

print_step 5 "Waiting for Docker Postgres"
wait_for_db

if (( SEED_SAMPLE )); then
  seed_sample_data
fi

print_step 8 "Starting backend API"
cd "$BACKEND_DIR"
: > "$BACKEND_LOG"
source "$VENV_DIR/bin/activate"
DATABASE_URL="$DOCKER_DATABASE_URL" uvicorn app.api:app --reload --port 8000 > "$BACKEND_LOG" 2>&1 &
BACKEND_PID=$!

print_step 9 "Waiting for backend health"
wait_for_backend

print_step 10 "Starting frontend dev server"
cd "$FRONTEND_DIR"
: > "$FRONTEND_LOG"
npm run dev -- --host 127.0.0.1 > "$FRONTEND_LOG" 2>&1 &
FRONTEND_PID=$!

cat <<EOF

Services started.

Backend:
  URL: http://127.0.0.1:8000
  PID: $BACKEND_PID
  Log: $BACKEND_LOG

Database:
  Container: docker compose service db
  URL: $DOCKER_DATABASE_URL
  Schema: initialized from backend/sql/schema.sql on first container creation

Sample data:
  Bundled hotel seeding: $([[ "$SEED_SAMPLE" -eq 1 ]] && echo enabled || echo disabled)
  Hotel ID: $HOTEL_ID

Frontend:
  URL: http://127.0.0.1:5173
  PID: $FRONTEND_PID
  Log: $FRONTEND_LOG

Nothing was installed globally.
Press Ctrl-C in this terminal to stop both services.
EOF

wait "$BACKEND_PID" "$FRONTEND_PID"