#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FORGE_SERVER_ROOT="${FORGE_SERVER_ROOT:-/srv/forge}"
FORGE_SERVER_RELEASES_DIR="${FORGE_SERVER_RELEASES_DIR:-${FORGE_SERVER_ROOT}/releases}"
FORGE_SERVER_CURRENT_DIR="${FORGE_SERVER_CURRENT_DIR:-${FORGE_SERVER_ROOT}/current}"
FORGE_SERVER_CONFIG_DIR="${FORGE_SERVER_CONFIG_DIR:-${FORGE_SERVER_ROOT}/config}"
FORGE_SERVER_BACKUP_DIR="${FORGE_SERVER_BACKUP_DIR:-${FORGE_SERVER_ROOT}/backups}"
FORGE_SERVER_STATE_DIR="${FORGE_SERVER_STATE_DIR:-${FORGE_SERVER_ROOT}/state}"
FORGE_SERVER_BIN_DIR="${FORGE_SERVER_BIN_DIR:-${FORGE_SERVER_ROOT}/bin}"

mkdir -p \
  "${FORGE_SERVER_ROOT}" \
  "${FORGE_SERVER_RELEASES_DIR}" \
  "${FORGE_SERVER_CONFIG_DIR}" \
  "${FORGE_SERVER_BACKUP_DIR}" \
  "${FORGE_SERVER_STATE_DIR}" \
  "${FORGE_SERVER_BIN_DIR}"

install -m 0644 "${SCRIPT_DIR}/lib.sh" "${FORGE_SERVER_BIN_DIR}/lib.sh"
install -m 0755 "${SCRIPT_DIR}/current-stack.sh" "${FORGE_SERVER_BIN_DIR}/current-stack.sh"
install -m 0755 "${SCRIPT_DIR}/deploy-release.sh" "${FORGE_SERVER_BIN_DIR}/deploy-release.sh"
install -m 0755 "${SCRIPT_DIR}/rollback-release.sh" "${FORGE_SERVER_BIN_DIR}/rollback-release.sh"
install -m 0755 "${SCRIPT_DIR}/smoke-check.sh" "${FORGE_SERVER_BIN_DIR}/smoke-check.sh"

if [[ ! -f "${FORGE_SERVER_CONFIG_DIR}/.env.production" ]]; then
  cp "${SCRIPT_DIR}/.env.production.example" "${FORGE_SERVER_CONFIG_DIR}/.env.production"
fi

if [[ ! -f "${FORGE_SERVER_CONFIG_DIR}/.env.server" ]]; then
  cp "${SCRIPT_DIR}/.env.server.example" "${FORGE_SERVER_CONFIG_DIR}/.env.server"
fi

echo "Forge release directories prepared under ${FORGE_SERVER_ROOT}."
echo "Fill in ${FORGE_SERVER_CONFIG_DIR}/.env.server and ${FORGE_SERVER_CONFIG_DIR}/.env.production."
echo "Run: ${FORGE_SERVER_BIN_DIR}/deploy-release.sh <release-tag>"
