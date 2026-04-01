#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SERVER_ENV_FILE="${ROOT_DIR}/dev/deploy/.env.server"

if [[ -f "${SERVER_ENV_FILE}" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${SERVER_ENV_FILE}"
  set +a
fi

BRANCH="${FORGE_DEPLOY_BRANCH:-main}"
ENV_FILE="${FORGE_DEPLOY_ENV_FILE:-${ROOT_DIR}/dev/deploy/.env.production}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}. Create it from dev/deploy/.env.production.example first."
  exit 1
fi

cd "${ROOT_DIR}"

if [[ -n "$(git status --short)" ]]; then
  echo "Working tree is dirty. Commit or clean it before deploying."
  exit 1
fi

git fetch origin "${BRANCH}"
git checkout "${BRANCH}"
git pull --ff-only origin "${BRANCH}"

docker compose -f docker-compose.prod.yml --env-file "${ENV_FILE}" up -d --build --remove-orphans
