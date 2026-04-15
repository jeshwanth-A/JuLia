#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=dev/deploy/lib.sh
source "${SCRIPT_DIR}/lib.sh"

usage() {
  cat <<'EOF'
usage: smoke-check.sh [--release-root /srv/forge/releases/<tag>] [--release-tag <tag>]

Validate the running Forge release with container health and public endpoint probes.
EOF
}

release_root=""
release_tag=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --release-root)
      [[ $# -ge 2 ]] || forge_fail "--release-root requires a value."
      release_root="$2"
      shift 2
      ;;
    --release-tag)
      [[ $# -ge 2 ]] || forge_fail "--release-tag requires a value."
      release_tag="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      break
      ;;
    *)
      forge_fail "Unknown argument: $1"
      ;;
  esac
done

forge_load_server_env
forge_ensure_server_layout
forge_require_command curl
forge_require_command docker
forge_require_command python3

if [[ -z "${release_root}" ]]; then
  if [[ -n "${release_tag}" ]]; then
    release_root="$(forge_release_dir "${release_tag}")"
  elif [[ -L "${FORGE_SERVER_CURRENT_DIR}" || -d "${FORGE_SERVER_CURRENT_DIR}" ]]; then
    release_root="$(cd "${FORGE_SERVER_CURRENT_DIR}" && pwd)"
  else
    forge_fail "No current release is available. Pass --release-root or --release-tag."
  fi
fi

[[ -f "${release_root}/docker-compose.prod.yml" ]] || forge_fail "Release root is missing docker-compose.prod.yml: ${release_root}"

assert_service_health() {
  local service_name="$1"
  local container_id
  local status

  container_id="$(forge_compose "${release_root}" ps -q "${service_name}" | head -n 1)"
  [[ -n "${container_id}" ]] || forge_fail "Service ${service_name} is not running."

  status="$(
    docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${container_id}"
  )"

  case "${status}" in
    healthy|running)
      forge_log "Service ${service_name} is ${status}."
      ;;
    *)
      forge_fail "Service ${service_name} is ${status}."
      ;;
  esac
}

assert_json_status() {
  local url="$1"
  local expected_key="$2"
  local expected_value="$3"
  local body

  body="$(curl -fsSL "${url}")"
  BODY_JSON="${body}" python3 - "${expected_key}" "${expected_value}" <<'PY'
import json
import os
import sys

key = sys.argv[1]
expected = sys.argv[2]
payload = json.loads(os.environ["BODY_JSON"])
value = str(payload.get(key))
if value != expected:
    raise SystemExit(f"Expected {key}={expected!r}, got {value!r}")
PY
  forge_log "HTTP check passed: ${url}"
}

assert_http_ok() {
  local url="$1"
  local status_code

  status_code="$(curl -fsS -o /dev/null -w '%{http_code}' "${url}")"
  [[ "${status_code}" =~ ^[23] ]] || forge_fail "Unexpected HTTP status ${status_code} for ${url}"
  forge_log "HTTP status ${status_code}: ${url}"
}

assert_api_metrics() {
  local container_id

  container_id="$(forge_compose "${release_root}" ps -q api | head -n 1)"
  [[ -n "${container_id}" ]] || forge_fail "API service is not running."

  docker exec "${container_id}" python - <<'PY'
import urllib.request

payload = urllib.request.urlopen("http://127.0.0.1:8000/metrics", timeout=3).read().decode("utf-8")
required = (
    "forge_api_requests_total",
    "forge_api_request_duration_seconds_bucket",
    "forge_dependency_health",
)
missing = [name for name in required if name not in payload]
if missing:
    raise SystemExit(f"Missing metrics: {', '.join(missing)}")
PY
  forge_log "Metrics endpoint passed."
}

origin="$(forge_release_http_origin "${release_root}")"

assert_service_health api
assert_service_health web
assert_service_health engine
assert_service_health caddy

assert_json_status "${origin}/health" status ok
assert_json_status "${origin}/api/health" status ok
assert_json_status "${origin}/ready" status ok
assert_json_status "${origin}/opencode/global/health" healthy True
assert_http_ok "${origin}/"
assert_api_metrics

if forge_is_truthy "${FORGE_ENABLE_OBSERVABILITY_STACK:-1}"; then
  assert_service_health prometheus
  assert_service_health loki
  assert_service_health promtail
  assert_service_health alertmanager
  assert_service_health grafana
  assert_http_ok "http://127.0.0.1:${OBSERVABILITY_GRAFANA_PORT:-3001}/api/health"
fi

forge_log "Smoke checks passed for ${origin}."
