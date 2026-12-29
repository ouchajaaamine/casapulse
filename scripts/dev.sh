#!/usr/bin/env bash
# usage: bash scripts/dev.sh   then open http://localhost:3000   (Ctrl+C stops everything)
# runs the API and the map on this PC, against the database in k3s
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
export PATH="$HOME/.local/node/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1
trap 'kill $(jobs -p) 2>/dev/null' EXIT

set -a; . "$ROOT/.env"; set +a

[ -d "$ROOT/services/api/.venv" ] || { python3 -m venv "$ROOT/services/api/.venv"; "$ROOT/services/api/.venv/bin/pip" install -q -r "$ROOT/services/api/requirements.txt"; }
[ -d "$ROOT/web/node_modules" ] || (cd "$ROOT/web" && npm install --no-fund --no-audit)

echo "waiting for postgres..."
kubectl -n casapulse wait --for=condition=ready pod/postgres-0 --timeout=300s
kubectl -n casapulse port-forward svc/postgres 15432:5432 >/tmp/casapulse-pf.log 2>&1 &
sleep 3

(cd "$ROOT/services/api" && DATABASE_URL="postgresql://casapulse:${POSTGRES_PASSWORD}@localhost:15432/casapulse" \
  .venv/bin/uvicorn api.main:build --factory --port 8000) &
unset POSTGRES_PASSWORD

(cd "$ROOT/web" && npm run dev -- -p 3000) &

echo "API  : http://localhost:8000/api/vehicles"
echo "Carte: http://localhost:3000"
wait
