#!/usr/bin/env bash
set -euo pipefail

PROXY_URL="${1:-http://127.0.0.1:7897/}"
NO_PROXY_VALUE="${NO_PROXY:-localhost,127.0.0.1,192.168.0.0/16,10.0.0.0/8,172.16.0.0/12,172.29.0.0/16,::1}"

if [[ "$(id -u)" -eq 0 ]]; then
  SUDO=""
else
  SUDO="sudo"
fi

echo "Configuring Docker daemon proxy: ${PROXY_URL}"
$SUDO mkdir -p /etc/systemd/system/docker.service.d
$SUDO tee /etc/systemd/system/docker.service.d/http-proxy.conf >/dev/null <<EOF
[Service]
Environment="HTTP_PROXY=${PROXY_URL}"
Environment="HTTPS_PROXY=${PROXY_URL}"
Environment="NO_PROXY=${NO_PROXY_VALUE}"
EOF

$SUDO systemctl daemon-reload
$SUDO systemctl restart docker

echo "Docker proxy environment:"
systemctl show --property=Environment docker
echo
echo "Now test:"
echo "  docker pull hello-world"
