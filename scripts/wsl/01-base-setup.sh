#!/usr/bin/env bash
# Phase 1: base Ubuntu setup for the local (WSL 2) lab.
# Run as root:   wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/01-base-setup.sh <username>
#
# - creates your Linux user (password is set by YOU afterwards with `passwd`)
# - keeps systemd on and makes your user the default WSL login
# - updates Ubuntu and installs everyday Linux utilities
# Safe to run more than once.
set -euo pipefail

USERNAME="${1:?usage: 01-base-setup.sh <username>}"

echo "==> Creating user '$USERNAME' (member of sudo)"
if id "$USERNAME" >/dev/null 2>&1; then
    echo "    user already exists"
else
    # No password yet: the account is locked for password login until you run `passwd`.
    useradd --create-home --shell /bin/bash --groups sudo "$USERNAME"
fi

echo "==> Writing /etc/wsl.conf (systemd on, default user)"
cat > /etc/wsl.conf <<EOF
# Read by WSL when the distro starts (after: wsl --terminate Ubuntu-24.04)
[boot]
systemd=true

[user]
default=$USERNAME
EOF

echo "==> Updating packages (apt update + upgrade)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get upgrade -y -q

echo "==> Installing Linux utilities"
apt-get install -y -q \
    ca-certificates curl wget gnupg git jq unzip tree htop \
    net-tools iproute2 dnsutils lsof \
    python3 python3-venv

echo "==> Done. Ubuntu $(. /etc/os-release && echo "$VERSION"), user '$USERNAME' ready."
