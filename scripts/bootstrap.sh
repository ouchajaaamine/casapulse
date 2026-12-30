#!/usr/bin/env bash
# usage: bash scripts/bootstrap.sh   (right after `terraform apply` in infra/terraform/ephemeral)
# gets kubectl access, installs ArgoCD and hands it the app-of-apps; everything else comes from Git
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="$HOME/.kube/casapulse.yaml"
START=$(date +%s)
step() { echo "[+$(( $(date +%s) - START ))s] $*"; }

IP="$(terraform -chdir="$ROOT/infra/terraform/ephemeral" output -raw public_ip)"

step "waiting for k3s to finish installing on $IP"
for i in $(seq 1 60); do
  if bash "$ROOT/scripts/get-kubeconfig.sh" >/dev/null 2>&1 && kubectl get nodes 2>/dev/null | grep -q ' Ready'; then
    break
  fi
  [ "$i" = 60 ] && { echo "k3s not ready after 10 min"; exit 1; }
  sleep 10
done
step "k3s ready: $(kubectl get nodes --no-headers | awk '{print $1, $2, $5}')"

# the database password lives in SSM; created only the first time
bash "$ROOT/scripts/put-secrets.sh"

step "installing ArgoCD"
kubectl apply -k "$ROOT/deploy/argocd" --server-side --force-conflicts >/dev/null
kubectl -n argocd rollout status statefulset/argocd-application-controller --timeout=300s >/dev/null
for d in argocd-repo-server argocd-server argocd-redis; do
  kubectl -n argocd rollout status "deploy/$d" --timeout=300s >/dev/null
done

step "handing the app-of-apps to ArgoCD"
kubectl apply -f "$ROOT/deploy/root.yaml" >/dev/null

step "waiting for ArgoCD to bring everything back from Git"
for i in $(seq 1 90); do
  apps=$(kubectl -n argocd get applications --no-headers 2>/dev/null || true)
  n=$(echo "$apps" | grep -c . || true)
  ok=$(echo "$apps" | grep -c 'Synced *Healthy' || true)
  if [ "$n" -ge 4 ] && [ "$n" = "$ok" ] && curl -sf -m 5 "http://$IP/api/vehicles" | grep -q '"id"'; then
    break
  fi
  [ "$i" = 90 ] && { echo "not everything is healthy after 15 min:"; echo "$apps"; exit 1; }
  sleep 10
done
kubectl -n argocd get applications

step "restoring the MLflow database from S3"
bash "$ROOT/scripts/restore-db.sh"
step "map live on http://$IP"
