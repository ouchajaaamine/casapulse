#!/usr/bin/env bash
# usage: bash scripts/backfill.sh [days] [seed]     default: 14 days, seed 42
# runs the backfill job with the simulator image that is deployed now, and follows its logs
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
DAYS="${1:-14}"
SEED="${2:-42}"

IMAGE=$(kubectl -n casapulse get deploy simulator -o jsonpath='{.spec.template.spec.containers[0].image}')
echo "image: $IMAGE   days: $DAYS   seed: $SEED"

kubectl -n casapulse delete job backfill --ignore-not-found --wait=true
sed -e "s#IMAGE#$IMAGE#" -e "s#\"DAYS\"#\"$DAYS\"#" -e "s#\"SEED\"#\"$SEED\"#" "$ROOT/deploy/jobs/backfill.yaml" | kubectl apply -f -

kubectl -n casapulse wait --for=condition=Ready pod -l job-name=backfill --timeout=120s >/dev/null
kubectl -n casapulse logs -f job/backfill
kubectl -n casapulse wait --for=condition=Complete job/backfill --timeout=60s
