from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
COMPUTE_ROUTER_PATH = ROOT / "dev" / "backend" / "routers" / "compute.py"
COMPUTE_SERVICE_PATH = ROOT / "dev" / "backend" / "services" / "compute_service.py"
WS_PATH = ROOT / "dev" / "backend" / "ws" / "agent_ws.py"
API_TS_PATH = ROOT / "dev" / "frontend" / "src" / "lib" / "api.ts"
GENERATED_CONTRACTS_PATH = ROOT / "dev" / "frontend" / "src" / "lib" / "generated" / "contracts.ts"


def test_compute_router_exposes_queue_control_endpoints() -> None:
    text = COMPUTE_ROUTER_PATH.read_text(encoding="utf-8")
    assert '"/jobs/history"' in text
    assert '"/jobs/{job_id}/cancel"' in text
    assert '"/jobs/{job_id}/retry"' in text
    assert '"/jobs/{job_id}/pause"' in text
    assert '"/jobs/{job_id}/resume"' in text
    assert '"/jobs/{job_id}/checkpoints"' in text
    assert '"/simulations/jobs"' in text


def test_compute_service_tracks_retry_and_cancellation_state() -> None:
    text = COMPUTE_SERVICE_PATH.read_text(encoding="utf-8")
    assert "max_attempts" in text
    assert "retry_backoff_seconds" in text
    assert "cancel_requested" in text
    assert "pause_requested" in text
    assert "checkpoint_id" in text
    assert "compute_jobs.json" in text
    assert "status=\"retrying\"" in text
    assert "create_job_checkpoint" in text
    assert "submit_simulation_job" in text


def test_ws_protocol_versioning_contract_exists() -> None:
    text = WS_PATH.read_text(encoding="utf-8")
    assert "SUPPORTED_PROTOCOL_VERSIONS" in text
    assert "DEFAULT_PROTOCOL_VERSION" in text
    assert '"protocol": protocol' in text


def test_generated_contracts_are_used_by_web_client() -> None:
    contracts_text = GENERATED_CONTRACTS_PATH.read_text(encoding="utf-8")
    api_text = API_TS_PATH.read_text(encoding="utf-8")
    assert "API_PROTOCOL_VERSION" in contracts_text
    assert "ApiErrorEnvelope" in contracts_text
    assert "API_PROTOCOL_VERSION" in api_text
    assert "ApiErrorEnvelope" in api_text

