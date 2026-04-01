"""Simulation test service."""

from __future__ import annotations

import os
from typing import Any, Dict

from dev.backend.runtime import get_runtime


def _modal_configured() -> bool:
    return bool(
        str(os.getenv("MODAL_TOKEN_ID", "")).strip()
        and str(os.getenv("MODAL_TOKEN_SECRET", "")).strip()
    )


def _normalize_compute_override(compute: str | None) -> str | None:
    token = str(compute or "").strip().lower()
    if token:
        return token
    if _modal_configured():
        return "gpu/xsmall"
    return None


def _provider_name(compute_override: str | None, result: Dict[str, Any]) -> str:
    prefer = str(compute_override or "").split("/", 1)[0].strip().lower()
    if not prefer:
        compute_payload = result.get("compute")
        if isinstance(compute_payload, dict):
            prefer = str(compute_payload.get("prefer", "")).strip().lower()
    if prefer == "gpu" and _modal_configured():
        return "modal"
    return "camber"


class TestService:
    def list_tests(self) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            manifests = runtime.tool_manager.test_store.list_tests()
            return {"tests": [manifest.to_dict() for manifest in manifests]}

    def run_test(
        self,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(test_id).strip()
        if not token:
            raise ValueError("test_id is required.")
        runtime = get_runtime()
        resolved_compute = _normalize_compute_override(compute)

        with runtime.lock:
            if model_id:
                runtime.activate_model(model_id)
            builder = runtime.current_builder()
            model_source = getattr(builder, "model", runtime.active_model_id)
            result = runtime.tool_manager.compute_bridge.run_store_test(
                test_id=token,
                parameter_values=parameters if isinstance(parameters, dict) else {},
                model_source=model_source,
                compute_override=resolved_compute,
            )
            result["test_id"] = token
            provider = _provider_name(resolved_compute, result)
            result["provider"] = provider
            compute_payload = result.get("compute")
            if isinstance(compute_payload, dict):
                compute_payload["provider"] = provider
            else:
                result["compute"] = {"provider": provider}
            runtime.record_test_result(result)
            return result

    def run_custom_test(
        self,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]:
        source_code = str(code).strip()
        if not source_code:
            raise ValueError("code is required.")
        runtime = get_runtime()
        resolved_compute = _normalize_compute_override(compute)

        with runtime.lock:
            if model_id:
                runtime.activate_model(model_id)
            builder = runtime.current_builder()
            model_source = getattr(builder, "model", runtime.active_model_id)
            result = runtime.tool_manager.compute_bridge.run_custom_test(
                name=str(name).strip() or "Custom Test",
                code=source_code,
                parameter_values=parameters if isinstance(parameters, dict) else {},
                model_source=model_source,
                model_data=str(model_data).strip() or "bbox",
                compute_override=resolved_compute,
            )
            provider = _provider_name(resolved_compute, result)
            result["provider"] = provider
            compute_payload = result.get("compute")
            if isinstance(compute_payload, dict):
                compute_payload["provider"] = provider
            else:
                result["compute"] = {"provider": provider}
            runtime.record_test_result(result)
            return result

    def list_results(self, limit: int = 50) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            cap = max(1, min(200, int(limit)))
            rows = list(reversed(runtime.test_results))[:cap]
            return {"results": rows}

