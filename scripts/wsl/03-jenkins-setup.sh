#!/usr/bin/env bash
# Phase 6: Jenkins LTS inside Ubuntu (WSL 2), using Docker Desktop's engine.
# Run as root:   wsl -d Ubuntu-24.04 -u root -- bash scripts/wsl/03-jenkins-setup.sh
#
# Follows https://www.jenkins.io/doc/book/installing/linux/ (Debian/Ubuntu LTS).
# Requires: systemd enabled, Docker Desktop WSL integration enabled for this distro.
set -euo pipefail

echo "==> Checking prerequisites"
[ "$(ps -p 1 -o comm=)" = systemd ] || { echo "systemd is not PID 1 (enable it in /etc/wsl.conf)"; exit 1; }
[ -S /var/run/docker.sock ] || { echo "No Docker socket: enable Docker Desktop > Settings > Resources > WSL integration"; exit 1; }
getent group docker >/dev/null || { echo "No 'docker' group (created by Docker Desktop integration)"; exit 1; }

echo "==> Installing Java 21 (Jenkins requires Java 21+)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q fontconfig openjdk-21-jre

echo "==> Adding the Jenkins LTS apt repository"
install -d -m 0755 /etc/apt/keyrings
wget -q -O /etc/apt/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
    > /etc/apt/sources.list.d/jenkins.list
apt-get update -q
apt-get install -y -q jenkins

echo "==> Listening on 127.0.0.1:8080 only (systemd override)"
install -d /etc/systemd/system/jenkins.service.d
cat > /etc/systemd/system/jenkins.service.d/override.conf <<'EOF'
[Service]
# Only this PC can open Jenkins. Never expose it to the network.
Environment="JENKINS_LISTEN_ADDRESS=127.0.0.1"
Environment="JENKINS_PORT=8080"
# Bind a plain IPv4 socket. Otherwise Java listens on [::ffff:127.0.0.1] (IPv6-mapped),
# which WSL's localhost relay does not forward, and Windows can't open Jenkins.
Environment="JAVA_OPTS=-Djava.awt.headless=true -Djava.net.preferIPv4Stack=true"
EOF

echo "==> Giving the jenkins user access to Docker"
# WARNING: docker group membership = root-equivalent access on this machine.
usermod -aG docker jenkins

systemctl daemon-reload
systemctl enable jenkins >/dev/null 2>&1
systemctl restart jenkins

echo "==> Waiting for Jenkins to answer"
for _ in $(seq 1 60); do
    curl -s -o /dev/null http://127.0.0.1:8080/login && break
    sleep 3
done

echo "==> Status"
java -version 2>&1 | head -1
echo "Jenkins $(dpkg-query -W -f='${Version}' jenkins): $(systemctl is-active jenkins)"
ss -tlnp | grep ':8080'
echo "jenkins groups: $(id -nG jenkins)"
sudo -u jenkins docker version --format 'jenkins -> Docker engine {{.Server.Version}}'
sudo -u jenkins docker compose version
echo "==> Done. Open http://localhost:8080 on Windows."
