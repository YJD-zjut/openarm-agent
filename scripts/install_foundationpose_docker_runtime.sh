#!/usr/bin/env bash
set -euo pipefail

if [[ "$(id -u)" -eq 0 ]]; then
  SUDO=""
else
  SUDO="sudo"
fi

if ! command -v apt-get >/dev/null 2>&1; then
  echo "This installer expects Ubuntu/Debian apt-get." >&2
  exit 1
fi

. /etc/os-release
if [[ "${ID:-}" != "ubuntu" ]]; then
  echo "Warning: this script was prepared for Ubuntu; detected ID=${ID:-unknown}" >&2
fi

echo "[1/5] Installing Docker apt repository prerequisites"
$SUDO apt-get update
$SUDO apt-get install -y ca-certificates curl gnupg

echo "[2/5] Adding Docker official apt repository"
$SUDO install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | $SUDO gpg --dearmor -o /etc/apt/keyrings/docker.gpg
$SUDO chmod a+r /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  ${VERSION_CODENAME} stable" | $SUDO tee /etc/apt/sources.list.d/docker.list >/dev/null

echo "[3/5] Installing Docker Engine"
$SUDO apt-get update
$SUDO apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
$SUDO systemctl enable --now docker

echo "[4/5] Adding NVIDIA Container Toolkit repository and installing runtime"
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  $SUDO gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  $SUDO tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
$SUDO apt-get update
$SUDO apt-get install -y nvidia-container-toolkit
$SUDO nvidia-ctk runtime configure --runtime=docker
$SUDO systemctl restart docker

echo "[5/5] Adding current user to docker group"
if [[ -n "${SUDO_USER:-}" ]]; then
  TARGET_USER="$SUDO_USER"
else
  TARGET_USER="$(id -un)"
fi
$SUDO usermod -aG docker "$TARGET_USER"

echo
echo "Docker and NVIDIA Container Toolkit installation finished."
echo "Log out and log back in, or run: newgrp docker"
echo
echo "Verification commands:"
echo "  docker run --rm hello-world"
echo "  docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi"
