#!/usr/bin/env bash
# Run the Django API and the Vite dev server together. Ctrl-C stops both.
set -euo pipefail
set -m  # job control: each server gets its own process group, so we can kill it whole
cd "$(dirname "$0")/.."

(cd backend && exec .venv/bin/python manage.py runserver 8000) &
BACKEND=$!
(cd frontend && exec npm run dev -- --strictPort) &
FRONTEND=$!

cleanup() {
  trap - INT TERM EXIT
  echo "stopping servers..."
  kill -TERM -- -"$BACKEND" -"$FRONTEND" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "→ UI:  http://localhost:5173    API: http://localhost:8000/api/    (Ctrl-C to stop)"
# Exit (and stop the other one) as soon as either server dies.
wait -n
