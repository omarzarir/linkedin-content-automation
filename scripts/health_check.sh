#!/usr/bin/env bash
# Usage: scripts/health_check.sh [base_url]   (default http://127.0.0.1:8000)
set -euo pipefail
BASE_URL="${1:-http://127.0.0.1:8000}"
echo "Checking ${BASE_URL}/health ..."
if ! RESPONSE=$(curl -fsS --max-time 5 "${BASE_URL}/health"); then
  echo "FAIL: service not reachable. Is uvicorn running? (see docs/troubleshooting.md)" >&2
  exit 1
fi
echo "${RESPONSE}"
echo "${RESPONSE}" | grep -q '"status":"ok"' && echo "OK" || { echo "FAIL: unexpected body" >&2; exit 1; }
