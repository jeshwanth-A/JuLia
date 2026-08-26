#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=dev/deploy/lib.sh
source "${SCRIPT_DIR}/lib.sh"

usage() {
  cat <<'EOF'
usage: deploy-release.sh [--skip-smoke-checks] [--rollback-on-failure] <release-tag>

Deploy an immutable Forge release bundle and its pinned container images.
EOF
}

release_tag=""
rollback_on_failure=0
skip_smoke_checks=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-smoke-checks)
      skip_smoke_checks=1
      shift
      ;;
    --rollback-on-failure)
      rollback_on_failure=1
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

if [[ -z "${release_tag}" ]]; then
  release_tag="${FORGE_RELEASE_TAG:-}"
fi

[[ -n "${release_tag}" ]] || {
  usage
  exit 64
}

forge_load_server_env
forge_ensure_server_layout
forge_require_command curl
forge_require_command docker
forge_require_command python3
forge_require_command tar

previous_good_release="$(forge_read_state last-known-good-release.txt)"
bundle_archive="$(mktemp "${FORGE_SERVER_STATE_DIR}/release-bundle.${release_tag}.XXXXXX.tar.gz")"
trap 'rm -f "${bundle_archive}"' EXIT

forge_log "Logging into ${FORGE_CONTAINER_REGISTRY:-ghcr.io}."
forge_registry_login

forge_log "Downloading release bundle for ${release_tag}."
forge_download_release_bundle "${release_tag}" "${bundle_archive}"
release_root="$(forge_install_release_bundle "${release_tag}" "${bundle_archive}")"

forge_log "Promoting release ${release_tag} from ${release_root}."
forge_point_current_release "${release_root}"
forge_write_state current-release.txt "${release_tag}"
forge_compose "${release_root}" pull
forge_compose "${release_root}" up -d --remove-orphans

if [[ "${skip_smoke_checks}" -eq 0 ]]; then
  forge_log "Running post-deploy smoke checks for ${release_tag}."
  if ! "${SCRIPT_DIR}/smoke-check.sh" --release-root "${release_root}"; then
    forge_log "Smoke checks failed for ${release_tag}."
    if [[ "${rollback_on_failure}" -eq 1 && -n "${previous_good_release}" ]]; then
      forge_log "Rolling back automatically to ${previous_good_release}."
      "${SCRIPT_DIR}/rollback-release.sh" "${previous_good_release}"
    fi
    exit 1
  fi
fi

if [[ -n "${previous_good_release}" && "${previous_good_release}" != "${release_tag}" ]]; then
  forge_write_state previous-good-release.txt "${previous_good_release}"
fi
forge_write_state last-known-good-release.txt "${release_tag}"

forge_log "Release ${release_tag} is live."
