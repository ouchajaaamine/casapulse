#!/usr/bin/env bash
# usage: bash scripts/apply-secrets.sh   (creates .env with a random password the first time)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"
NAMESPACE=casapulse

if [ ! -f "$ENV_FILE" ]; then
  umask 077
  echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > "$ENV_FILE"
  echo "created $ENV_FILE"
fi
set -a; . "$ENV_FILE"; set +a
: "${POSTGRES_PASSWORD:?missing in .env}"

DB_USER=casapulse
DB_NAME=casapulse

kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NAMESPACE" create secret generic casapulse-db \
  --from-literal=POSTGRES_USER="$DB_USER" \
  --from-literal=POSTGRES_DB="$DB_NAME" \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=DATABASE_URL="postgresql://$DB_USER:$POSTGRES_PASSWORD@postgres:5432/$DB_NAME" \
  --dry-run=client -o yaml | kubectl apply -f -
