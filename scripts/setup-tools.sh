#!/usr/bin/env bash
# usage: bash scripts/setup-tools.sh

set -euo pipefail

AWSCLI_VERSION="2.44.1"
TERRAFORM_VERSION="1.17.3"
KUBECTL_VERSION="1.37.4"
HELM_VERSION="4.3.3"
K9S_VERSION="0.60.0"
GH_VERSION="2.107.0"

BIN_DIR="/usr/local/bin"

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "Ce script vise une machine x86_64 (amd64). Trouvé : $(uname -m)" >&2
  exit 1
fi

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT
cd "$WORK_DIR"

check_sha256() {
  local file="$1" expected="$2"
  echo "${expected}  ${file}" | sha256sum --check --status \
    || { echo "Empreinte SHA-256 invalide pour ${file}, arrêt." >&2; exit 1; }
  echo "  empreinte OK : ${file}"
}

echo "==> Paquets de base (curl, unzip, jq, ca-certificates)"
sudo apt-get update -qq
sudo apt-get install -y -qq curl unzip jq ca-certificates

echo "==> AWS CLI ${AWSCLI_VERSION}"
curl -fsSLo awscliv2.zip "https://awscli.amazonaws.com/awscli-exe-linux-x86_64-${AWSCLI_VERSION}.zip"
unzip -q awscliv2.zip
sudo ./aws/install --bin-dir "$BIN_DIR" --install-dir /usr/local/aws-cli --update

echo "==> Terraform ${TERRAFORM_VERSION}"
TF_ZIP="terraform_${TERRAFORM_VERSION}_linux_amd64.zip"
curl -fsSLO "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/${TF_ZIP}"
curl -fsSLO "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_SHA256SUMS"
check_sha256 "$TF_ZIP" "$(grep " ${TF_ZIP}\$" "terraform_${TERRAFORM_VERSION}_SHA256SUMS" | cut -d' ' -f1)"
unzip -qo "$TF_ZIP" terraform
sudo install -m 0755 terraform "$BIN_DIR/terraform"

echo "==> kubectl ${KUBECTL_VERSION}"
curl -fsSLO "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/amd64/kubectl"
check_sha256 kubectl "$(curl -fsSL "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256")"
sudo install -m 0755 kubectl "$BIN_DIR/kubectl"

echo "==> Helm ${HELM_VERSION}"
HELM_TGZ="helm-v${HELM_VERSION}-linux-amd64.tar.gz"
curl -fsSLO "https://get.helm.sh/${HELM_TGZ}"
check_sha256 "$HELM_TGZ" "$(curl -fsSL "https://get.helm.sh/${HELM_TGZ}.sha256sum" | cut -d' ' -f1)"
tar -xzf "$HELM_TGZ" linux-amd64/helm
sudo install -m 0755 linux-amd64/helm "$BIN_DIR/helm"

echo "==> k9s ${K9S_VERSION}"
K9S_TGZ="k9s_Linux_amd64.tar.gz"
K9S_URL="https://github.com/derailed/k9s/releases/download/v${K9S_VERSION}"
curl -fsSLO "${K9S_URL}/${K9S_TGZ}"
curl -fsSLO "${K9S_URL}/checksums.sha256"
check_sha256 "$K9S_TGZ" "$(grep " ${K9S_TGZ}\$" checksums.sha256 | cut -d' ' -f1)"
tar -xzf "$K9S_TGZ" k9s
sudo install -m 0755 k9s "$BIN_DIR/k9s"

echo "==> gh ${GH_VERSION}"
GH_TGZ="gh_${GH_VERSION}_linux_amd64.tar.gz"
GH_URL="https://github.com/cli/cli/releases/download/v${GH_VERSION}"
curl -fsSLO "${GH_URL}/${GH_TGZ}"
curl -fsSLO "${GH_URL}/gh_${GH_VERSION}_checksums.txt"
check_sha256 "$GH_TGZ" "$(grep " ${GH_TGZ}\$" "gh_${GH_VERSION}_checksums.txt" | cut -d' ' -f1)"
tar -xzf "$GH_TGZ"
sudo install -m 0755 "gh_${GH_VERSION}_linux_amd64/bin/gh" "$BIN_DIR/gh"

echo
echo "==> Versions installées"
aws --version
terraform version | head -n1
kubectl version --client | head -n1
helm version --short
k9s version --short | head -n1
gh --version | head -n1
jq --version
echo
echo "Tout est installé."
