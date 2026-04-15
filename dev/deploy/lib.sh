#!/usr/bin/env bash

forge_log() {
  echo "[forge-release] $*"
}

forge_fail() {
  echo "[forge-release] ERROR: $*" >&2
  exit 1
}

forge_require_command() {
  local command_name="$1"
  command -v "${command_name}" >/dev/null 2>&1 || forge_fail "Missing command: ${command_name}"
}

forge_is_truthy() {
  local raw="${1:-}"
  case "$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]')" in
    1|true|yes|on)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

forge_resolve_paths() {
  FORGE_SERVER_ROOT="${FORGE_SERVER_ROOT:-/srv/forge}"
  FORGE_SERVER_RELEASES_DIR="${FORGE_SERVER_RELEASES_DIR:-${FORGE_SERVER_ROOT}/releases}"
  FORGE_SERVER_CURRENT_DIR="${FORGE_SERVER_CURRENT_DIR:-${FORGE_SERVER_ROOT}/current}"
  FORGE_SERVER_CONFIG_DIR="${FORGE_SERVER_CONFIG_DIR:-${FORGE_SERVER_ROOT}/config}"
  FORGE_SERVER_BACKUP_DIR="${FORGE_SERVER_BACKUP_DIR:-${FORGE_SERVER_ROOT}/backups}"
  FORGE_SERVER_STATE_DIR="${FORGE_SERVER_STATE_DIR:-${FORGE_SERVER_ROOT}/state}"
  FORGE_SERVER_BIN_DIR="${FORGE_SERVER_BIN_DIR:-${FORGE_SERVER_ROOT}/bin}"
  FORGE_SERVER_ENV_FILE="${FORGE_SERVER_ENV_FILE:-${FORGE_SERVER_CONFIG_DIR}/.env.server}"
  FORGE_PRODUCTION_ENV_FILE="${FORGE_PRODUCTION_ENV_FILE:-${FORGE_SERVER_CONFIG_DIR}/.env.production}"
}

forge_load_server_env() {
  forge_resolve_paths
  if [[ -f "${FORGE_SERVER_ENV_FILE}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${FORGE_SERVER_ENV_FILE}"
    set +a
  fi
  forge_resolve_paths
}

forge_ensure_server_layout() {
  mkdir -p \
    "${FORGE_SERVER_ROOT}" \
    "${FORGE_SERVER_RELEASES_DIR}" \
    "${FORGE_SERVER_CONFIG_DIR}" \
    "${FORGE_SERVER_BACKUP_DIR}" \
    "${FORGE_SERVER_STATE_DIR}" \
    "${FORGE_SERVER_BIN_DIR}"
}

forge_release_dir() {
  local release_tag="$1"
  printf '%s/%s' "${FORGE_SERVER_RELEASES_DIR}" "${release_tag}"
}

forge_release_bundle_name() {
  local release_tag="$1"
  printf 'forge-release-%s.tar.gz' "${release_tag}"
}

forge_manifest_path() {
  local release_root="$1"
  printf '%s/dev/deploy/release-manifest.env' "${release_root}"
}

forge_release_asset_api_url() {
  local release_tag="$1"
  local bundle_name
  local release_json

  [[ -n "${FORGE_GITHUB_REPOSITORY:-}" ]] || forge_fail "Set FORGE_GITHUB_REPOSITORY in ${FORGE_SERVER_ENV_FILE}."
  [[ -n "${FORGE_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}" ]] || forge_fail "Set FORGE_GITHUB_TOKEN or GITHUB_TOKEN for release downloads."

  bundle_name="$(forge_release_bundle_name "${release_tag}")"
  release_json="$(
    curl -fsSL \
      -H "Authorization: Bearer ${FORGE_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}" \
      -H "Accept: application/vnd.github+json" \
      "https://api.github.com/repos/${FORGE_GITHUB_REPOSITORY}/releases/tags/${release_tag}"
  )"

  RELEASE_JSON="${release_json}" python3 - "${bundle_name}" <<'PY'
import json
import os
import sys

bundle_name = sys.argv[1]
payload = json.loads(os.environ["RELEASE_JSON"])
for asset in payload.get("assets", []):
    if asset.get("name") == bundle_name:
        print(asset["url"])
        raise SystemExit(0)
raise SystemExit(f"Release asset {bundle_name!r} not found.")
PY
}

forge_download_release_bundle() {
  local release_tag="$1"
  local destination="$2"
  local asset_api_url

  asset_api_url="$(forge_release_asset_api_url "${release_tag}")"
  curl -fsSL \
    -H "Authorization: Bearer ${FORGE_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}" \
    -H "Accept: application/octet-stream" \
    "${asset_api_url}" \
    -o "${destination}"
}

forge_install_release_bundle() {
  local release_tag="$1"
  local archive_path="$2"
  local release_root
  local temporary_root

  release_root="$(forge_release_dir "${release_tag}")"
  if [[ -f "$(forge_manifest_path "${release_root}")" ]]; then
    printf '%s\n' "${release_root}"
    return 0
  fi

  temporary_root="${FORGE_SERVER_RELEASES_DIR}/.${release_tag}.tmp.$$"
  rm -rf "${temporary_root}"
  mkdir -p "${temporary_root}"
  tar -xzf "${archive_path}" -C "${temporary_root}"

  [[ -f "${temporary_root}/docker-compose.prod.yml" ]] || forge_fail "Release bundle missing docker-compose.prod.yml."
  [[ -f "$(forge_manifest_path "${temporary_root}")" ]] || forge_fail "Release bundle missing dev/deploy/release-manifest.env."

  mv "${temporary_root}" "${release_root}"
  printf '%s\n' "${release_root}"
}

forge_registry_login() {
  local registry="${FORGE_CONTAINER_REGISTRY:-ghcr.io}"
  local username="${FORGE_GHCR_USERNAME:-${FORGE_GITHUB_USERNAME:-}}"
  local token="${FORGE_GHCR_TOKEN:-${FORGE_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}}"

  [[ -n "${username}" ]] || forge_fail "Set FORGE_GHCR_USERNAME or FORGE_GITHUB_USERNAME for ${registry}."
  [[ -n "${token}" ]] || forge_fail "Set FORGE_GHCR_TOKEN or FORGE_GITHUB_TOKEN for ${registry}."

  printf '%s' "${token}" | docker login "${registry}" -u "${username}" --password-stdin >/dev/null
}

forge_create_compose_env_file() {
  local release_root="$1"
  local env_file
  local manifest_file

  forge_resolve_paths
  [[ -f "${FORGE_PRODUCTION_ENV_FILE}" ]] || forge_fail "Missing ${FORGE_PRODUCTION_ENV_FILE}. Create it from dev/deploy/.env.production.example first."

  manifest_file="$(forge_manifest_path "${release_root}")"
  [[ -f "${manifest_file}" ]] || forge_fail "Missing release manifest: ${manifest_file}"

  env_file="$(mktemp "${FORGE_SERVER_STATE_DIR}/compose-env.XXXXXX")"
  cat "${FORGE_PRODUCTION_ENV_FILE}" >"${env_file}"
  printf '\n' >>"${env_file}"
  cat "${manifest_file}" >>"${env_file}"
  printf '%s\n' "${env_file}"
}

forge_compose() {
  local release_root="$1"
  shift
  local env_file
  local compose_args

  env_file="$(forge_create_compose_env_file "${release_root}")"
  (
    trap 'rm -f "${env_file}"' EXIT
    compose_args=()
    if forge_is_truthy "${FORGE_ENABLE_OBSERVABILITY_STACK:-1}"; then
      compose_args+=(--profile observability)
    fi
    docker compose \
      --project-name "${FORGE_COMPOSE_PROJECT_NAME:-forge-beta}" \
      --env-file "${env_file}" \
      "${compose_args[@]}" \
      -f "${release_root}/docker-compose.prod.yml" \
      "$@"
  )
}

forge_release_http_origin() {
  local release_root="$1"
  local env_file

  env_file="$(forge_create_compose_env_file "${release_root}")"
  python3 - "${env_file}" <<'PY'
from pathlib import Path
import sys

env_path = Path(sys.argv[1])
values: dict[str, str] = {}
for raw_line in env_path.read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    values[key] = value

origin = values.get("WEB_BASE_URL") or f"https://{values.get('FORGE_DOMAIN', 'forgefora.com')}"
print(origin.rstrip("/"))
PY
  rm -f "${env_file}"
}

forge_state_file() {
  local file_name="$1"
  printf '%s/%s' "${FORGE_SERVER_STATE_DIR}" "${file_name}"
}

forge_read_state() {
  local file_name="$1"
  local state_path

  state_path="$(forge_state_file "${file_name}")"
  if [[ -f "${state_path}" ]]; then
    tr -d '\r' <"${state_path}"
  fi
}

forge_write_state() {
  local file_name="$1"
  local value="$2"
  local state_path

  state_path="$(forge_state_file "${file_name}")"
  printf '%s\n' "${value}" >"${state_path}"
}

forge_point_current_release() {
  local release_root="$1"

  ln -sfn "${release_root}" "${FORGE_SERVER_CURRENT_DIR}"
}

forge_default_rollback_target() {
  local current_release
  local last_known_good
  local previous_good

  current_release="$(forge_read_state current-release.txt)"
  last_known_good="$(forge_read_state last-known-good-release.txt)"
  previous_good="$(forge_read_state previous-good-release.txt)"

  if [[ -n "${current_release}" && -n "${last_known_good}" && "${current_release}" != "${last_known_good}" ]]; then
    printf '%s\n' "${last_known_good}"
    return 0
  fi

  if [[ -n "${previous_good}" ]]; then
    printf '%s\n' "${previous_good}"
    return 0
  fi

  if [[ -n "${last_known_good}" ]]; then
    printf '%s\n' "${last_known_good}"
    return 0
  fi

  return 1
}
