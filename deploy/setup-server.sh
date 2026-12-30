#!/bin/bash
set -euo pipefail

if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

apt-get update
apt-get install -y docker.io docker-compose-v2 git
systemctl enable --now docker
usermod -aG docker ubuntu

sudo -u ubuntu bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
touch /var/lib/cloud/queryproof-ready
