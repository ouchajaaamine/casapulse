#!/usr/bin/env bash
# usage: bash scripts/dev.sh   then open http://localhost:3000   (Ctrl+C stops everything)
# runs the API and the map on this PC, against the database in k3s
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
export PATH="$HOME/.local/node/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1
# Ctrl+C stops the whole process group: API, map, tunnel and its watchdog
trap 'trap - EXIT; kill 0' EXIT INT TERM

POSTGRES_PASSWORD="$(aws ssm get-parameter --name /casapulse/db-password --with-decryption \
  --region eu-west-3 --query Parameter.Value --output text)"

[ -d "$ROOT/services/api/.venv" ] || { python3 -m venv "$ROOT/services/api/.venv"; "$ROOT/services/api/.venv/bin/pip" install -q -r "$ROOT/services/api/requirements.txt"; }
[ -d "$ROOT/web/node_modules" ] || (cd "$ROOT/web" && npm install --no-fund --no-audit)

echo "waiting for postgres..."
kubectl -n casapulse wait --for=condition=ready pod/postgres-0 --timeout=300s

# port-forward can hang without exiting: restart it when it dies, and kill it when the API loses the database
(
  while true; do
    kubectl -n casapulse port-forward svc/postgres 15432:5432 >>/tmp/casapulse-pf.log 2>&1 &
    pf=$!
    fails=0
    while kill -0 "$pf" 2>/dev/null; do
      sleep 10
      if curl -s -m 3 localhost:8000/readyz | grep -q unreachable; then fails=$((fails + 1)); else fails=0; fi
      if [ "$fails" -ge 2 ]; then echo "tunnel stuck, restarting it"; kill "$pf"; fi
    done
    sleep 1
  done
) &
sleep 3

(cd "$ROOT/services/api" && DATABASE_URL="postgresql://casapulse:${POSTGRES_PASSWORD}@localhost:15432/casapulse" \
  .venv/bin/uvicorn api.main:build --factory --port 8000) &
unset POSTGRES_PASSWORD

(cd "$ROOT/web" && npm run dev -- -p 3000) &

echo "API  : http://localhost:8000/api/vehicles"
echo "Carte: http://localhost:3000"
wait
