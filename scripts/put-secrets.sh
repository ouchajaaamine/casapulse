#!/usr/bin/env bash
# usage: bash scripts/put-secrets.sh
# stores each password in SSM once; External Secrets copies them into k3s.
# the database password reuses POSTGRES_PASSWORD from .env if present.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REGION=eu-west-3

if [ -f "$ROOT/.env" ]; then
  set -a; . "$ROOT/.env"; set +a
fi

put() {  # name, description, value
  if aws ssm get-parameter --name "$1" --region "$REGION" >/dev/null 2>&1; then
    echo "$1 already exists in SSM, nothing to do"
    return
  fi
  # through a private temp file, so the value never shows up in the process list
  local tmp; tmp="$(mktemp)"; chmod 600 "$tmp"
  printf '%s' "$3" > "$tmp"
  aws ssm put-parameter --name "$1" --region "$REGION" --type SecureString \
    --value "file://$tmp" --description "$2" >/dev/null
  rm -f "$tmp"
  echo "$1 created (SecureString)"
}

put /casapulse/db-password "CasaPulse PostgreSQL password" "${POSTGRES_PASSWORD:-$(openssl rand -hex 24)}"
put /casapulse/grafana-admin-password "CasaPulse Grafana admin password" "$(openssl rand -hex 16)"
