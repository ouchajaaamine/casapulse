#!/usr/bin/env bash
# usage: bash scripts/get-kubeconfig.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="$(terraform -chdir="$ROOT/infra/terraform/ephemeral" output -raw public_ip)"
KEY="$HOME/.ssh/casapulse"
OUT="$HOME/.kube/casapulse.yaml"

# the node is rebuilt every session, so its host key changes
ssh-keygen -R "$IP" >/dev/null 2>&1 || true

mkdir -p "$HOME/.kube"
ssh -i "$KEY" -o StrictHostKeyChecking=accept-new "ubuntu@$IP" "sudo cat /etc/rancher/k3s/k3s.yaml" \
  | sed -e "s/127\.0\.0\.1/$IP/" -e 's/: default$/: casapulse/' > "$OUT"
chmod 600 "$OUT"

echo "kubeconfig: $OUT"
echo "run: export KUBECONFIG=$OUT"
