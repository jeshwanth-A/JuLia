#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "usage: $0 <release-tag> <release-manifest.env> <output-tar.gz>" >&2
  exit 64
fi

RELEASE_TAG="$1"
MANIFEST_FILE="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
OUTPUT_TARBALL="$(cd "$(dirname "$3")" && pwd)/$(basename "$3")"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
STAGING_DIR="$(mktemp -d)"
INCLUDE_PATHS=(
  "README.md"
  "docker-compose.prod.yml"
  "Caddyfile"
  "dev/deploy/README.md"
  "dev/deploy/.env.production.example"
  "dev/deploy/.env.server.example"
  "dev/deploy/bootstrap-server.sh"
  "dev/deploy/current-stack.sh"
  "dev/deploy/deploy-main.sh"
  "dev/deploy/deploy-release.sh"
  "dev/deploy/lib.sh"
  "dev/deploy/package-release.sh"
  "dev/deploy/release-workflow.md"
  "dev/deploy/rollback-release.sh"
  "dev/deploy/smoke-check.sh"
  "dev/deploy/phase5/README.md"
  "dev/deploy/phase5/bootstrap_host.sh"
  "dev/deploy/phase5/verify_host.sh"
  "dev/deploy/phase7/README.md"
)

cleanup() {
  rm -rf "${STAGING_DIR}"
}
trap cleanup EXIT

[[ -f "${MANIFEST_FILE}" ]] || {
  echo "Missing manifest file: ${MANIFEST_FILE}" >&2
  exit 1
}

grep -q '^FORGE_WEB_IMAGE=' "${MANIFEST_FILE}" || {
  echo "Manifest must define FORGE_WEB_IMAGE." >&2
  exit 1
}
grep -q '^FORGE_API_IMAGE=' "${MANIFEST_FILE}" || {
  echo "Manifest must define FORGE_API_IMAGE." >&2
  exit 1
}
grep -q '^FORGE_ENGINE_IMAGE=' "${MANIFEST_FILE}" || {
  echo "Manifest must define FORGE_ENGINE_IMAGE." >&2
  exit 1
}

mkdir -p "${STAGING_DIR}/dev/deploy"
tar -cf - -C "${ROOT_DIR}" "${INCLUDE_PATHS[@]}" | tar -xf - -C "${STAGING_DIR}"
cp "${MANIFEST_FILE}" "${STAGING_DIR}/dev/deploy/release-manifest.env"
printf '%s\n' "${RELEASE_TAG}" >"${STAGING_DIR}/dev/deploy/RELEASE_TAG"

tar -czf "${OUTPUT_TARBALL}" -C "${STAGING_DIR}" .
