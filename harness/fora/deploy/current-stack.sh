#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=dev/deploy/lib.sh
source "${SCRIPT_DIR}/lib.sh"

forge_load_server_env
forge_ensure_server_layout
forge_require_command docker

if [[ ! -L "${FORGE_SERVER_CURRENT_DIR}" && ! -d "${FORGE_SERVER_CURRENT_DIR}" ]]; then
  forge_fail "No current release is installed yet."
fi

release_root="$(cd "${FORGE_SERVER_CURRENT_DIR}" && pwd)"
forge_compose "${release_root}" "$@"
