#!/usr/bin/env bash
# usage: bash scripts/backup-db.sh        run it before terraform destroy
# PostgreSQL lives on the EC2 and dies with it: this keeps the MLflow database (runs, registry, champion) in S3
set -euo pipefail

export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
BUCKET=$(kubectl -n casapulse get deploy ingestion -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="S3_BUCKET")].value}')
KEY=backups/mlflow.sql.gz
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

kubectl -n casapulse exec postgres-0 -- pg_dump -U casapulse -d mlflow --no-owner --clean --if-exists \
  | gzip | aws s3 cp - "s3://$BUCKET/$KEY"
aws s3 cp "s3://$BUCKET/$KEY" "s3://$BUCKET/backups/mlflow-$STAMP.sql.gz" --quiet
echo "saved s3://$BUCKET/$KEY ($(aws s3 ls "s3://$BUCKET/$KEY" | awk '{print $3}') bytes) and a dated copy"
