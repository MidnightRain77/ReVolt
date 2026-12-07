#!/usr/bin/env bash
# End-to-end smoke test (CLAUDE.md §10, §16).
#
#   make reset && scripts/smoke.sh
#
# Assumes the local compose stack is up and seeded (make reset does both) and that
# `docker compose` can reach the postgres service, because the tamper step edits the stored
# certificate payload directly. Works with NHTSA_ENABLED=true and NHTSA_ENABLED=false: synthetic
# vehicles use the seeded recall list either way.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env"
  set +a
fi

BASE="${GATEWAY_URL:-http://localhost:${GATEWAY_PORT:-8080}}"
COMPOSE=(docker compose -f "$ROOT/infra/docker-compose.yml" --env-file "$ROOT/.env")

pass() { printf '  \033[32mok\033[0m   %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; exit 1; }
step() { printf '\n== %s\n' "$1"; }

# Read a dotted path out of JSON on stdin (lists indexed numerically).
json() {
  python3 -c '
import json, sys
value = json.load(sys.stdin)
for part in sys.argv[1].split("."):
    value = value[int(part)] if isinstance(value, list) else value[part]
print(value)
' "$1"
}

login() {
  curl -fsS -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"$2\"}" "$BASE/api/auth/login"
}

step "Wait for the gateway"
for _ in $(seq 1 60); do
  if curl -fsS "$BASE/actuator/health/readiness" >/dev/null 2>&1; then break; fi
  sleep 2
done
curl -fsS "$BASE/actuator/health/readiness" >/dev/null || fail "gateway is not ready at $BASE"
pass "gateway ready at $BASE"

step "Login"
MANAGER_EMAIL="${SEED_MANAGER_EMAIL:?SEED_MANAGER_EMAIL must be set in .env}"
MANAGER_PASSWORD="${SEED_MANAGER_PASSWORD:?SEED_MANAGER_PASSWORD must be set in .env}"
TOKEN="$(login "$MANAGER_EMAIL" "$MANAGER_PASSWORD" | json accessToken)"
AUTH="Authorization: Bearer $TOKEN"
pass "logged in as $MANAGER_EMAIL"

step "Appraise the three demo cars"
appraise() {
  curl -fsS -X POST -H "$AUTH" "$BASE/api/vehicles/$1/appraisals"
}

CAR1="$(appraise 5YJ3EA1S8PF900001)"
CAR1_ID="$(printf '%s' "$CAR1" | json id)"
ROUTE1="$(printf '%s' "$CAR1" | json route)"
[ "$ROUTE1" = "CPO" ] || fail "Car 1 (Healthy) routed $ROUTE1, expected CPO"
pass "Car 1 Healthy -> CPO (offer \$$(printf '%s' "$CAR1" | json offer.offer_usd))"

CAR2="$(appraise KM8KR8A1XNU900002)"
CAR2_ID="$(printf '%s' "$CAR2" | json id)"
ROUTE2="$(printf '%s' "$CAR2" | json route)"
[ "$ROUTE2" = "WHOLESALE" ] || fail "Car 2 (Mystery) routed $ROUTE2, expected WHOLESALE"
pass "Car 2 Mystery -> WHOLESALE (offer \$$(printf '%s' "$CAR2" | json offer.offer_usd))"

CAR3="$(appraise 3FMK1R5A0NM900003)"
ROUTE3="$(printf '%s' "$CAR3" | json route)"
[ "$ROUTE3" = "SECOND_LIFE" ] || fail "Car 3 (Abused) routed $ROUTE3, expected SECOND_LIFE"
pass "Car 3 Abused -> SECOND_LIFE"

step "Certificate: VALID, then TAMPERED"
CERT="$(curl -fsS -X POST -H "$AUTH" "$BASE/api/appraisals/$CAR1_ID/certificate")"
CERT_ID="$(printf '%s' "$CERT" | json id)"
STATUS="$(curl -fsS "$BASE/api/public/certificates/$CERT_ID/verify" | json status)"
[ "$STATUS" = "VALID" ] || fail "new certificate verified as $STATUS"
pass "certificate $CERT_ID verifies VALID"

"${COMPOSE[@]}" exec -T postgres \
  psql -U "${POSTGRES_USER:-revolt}" -d "${POSTGRES_DB:-revolt}" -q \
  -c "UPDATE certificate SET payload = jsonb_set(payload, '{soh_mean}', '99.999'::jsonb) WHERE id = '$CERT_ID';" \
  >/dev/null || fail "could not tamper with the certificate row (is the compose stack reachable?)"
STATUS="$(curl -fsS "$BASE/api/public/certificates/$CERT_ID/verify" | json status)"
[ "$STATUS" = "TAMPERED" ] || fail "tampered certificate verified as $STATUS"
pass "tampered payload detected as TAMPERED"

step "Customer link: upload charging history, offer must rise"
BEFORE="$(printf '%s' "$CAR2" | json offer.offer_usd)"
LINK="$(curl -fsS -X POST -H "$AUTH" "$BASE/api/appraisals/$CAR2_ID/customer-link" | json token)"
UPLOAD="$(curl -fsS -F "file=@$ROOT/data/demo/car2_charging.csv" \
  "$BASE/api/public/offer/$LINK/evidence")"
AFTER="$(printf '%s' "$UPLOAD" | json offerUsd)"
DELTA="$(printf '%s' "$UPLOAD" | json evidenceBonusUsd)"
python3 -c "import sys; sys.exit(0 if float(sys.argv[2]) > float(sys.argv[1]) else 1)" \
  "$BEFORE" "$AFTER" || fail "offer did not increase after the upload ($BEFORE -> $AFTER)"
pass "offer \$$BEFORE -> \$$AFTER (Evidence Bonus \$$DELTA)"

step "Alerts and portfolio"
ALERTS="$(curl -fsS -H "$AUTH" "$BASE/api/alerts")"
printf '%s' "$ALERTS" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))' >/dev/null
pass "alerts endpoint answered ($(printf '%s' "$ALERTS" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))') open)"

PORTFOLIO="$(curl -fsS -H "$AUTH" "$BASE/api/dashboard/portfolio")"
printf '%s' "$PORTFOLIO" | json vehicles >/dev/null
pass "portfolio reports $(printf '%s' "$PORTFOLIO" | json vehicles) vehicles"

printf '\nAll smoke checks passed.\n'
