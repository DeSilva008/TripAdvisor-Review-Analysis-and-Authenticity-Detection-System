#!/bin/zsh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$ROOT_DIR/backend/.env"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required but was not found." >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "docker compose is required but was not found." >&2
  exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing backend/.env. Create it before starting the stack." >&2
  exit 1
fi

if ! grep -Eq '^OPENROUTER_API_KEY=.+' "$ENV_FILE"; then
  echo "Missing OPENROUTER_API_KEY in backend/.env" >&2
  exit 1
fi

cd "$ROOT_DIR"
docker compose -f compose.yml up --build "$@"