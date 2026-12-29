#!/usr/bin/env bash
# usage: bash scripts/put-db-password.sh
# stores the database password in SSM once; External Secrets copies it into k3s.
# reuses POSTGRES_PASSWORD from .env if present, otherwise generates one.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME=/casapulse/db-password
REGION=eu-west-3

if aws ssm get-parameter --name "$NAME" --region "$REGION" >/dev/null 2>&1; then
  echo "$NAME already exists in SSM, nothing to do"
  exit 0
fi

if [ -f "$ROOT/.env" ]; then
  set -a; . "$ROOT/.env"; set +a
fi
PASSWORD="${POSTGRES_PASSWORD:-$(openssl rand -hex 24)}"

# through a private temp file, so the value never shows up in the process list
tmp="$(mktemp)"; chmod 600 "$tmp"; trap 'rm -f "$tmp"' EXIT
printf '%s' "$PASSWORD" > "$tmp"
aws ssm put-parameter --name "$NAME" --region "$REGION" --type SecureString \
  --value "file://$tmp" --description "CasaPulse PostgreSQL password" >/dev/null
echo "$NAME created (SecureString)"
