#!/usr/bin/env bash
# usage: bash scripts/restore-db.sh       bootstrap.sh calls it after a rebuild
# puts the last MLflow backup back into PostgreSQL, then restarts MLflow on it; does nothing without a backup
set -euo pipefail

export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
BUCKET=$(kubectl -n casapulse get deploy ingestion -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="S3_BUCKET")].value}')
KEY=backups/mlflow.sql.gz

if ! aws s3 ls "s3://$BUCKET/$KEY" >/dev/null 2>&1; then
  echo "no MLflow backup in S3, MLflow starts empty"
  exit 0
fi

kubectl -n casapulse wait --for=condition=Ready pod/postgres-0 --timeout=300s >/dev/null
psql_admin() { kubectl -n casapulse exec postgres-0 -- psql -U casapulse -d casapulse -v ON_ERROR_STOP=1 -q -c "$1"; }
psql_admin "DROP DATABASE IF EXISTS mlflow WITH (FORCE)"
psql_admin "CREATE DATABASE mlflow"
aws s3 cp "s3://$BUCKET/$KEY" - | gunzip | kubectl -n casapulse exec -i postgres-0 -- psql -U casapulse -d mlflow -q -v ON_ERROR_STOP=1 >/dev/null
kubectl -n casapulse rollout restart deploy/mlflow >/dev/null
kubectl -n casapulse rollout status deploy/mlflow --timeout=300s >/dev/null
echo "MLflow database restored from s3://$BUCKET/$KEY"
