#!/usr/bin/env bash
# Usage: scripts/test_api.sh [base_url]
# Sends one valid and two invalid requests and prints the HTTP status codes.
set -uo pipefail
BASE_URL="${1:-http://127.0.0.1:8000}"
VALID='{"brand_name":"FinEdge Mumbai","industry":"Fintech","brand_voice":"Professional, clear, optimistic and jargon-light","target_audience":"CFOs and finance leaders at Indian SMEs","topic":"Secure digital payments for SMEs","context":"Digital payments are becoming central to how SMEs get paid. Strong authentication and clear audit trails help finance teams reduce operational risk.","objective":"Educate the audience and start a discussion","content_constraints":["avoid: guaranteed returns"],"dry_run":true}'

echo "== 1. valid request (expect 200) =="
curl -sS -o /tmp/linkedin_resp.json -w "HTTP %{http_code}\n" -X POST "${BASE_URL}/linkedin" -H 'Content-Type: application/json' -d "${VALID}"
python3 -m json.tool /tmp/linkedin_resp.json | head -60

echo; echo "== 2. missing required field 'topic' (expect 422) =="
curl -sS -w "\nHTTP %{http_code}\n" -X POST "${BASE_URL}/linkedin" -H 'Content-Type: application/json' \
  -d '{"brand_name":"FinEdge Mumbai","industry":"Fintech","brand_voice":"Professional","target_audience":"CFOs","objective":"Educate"}'

echo; echo "== 3. wrong type for dry_run (expect 422) =="
curl -sS -o /dev/null -w "HTTP %{http_code}\n" -X POST "${BASE_URL}/linkedin" -H 'Content-Type: application/json' \
  -d "${VALID/\"dry_run\":true/\"dry_run\":\"maybe\"}"
