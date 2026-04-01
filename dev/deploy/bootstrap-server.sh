#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 ]]; then
  echo "usage: $0 [git@github.com:owner/repo.git]"
  exit 64
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SERVER_ENV_FILE="${ROOT_DIR}/dev/deploy/.env.server"

if [[ -f "${SERVER_ENV_FILE}" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${SERVER_ENV_FILE}"
  set +a
fi

REPO_URL="${1:-${FORGE_GITHUB_REMOTE_URL:-}}"
APP_DIR="${FORGE_SERVER_APP_DIR:-/srv/forge}"
BRANCH="${FORGE_DEPLOY_BRANCH:-main}"

if [[ -z "${REPO_URL}" ]]; then
  echo "Set FORGE_GITHUB_REMOTE_URL or pass the private GitHub SSH URL as the first argument."
  exit 64
fi

if [[ -e "${APP_DIR}" ]]; then
  echo "${APP_DIR} already exists. Refusing to overwrite an existing checkout."
  exit 1
fi

git clone --branch "${BRANCH}" "${REPO_URL}" "${APP_DIR}"

if [[ ! -f "${APP_DIR}/dev/deploy/.env.production" ]]; then
  cp "${APP_DIR}/dev/deploy/.env.production.example" "${APP_DIR}/dev/deploy/.env.production"
fi

echo "Repository cloned to ${APP_DIR}."
echo "Fill in ${APP_DIR}/dev/deploy/.env.production before the first deploy."
echo "Run: bash ${APP_DIR}/dev/deploy/deploy-main.sh"
