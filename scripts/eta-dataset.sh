#!/usr/bin/env bash
# usage: bash scripts/eta-dataset.sh [version]     default: v1
# builds the ETA dataset from backfill/ into s3://.../datasets/eta/<version>/ with the image deployed now
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/casapulse.yaml}"
VERSION="${1:-v1}"

TAG=$(kubectl -n casapulse get deploy simulator -o jsonpath='{.spec.template.spec.containers[0].image}' | cut -d: -f2)
IMAGE="ghcr.io/ouchajaaamine/casapulse-eta:$TAG"
echo "image: $IMAGE   version: $VERSION"

kubectl -n casapulse delete job eta-dataset --ignore-not-found --wait=true
sed -e "s#IMAGE#$IMAGE#" -e "s#\"VERSION\"#\"$VERSION\"#" "$ROOT/deploy/jobs/eta-dataset.yaml" | kubectl apply -f -

kubectl -n casapulse wait --for=condition=Ready pod -l job-name=eta-dataset --timeout=180s >/dev/null
kubectl -n casapulse logs -f job/eta-dataset
kubectl -n casapulse wait --for=condition=Complete job/eta-dataset --timeout=60s
