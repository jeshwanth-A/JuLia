#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "bootstrap_host.sh must run as root." >&2
  exit 1
fi

. /etc/os-release

if [[ "${ID:-}" != "ubuntu" || "${VERSION_ID:-}" != "24.04" ]]; then
  echo "Expected Ubuntu 24.04, got ${PRETTY_NAME:-unknown}." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

FORGE_SERVER_ROOT="${FORGE_SERVER_ROOT:-/srv/forge}"
FORGE_SERVER_RELEASES_DIR="${FORGE_SERVER_RELEASES_DIR:-/srv/forge/releases}"
FORGE_SERVER_CONFIG_DIR="${FORGE_SERVER_CONFIG_DIR:-/srv/forge/config}"
FORGE_SERVER_BACKUP_DIR="${FORGE_SERVER_BACKUP_DIR:-/srv/forge/backups}"
FORGE_SERVER_STATE_DIR="${FORGE_SERVER_STATE_DIR:-/srv/forge/state}"
FORGE_SERVER_BIN_DIR="${FORGE_SERVER_BIN_DIR:-/srv/forge/bin}"

echo "[forge-phase5] Installing base packages..."
apt-get update
apt-get install -y ca-certificates curl gnupg ufw debian-keyring debian-archive-keyring apt-transport-https

install -m 0755 -d /etc/apt/keyrings

if [[ ! -f /etc/apt/keyrings/docker.gpg ]]; then
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
fi

cat > /etc/apt/sources.list.d/docker.list <<EOF
deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME} stable
EOF

if [[ ! -f /usr/share/keyrings/caddy-stable-archive-keyring.gpg ]]; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  chmod a+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg
fi

cat > /etc/apt/sources.list.d/caddy-stable.list <<EOF
deb [signed-by=/usr/share/keyrings/caddy-stable-archive-keyring.gpg] https://dl.cloudsmith.io/public/caddy/stable/deb/ubuntu any-version main
EOF

echo "[forge-phase5] Installing Docker Engine, Docker Compose plugin, and Caddy..."
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin caddy

systemctl enable --now docker
# The production stack runs Caddy inside Docker. Keep the host-level service
# disabled so it does not occupy ports 80/443 or serve the default splash page.
systemctl disable --now caddy || true

echo "[forge-phase5] Creating operator directories..."
install -d -m 0755 "${FORGE_SERVER_ROOT}"
install -d -m 0755 "${FORGE_SERVER_RELEASES_DIR}"
install -d -m 0755 "${FORGE_SERVER_CONFIG_DIR}"
install -d -m 0755 "${FORGE_SERVER_BACKUP_DIR}"
install -d -m 0755 "${FORGE_SERVER_STATE_DIR}"
install -d -m 0755 "${FORGE_SERVER_BIN_DIR}"

echo "[forge-phase5] Creating persistent Docker volumes..."
docker volume create caddy_data >/dev/null
docker volume create caddy_config >/dev/null
docker volume create forge_user_data >/dev/null
docker volume create forge_engine_home >/dev/null

echo "[forge-phase5] Applying host firewall rules..."
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

cat <<EOF

[forge-phase5] Host bootstrap complete.

Next steps:
1. Copy dev/deploy/ to the host and run bootstrap-server.sh to install the release scripts.
2. Fill in ${FORGE_SERVER_CONFIG_DIR}/.env.server and ${FORGE_SERVER_CONFIG_DIR}/.env.production.
3. Point forgefora.com at this host in Spaceship DNS.
4. Run verify_host.sh after DNS propagates.

EOF
