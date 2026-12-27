#!/usr/bin/env bash
# Verifies the running Docker Compose stack: health, networking, isolation,
# volume and data persistence. Run it from the project folder (where .env is):
#
#   bash scripts/verify_docker.sh                 # local default http://localhost:5000
#   bash scripts/verify_docker.sh http://localhost   # e.g. on EC2 (port 80)
#
# It restarts the containers once (to prove persistence) and deletes the
# test conversation it creates. It never deletes volumes or other data.
set -uo pipefail

BASE="${1:-http://localhost:5000}"
PROJECT=cloud-chatbot
NETWORK="${PROJECT}_chatbot-net"
VOLUME="${PROJECT}_mysql-data"
PY=$(command -v python3 || command -v python)
PASS=0; FAIL=0
COOKIES=$(mktemp)
trap 'rm -f "$COOKIES"' EXIT

ok()   { echo "  [PASS] $1"; PASS=$((PASS + 1)); }
bad()  { echo "  [FAIL] $1 ${2:+-> $2}"; FAIL=$((FAIL + 1)); }
check() { local name="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }
json() { "$PY" -c "import sys, json; print(json.load(sys.stdin)$1)"; }

APP=$(docker compose ps -q app); DB=$(docker compose ps -q db)
echo "Verifying Docker stack '$PROJECT' at $BASE"

echo "-- Compose & containers"
check "compose.yaml is valid" docker compose config --quiet
[ "$(docker inspect -f '{{.State.Health.Status}}' "$APP" 2>/dev/null)" = healthy ] && ok "app container healthy" || bad "app container healthy"
[ "$(docker inspect -f '{{.State.Health.Status}}' "$DB" 2>/dev/null)" = healthy ] && ok "db container healthy" || bad "db container healthy"
USER_ID=$(docker exec "$APP" id -u 2>/dev/null)
[ "$USER_ID" != "0" ] && [ -n "$USER_ID" ] && ok "app runs as non-root (uid $USER_ID)" || bad "app runs as non-root"

echo "-- Health endpoint"
HEALTH=$(curl -s -m 5 "$BASE/api/health")
[ "$(echo "$HEALTH" | json "['database']" 2>/dev/null)" = up ] && ok "GET /api/health -> database up" || bad "GET /api/health" "$HEALTH"

echo "-- Docker networking"
MEMBERS=$(docker network inspect -f '{{range .Containers}}{{.Name}} {{end}}' "$NETWORK" 2>/dev/null)
[[ "$MEMBERS" == *app* && "$MEMBERS" == *db* ]] && ok "app and db both on $NETWORK" || bad "network membership" "$MEMBERS"
DB_IP=$(docker exec "$APP" python -c "import socket; print(socket.gethostbyname('db'))" 2>/dev/null)
[ -n "$DB_IP" ] && ok "app resolves service name 'db' -> $DB_IP (Docker DNS)" || bad "DNS lookup of 'db'"
check "app opens TCP connection to db:3306" docker exec "$APP" python -c "import socket; socket.create_connection(('db', 3306), 3)"

echo "-- MySQL is not exposed"
[ -z "$(docker port "$DB" 2>/dev/null)" ] && ok "db publishes no ports to the host" || bad "db publishes ports" "$(docker port "$DB")"
if "$PY" -c "import socket; socket.create_connection(('127.0.0.1', 3306), 2)" 2>/dev/null; then
    bad "localhost:3306 is reachable"; else ok "localhost:3306 refused"; fi
if docker run --rm --entrypoint python "$(docker inspect -f '{{.Config.Image}}' "$APP")" \
       -c "import socket; socket.gethostbyname('db')" >/dev/null 2>&1; then
    bad "container outside the network can resolve 'db'"; else ok "container outside the network cannot reach 'db'"; fi

echo "-- Volume & persistence"
MOUNT=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/mysql"}}{{.Name}}{{end}}{{end}}' "$DB")
[ "$MOUNT" = "$VOLUME" ] && ok "MySQL data on named volume $VOLUME" || bad "volume mount" "$MOUNT"
CONV=$(curl -s -m 30 -c "$COOKIES" -b "$COOKIES" -H 'Content-Type: application/json' \
       -d '{"message":"verify_docker persistence check"}' "$BASE/api/chat" | json "['conversation']['id']" 2>/dev/null)
if [ -n "$CONV" ]; then
    ok "created test conversation $CONV"
    docker compose restart >/dev/null 2>&1
    for _ in $(seq 1 40); do curl -sf -m 3 "$BASE/api/health" >/dev/null && break; sleep 3; done
    COUNT=$(curl -s -b "$COOKIES" "$BASE/api/conversations/$CONV" | json "['messages'].__len__()" 2>/dev/null)
    [ "$COUNT" = 2 ] && ok "conversation survived 'docker compose restart' (2 messages)" || bad "persistence after restart" "$COUNT"
    [ "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -b "$COOKIES" "$BASE/api/conversations/$CONV")" = 204 ] \
        && ok "test conversation deleted" || bad "cleanup delete"
else
    bad "create test conversation"
fi

echo
echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
