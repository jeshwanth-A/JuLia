from __future__ import annotations

from harness.fora.backend.main import app


def test_phase6_openapi_includes_frozen_agent_and_connector_routes() -> None:
    paths = app.openapi()["paths"]

    expected = {
        "/api/agent/context",
        "/api/agent/health",
        "/api/agent/lifecycle/{action}",
        "/api/agent/respond",
        "/api/agent/tool-call",
        "/api/agent/tools",
        "/api/connectors/external/invoke",
        "/api/connectors/external/manifest",
    }

    assert expected.issubset(paths.keys())
