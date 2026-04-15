#!/usr/bin/env bash
set -euo pipefail

FORGE_DOMAIN="${FORGE_DOMAIN:-forgefora.com}"
FORGE_SERVER_ROOT="${FORGE_SERVER_ROOT:-/srv/forge}"
FORGE_SERVER_RELEASES_DIR="${FORGE_SERVER_RELEASES_DIR:-/srv/forge/releases}"
FORGE_SERVER_CONFIG_DIR="${FORGE_SERVER_CONFIG_DIR:-/srv/forge/config}"
FORGE_SERVER_BACKUP_DIR="${FORGE_SERVER_BACKUP_DIR:-/srv/forge/backups}"
FORGE_SERVER_STATE_DIR="${FORGE_SERVER_STATE_DIR:-/srv/forge/state}"
FORGE_SERVER_BIN_DIR="${FORGE_SERVER_BIN_DIR:-/srv/forge/bin}"

fail() {
  echo "[forge-phase5] FAIL: $*" >&2
  exit 1
}

check_command() {
  local command_name="$1"
  command -v "${command_name}" >/dev/null 2>&1 || fail "Missing command: ${command_name}"
  echo "[forge-phase5] OK: command ${command_name}"
}

check_service() {
  local service_name="$1"
  systemctl is-active --quiet "${service_name}" || fail "Service not active: ${service_name}"
  echo "[forge-phase5] OK: service ${service_name}"
}

check_service_inactive() {
  local service_name="$1"
  if systemctl is-active --quiet "${service_name}"; then
    fail "Service should be inactive: ${service_name}"
  fi
  echo "[forge-phase5] OK: service ${service_name} is inactive"
}

. /etc/os-release

if [[ "${ID:-}" != "ubuntu" || "${VERSION_ID:-}" != "24.04" ]]; then
  fail "Expected Ubuntu 24.04, got ${PRETTY_NAME:-unknown}"
fi
echo "[forge-phase5] OK: ${PRETTY_NAME:-Ubuntu 24.04}"

check_command docker
docker compose version >/dev/null 2>&1 || fail "docker compose plugin is unavailable"
echo "[forge-phase5] OK: docker compose plugin"
check_command caddy
check_command ufw

check_service docker
check_service_inactive caddy

if systemctl list-unit-files | grep -q "^ssh.service"; then
  check_service ssh
elif systemctl list-unit-files | grep -q "^sshd.service"; then
  check_service sshd
else
  fail "Could not find an SSH service unit"
fi

for required_dir in "${FORGE_SERVER_ROOT}" "${FORGE_SERVER_RELEASES_DIR}" "${FORGE_SERVER_CONFIG_DIR}" "${FORGE_SERVER_BACKUP_DIR}" "${FORGE_SERVER_STATE_DIR}" "${FORGE_SERVER_BIN_DIR}"; do
  [[ -d "${required_dir}" ]] || fail "Missing directory: ${required_dir}"
  echo "[forge-phase5] OK: directory ${required_dir}"
done

UFW_STATUS="$(ufw status)"
for required_port in 22 80 443; do
  grep -q "${required_port}/tcp" <<<"${UFW_STATUS}" || fail "UFW missing ${required_port}/tcp rule"
  echo "[forge-phase5] OK: firewall port ${required_port}/tcp"
done

for volume_name in caddy_data caddy_config forge_user_data forge_engine_home; do
  docker volume inspect "${volume_name}" >/dev/null 2>&1 || fail "Missing Docker volume: ${volume_name}"
  echo "[forge-phase5] OK: Docker volume ${volume_name}"
done

getent hosts "${FORGE_DOMAIN}" >/dev/null 2>&1 || fail "DNS does not resolve for ${FORGE_DOMAIN}"
echo "[forge-phase5] OK: DNS resolves for ${FORGE_DOMAIN}"

echo "[forge-phase5] Verification passed."
