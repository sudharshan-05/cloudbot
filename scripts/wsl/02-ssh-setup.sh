#!/usr/bin/env bash
# Phase 2: OpenSSH server inside Ubuntu (WSL 2), locked down for local key-only access.
# Run as root:
#   wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/02-ssh-setup.sh <username> <path-to-public-key>
#
# Security settings (same ideas you'd use on an EC2 server):
#   - listens on 127.0.0.1:2222 only: nothing outside this PC can connect
#   - key authentication only, no passwords, no root login, one allowed user
set -euo pipefail

USERNAME="${1:?usage: 02-ssh-setup.sh <username> <public-key-file>}"
PUBKEY_FILE="${2:?usage: 02-ssh-setup.sh <username> <public-key-file>}"
PORT=2222

echo "==> Installing OpenSSH server"
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -q openssh-server

echo "==> Writing /etc/ssh/sshd_config.d/10-local-lab.conf"
cat > /etc/ssh/sshd_config.d/10-local-lab.conf <<EOF
# Local lab hardening (loaded by the main sshd_config via Include)
Port $PORT
ListenAddress 127.0.0.1
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers $USERNAME
MaxAuthTries 3
X11Forwarding no
EOF

echo "==> Installing public key for $USERNAME"
HOME_DIR="$(getent passwd "$USERNAME" | cut -d: -f6)"
install -d -m 700 -o "$USERNAME" -g "$USERNAME" "$HOME_DIR/.ssh"
KEY="$(tr -d '\r' < "$PUBKEY_FILE")"
touch "$HOME_DIR/.ssh/authorized_keys"
grep -qxF "$KEY" "$HOME_DIR/.ssh/authorized_keys" || echo "$KEY" >> "$HOME_DIR/.ssh/authorized_keys"
chown "$USERNAME:$USERNAME" "$HOME_DIR/.ssh/authorized_keys"
chmod 600 "$HOME_DIR/.ssh/authorized_keys"

echo "==> Checking config syntax (sshd -t)"
mkdir -p /run/sshd
sshd -t

echo "==> Using the classic ssh.service instead of socket activation"
# Ubuntu 24.04 starts sshd on demand via ssh.socket, which ignores Port/ListenAddress
# unless regenerated. A normal service reads sshd_config directly: simpler to learn.
systemctl disable --now ssh.socket >/dev/null 2>&1 || true
systemctl enable ssh.service >/dev/null 2>&1
systemctl restart ssh.service

echo "==> Listening sockets for sshd:"
ss -tlnp | grep sshd
echo "==> Done. From Windows:  ssh -p $PORT $USERNAME@127.0.0.1"
