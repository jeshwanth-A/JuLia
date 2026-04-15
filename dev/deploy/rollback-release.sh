#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=dev/deploy/lib.sh
source "${SCRIPT_DIR}/lib.sh"

usage() {
  cat <<'EOF'
usage: rollback-release.sh [--skip-smoke-checks] [release-tag]

Rollback to the last known good Forge release, or to an explicit release tag.
EOF
}

release_tag=""
skip_smoke_checks=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-smoke-checks)
      skip_smoke_checks=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      break
      ;;
    -*)
      forge_fail "Unknown option: $1"
      ;;
    *)
      if [[ -n "${release_tag}" ]]; then
        forge_fail "Unexpected argument: $1"
      fi
      release_tag="$1"
      shift
      ;;
  esac
done

forge_load_server_env
forge_ensure_server_layout
forge_require_command curl
forge_require_command docker
forge_require_command python3
forge_require_command tar

if [[ -z "${release_tag}" ]]; then
  release_tag="$(forge_default_rollback_target)" || forge_fail "No rollback target is recorded yet."
fi

current_good_release="$(forge_read_state last-known-good-release.txt)"
bundle_archive="$(mktemp "${FORGE_SERVER_STATE_DIR}/rollback-bundle.${release_tag}.XXXXXX.tar.gz")"
trap 'rm -f "${bundle_archive}"' EXIT

forge_log "Logging into ${FORGE_CONTAINER_REGISTRY:-ghcr.io}."
forge_registry_login

forge_log "Ensuring release bundle for rollback target ${release_tag}."
forge_download_release_bundle "${release_tag}" "${bundle_archive}"
release_root="$(forge_install_release_bundle "${release_tag}" "${bundle_archive}")"

forge_log "Rolling back to ${release_tag}."
forge_point_current_release "${release_root}"
forge_write_state current-release.txt "${release_tag}"
forge_compose "${release_root}" pull
forge_compose "${release_root}" up -d --remove-orphans

if [[ "${skip_smoke_checks}" -eq 0 ]]; then
  forge_log "Running post-rollback smoke checks for ${release_tag}."
  "${SCRIPT_DIR}/smoke-check.sh" --release-root "${release_root}"
fi

if [[ -n "${current_good_release}" && "${current_good_release}" != "${release_tag}" ]]; then
  forge_write_state previous-good-release.txt "${current_good_release}"
fi
forge_write_state last-known-good-release.txt "${release_tag}"

forge_log "Rollback to ${release_tag} completed."
