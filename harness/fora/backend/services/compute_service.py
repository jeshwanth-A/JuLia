"""Compute orchestration for GPU routing, queued jobs, and retries."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from threading import RLock
import time
from typing import Any, Dict, List
import uuid

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.test_service import TestService
from system import ProvenanceMetadata
from system.kernel.custom_code_execution_policy import require_custom_code_execution
from system.kernel.utils import retry, safe_json_load_file


_JOB_LOCK = RLock()
_JOBS: Dict[str, Dict[str, Any]] = {}
_JOB_ORDER: List[str] = []
_JOB_HISTORY: List[Dict[str, Any]] = []
_JOB_STATE_LOADED = False
_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=4)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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


def _provider_name(compute_override: str | None) -> str:
    prefer = str(compute_override or "").split("/", 1)[0].strip().lower()
    if prefer == "gpu" and _modal_configured():
        return "modal"
    return "camber"


def _result_job_state(result: Dict[str, Any]) -> str:
    status = str(result.get("status", "")).strip().lower()
    if status in {"error", "failed"}:
        return "failed"
    return "completed"


def _job_max_attempts() -> int:
    raw = str(os.getenv("JULIA_COMPUTE_MAX_ATTEMPTS", "3")).strip()
    try:
        return max(1, min(8, int(raw)))
    except (TypeError, ValueError):
        return 3


def _job_backoff_seconds() -> float:
    raw = str(os.getenv("JULIA_COMPUTE_RETRY_BACKOFF_SECONDS", "1.0")).strip()
    try:
        return max(0.1, min(30.0, float(raw)))
    except (TypeError, ValueError):
        return 1.0


def _job_store_path() -> Path:
    runtime = get_runtime()
    return runtime.workspace_root / "compute_jobs.json"


def _normalize_owner_user_id(user_id: str | None) -> str:
    token = str(user_id or "").strip()
    if not token:
        raise ValueError("user_id is required.")
    return token


def _job_owner_user_id(payload: Dict[str, Any]) -> str:
    return str(payload.get("owner_user_id", "")).strip()


def _public_job_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    public_payload = deepcopy(payload)
    public_payload.pop("owner_user_id", None)
    return public_payload


def _persist_state_locked() -> None:
    path = _job_store_path()
    payload = {
        "jobs": _JOBS,
        "order": _JOB_ORDER,
        "history": _JOB_HISTORY,
    }

    def _write() -> None:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    retry(_write, attempts=3, backoff_seconds=0.05, retry_on=(OSError,))


def _load_state_locked() -> None:
    global _JOB_STATE_LOADED
    if _JOB_STATE_LOADED:
        return
    _JOB_STATE_LOADED = True
    path = _job_store_path()
    if not path.exists():
        return
    raw = safe_json_load_file(path, {}, expected_type=dict)
    if not raw:
        return

    jobs = raw.get("jobs")
    order = raw.get("order")
    history = raw.get("history")

    if isinstance(jobs, dict):
        _JOBS.update(
            {
                str(job_id): dict(payload)
                for job_id, payload in jobs.items()
                if isinstance(payload, dict)
            }
        )
    if isinstance(order, list):
        _JOB_ORDER.extend([str(item) for item in order if str(item).strip() in _JOBS])
    if isinstance(history, list):
        for item in history:
            if isinstance(item, dict):
                _JOB_HISTORY.append(dict(item))

    # Rehydrate ordering if it was missing or stale.
    if not _JOB_ORDER and _JOBS:
        _JOB_ORDER.extend(_JOBS.keys())


class ComputeService:
    def __init__(self) -> None:
        self.tests = TestService()
        with _JOB_LOCK:
            _load_state_locked()

    def _context_store(self) -> Any:
        runtime = get_runtime()
        return runtime.tool_manager.context_store

    def _can_access_job(
        self,
        payload: Dict[str, Any],
        *,
        user_id: str,
        is_admin: bool,
    ) -> bool:
        if is_admin:
            return True
        viewer_user_id = str(user_id).strip()
        owner_user_id = _job_owner_user_id(payload)
        return bool(viewer_user_id and owner_user_id == viewer_user_id)

    def _require_job_access(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        payload = _JOBS.get(job_id)
        if payload is None or not self._can_access_job(
            payload,
            user_id=user_id,
            is_admin=is_admin,
        ):
            raise KeyError(f"Unknown compute job '{job_id}'")
        return payload

    def provider_status(self) -> Dict[str, Any]:
        modal_ready = _modal_configured()
        return {
            "default_provider": "modal" if modal_ready else "camber",
            "providers": {
                "modal": {
                    "configured": modal_ready,
                    "mode": "gpu",
                },
                "camber": {
                    "configured": True,
                    "mode": "cpu+gpu",
                },
            },
        }

    def run_test(
        self,
        *,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        resolved_compute = _normalize_compute_override(compute)
        result = self.tests.run_test(
            test_id=test_id,
            parameters=parameters,
            compute=resolved_compute,
            model_id=model_id,
            user_id=user_id,
        )
        result["provider"] = str(
            result.get("provider") or _provider_name(resolved_compute)
        )
        result["job_status"] = _result_job_state(result)
        return result

    def run_custom_test(
        self,
        *,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]:
        require_custom_code_execution(
            source="service.compute.run_custom_test",
            trusted_execution=trusted_execution,
        )
        resolved_compute = _normalize_compute_override(compute)
        result = self.tests.run_custom_test(
            code=code,
            name=name,
            parameters=parameters,
            model_data=model_data,
            compute=resolved_compute,
            model_id=model_id,
            user_id=user_id,
            trusted_execution=trusted_execution,
        )
        result["provider"] = str(
            result.get("provider") or _provider_name(resolved_compute)
        )
        result["job_status"] = _result_job_state(result)
        return result

    def submit_test_job(
        self,
        *,
        user_id: str,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]:
        resolved_compute = _normalize_compute_override(compute)
        owner_user_id = _normalize_owner_user_id(user_id)
        payload = {
            "test_id": str(test_id).strip(),
            "parameters": dict(parameters or {}),
            "compute": resolved_compute,
            "model_id": str(model_id).strip() if isinstance(model_id, str) else None,
        }
        job = self._create_job(
            "stored_test",
            payload=payload,
            compute_override=resolved_compute,
            owner_user_id=owner_user_id,
        )
        _JOB_EXECUTOR.submit(
            self._execute_test_job,
            job["id"],
            payload["test_id"],
            payload["parameters"],
            resolved_compute,
            payload["model_id"],
        )
        return job

    def submit_custom_test_job(
        self,
        *,
        user_id: str,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
        current_user: Dict[str, Any] | None = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]:
        require_custom_code_execution(
            source="service.compute.submit_custom_test_job",
            current_user=current_user,
            trusted_execution=trusted_execution,
        )
        resolved_compute = _normalize_compute_override(compute)
        owner_user_id = _normalize_owner_user_id(user_id)
        payload = {
            "code": str(code),
            "name": str(name).strip() or "Custom Test",
            "parameters": dict(parameters or {}),
            "model_data": str(model_data).strip() or "bbox",
            "compute": resolved_compute,
            "model_id": str(model_id).strip() if isinstance(model_id, str) else None,
        }
        job = self._create_job(
            "custom_test",
            payload=payload,
            compute_override=resolved_compute,
            owner_user_id=owner_user_id,
        )
        _JOB_EXECUTOR.submit(
            self._execute_custom_job,
            job["id"],
            payload["code"],
            payload["name"],
            payload["parameters"],
            payload["model_data"],
            resolved_compute,
            payload["model_id"],
        )
        return job

    def submit_simulation_job(
        self,
        *,
        user_id: str,
        name: str,
        content: str,
        view_state: Dict[str, Any] | None = None,
        environment: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]:
        resolved_compute = _normalize_compute_override(compute)
        owner_user_id = _normalize_owner_user_id(user_id)
        payload = {
            "name": str(name).strip() or "Simulation",
            "content": str(content or ""),
            "view_state": dict(view_state or {}),
            "environment": dict(environment or {}),
            "compute": resolved_compute,
            "model_id": str(model_id).strip() if isinstance(model_id, str) else None,
        }
        job = self._create_job(
            "simulation",
            payload=payload,
            compute_override=resolved_compute,
            owner_user_id=owner_user_id,
        )
        _JOB_EXECUTOR.submit(self._execute_simulation_job, job["id"])
        return job

    def get_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        with _JOB_LOCK:
            payload = self._require_job_access(
                token,
                user_id=user_id,
                is_admin=is_admin,
            )
            return _public_job_payload(payload)

    def list_jobs(
        self,
        limit: int = 50,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        cap = max(1, min(200, int(limit)))
        with _JOB_LOCK:
            rows: List[Dict[str, Any]] = []
            for job_id in reversed(_JOB_ORDER):
                payload = _JOBS.get(job_id)
                if payload is None:
                    continue
                if not self._can_access_job(
                    payload,
                    user_id=user_id,
                    is_admin=is_admin,
                ):
                    continue
                rows.append(_public_job_payload(payload))
                if len(rows) >= cap:
                    break
        return {"jobs": rows}

    def list_history(
        self,
        limit: int = 100,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        cap = max(1, min(500, int(limit)))
        with _JOB_LOCK:
            rows: List[Dict[str, Any]] = []
            for item in reversed(_JOB_HISTORY):
                if not isinstance(item, dict):
                    continue
                if not self._can_access_job(
                    item,
                    user_id=user_id,
                    is_admin=is_admin,
                ):
                    continue
                rows.append(_public_job_payload(item))
                if len(rows) >= cap:
                    break
        return {"history": rows}

    def list_checkpoints(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        with _JOB_LOCK:
            self._require_job_access(token, user_id=user_id, is_admin=is_admin)
        checkpoints = self._context_store().list_job_checkpoints(token, limit=100)
        return {"job_id": token, "count": len(checkpoints), "checkpoints": checkpoints}

    def pause_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        with _JOB_LOCK:
            payload = self._require_job_access(
                token,
                user_id=user_id,
                is_admin=is_admin,
            )
            status = str(payload.get("status", "")).strip().lower()
            if status not in {"queued", "running", "retrying"}:
                raise ValueError(
                    "Only queued, running, or retrying jobs can be paused."
                )
            checkpoint = self._create_checkpoint_locked(
                token,
                status="paused",
                metadata={"reason": "Paused by user."},
            )
            payload["pause_requested"] = True
            payload["checkpoint_id"] = checkpoint["checkpoint_id"]
            if status in {"queued", "retrying"}:
                payload["pause_requested"] = False
                self._finalize_job_locked(token, status="paused", error="")
            else:
                payload["updated_at"] = _utc_now()
                self._append_history_locked(
                    token,
                    status="pause_requested",
                    message="Pause requested by user.",
                )
            _persist_state_locked()
            self._sync_action_log_locked(token)
            return _public_job_payload(payload)

    def resume_job(
        self,
        job_id: str,
        checkpoint_id: str | None = None,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        requested_checkpoint = str(checkpoint_id or "").strip() or None
        with _JOB_LOCK:
            payload = self._require_job_access(
                token,
                user_id=user_id,
                is_admin=is_admin,
            )
            status = str(payload.get("status", "")).strip().lower()
            if status != "paused":
                raise ValueError("Only paused jobs can be resumed.")
            checkpoint_token = (
                requested_checkpoint
                or str(payload.get("checkpoint_id", "")).strip()
                or None
            )
            if checkpoint_token:
                checkpoint = self._context_store().restore_job_checkpoint(
                    checkpoint_token
                )
                if str(checkpoint.get("job_id", "")).strip() != token:
                    raise ValueError("Checkpoint does not belong to the requested job.")
                if isinstance(checkpoint.get("state"), dict):
                    restored_state = dict(checkpoint.get("state", {}) or {})
                    if restored_state.get("request") is not None and isinstance(
                        restored_state.get("request"), dict
                    ):
                        payload["request"] = deepcopy(dict(restored_state["request"]))
                    if "result" in restored_state:
                        payload["result"] = deepcopy(restored_state.get("result"))
            request_payload = payload.get("request")
            job_type_token = str(payload.get("type", "")).strip().lower()
            if not isinstance(request_payload, dict):
                raise ValueError("Unable to resume job without a request payload.")
            if job_type_token not in {"stored_test", "custom_test", "simulation"}:
                raise ValueError(f"Unsupported job type '{job_type_token}'")
            payload["status"] = "queued"
            payload["pause_requested"] = False
            payload["cancel_requested"] = False
            payload["error"] = ""
            payload["finished_at"] = None
            payload["updated_at"] = _utc_now()
            payload["checkpoint_id"] = checkpoint_token
            self._append_history_locked(
                token, status="queued", message="Resumed from checkpoint."
            )
            _persist_state_locked()
            self._sync_action_log_locked(token)

        request = payload.get("request")
        if not isinstance(request, dict):
            raise ValueError("Unable to resume job without a request payload.")
        job_type = str(payload.get("type", "")).strip().lower()
        if job_type == "stored_test":
            _JOB_EXECUTOR.submit(
                self._execute_test_job,
                token,
                str(request.get("test_id", "")).strip(),
                dict(request.get("parameters", {}) or {}),
                str(request.get("compute", "")).strip() or None,
                str(request.get("model_id", "")).strip() or None,
            )
        elif job_type == "custom_test":
            _JOB_EXECUTOR.submit(
                self._execute_custom_job,
                token,
                str(request.get("code", "")),
                str(request.get("name", "Custom Test")),
                dict(request.get("parameters", {}) or {}),
                str(request.get("model_data", "bbox")),
                str(request.get("compute", "")).strip() or None,
                str(request.get("model_id", "")).strip() or None,
                True,
            )
        elif job_type == "simulation":
            _JOB_EXECUTOR.submit(self._execute_simulation_job, token)
        else:
            raise ValueError(f"Unsupported job type '{job_type}'")
        return self.get_job(token, user_id=user_id, is_admin=is_admin)

    def restore_checkpoint(
        self,
        job_id: str,
        checkpoint_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        checkpoint_token = str(checkpoint_id).strip()
        if not token or not checkpoint_token:
            raise ValueError("job_id and checkpoint_id are required.")
        with _JOB_LOCK:
            self._require_job_access(token, user_id=user_id, is_admin=is_admin)
        checkpoint = self._context_store().restore_job_checkpoint(checkpoint_token)
        if str(checkpoint.get("job_id", "")).strip() != token:
            raise ValueError("Checkpoint does not belong to the requested job.")
        with _JOB_LOCK:
            payload = self._require_job_access(
                token,
                user_id=user_id,
                is_admin=is_admin,
            )
            state = dict(checkpoint.get("state", {}) or {})
            if isinstance(state.get("request"), dict):
                payload["request"] = deepcopy(dict(state.get("request", {}) or {}))
            if "result" in state:
                payload["result"] = deepcopy(state.get("result"))
            payload["checkpoint_id"] = checkpoint_token
            payload["updated_at"] = _utc_now()
            self._append_history_locked(
                token,
                status="checkpoint_restored",
                message=f"Restored checkpoint {checkpoint_token}.",
            )
            _persist_state_locked()
            self._sync_action_log_locked(token)
            return _public_job_payload(payload)

    def cancel_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        with _JOB_LOCK:
            payload = self._require_job_access(
                token,
                user_id=user_id,
                is_admin=is_admin,
            )
            payload["cancel_requested"] = True
            if payload.get("status") in {"queued", "retrying", "paused"}:
                self._finalize_job_locked(
                    token, status="cancelled", error="Cancelled by user."
                )
            else:
                payload["updated_at"] = _utc_now()
                self._append_history_locked(
                    token,
                    status="cancel_requested",
                    message="Cancellation requested by user.",
                )
            self._sync_action_log_locked(token)
            _persist_state_locked()
            return _public_job_payload(payload)

    def retry_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        current = self.get_job(job_id, user_id=user_id, is_admin=is_admin)
        status = str(current.get("status", "")).strip().lower()
        if status not in {"failed", "cancelled"}:
            raise ValueError("Only failed or cancelled jobs can be retried.")
        request = current.get("request")
        if not isinstance(request, dict):
            raise ValueError("Unable to retry job without a request payload.")
        job_type = str(current.get("type", "")).strip().lower()
        if job_type == "stored_test":
            return self.submit_test_job(
                user_id=user_id,
                test_id=str(request.get("test_id", "")).strip(),
                parameters=dict(request.get("parameters", {}))
                if isinstance(request.get("parameters", {}), dict)
                else {},
                compute=str(request.get("compute", "")).strip() or None,
                model_id=str(request.get("model_id", "")).strip() or None,
            )
        if job_type == "custom_test":
            return self.submit_custom_test_job(
                user_id=user_id,
                code=str(request.get("code", "")),
                name=str(request.get("name", "Custom Test")),
                parameters=dict(request.get("parameters", {}))
                if isinstance(request.get("parameters", {}), dict)
                else {},
                model_data=str(request.get("model_data", "bbox")),
                compute=str(request.get("compute", "")).strip() or None,
                model_id=str(request.get("model_id", "")).strip() or None,
                current_user={"id": user_id, "is_admin": is_admin},
                trusted_execution=True,
            )
        if job_type == "simulation":
            return self.submit_simulation_job(
                user_id=user_id,
                name=str(request.get("name", "Simulation")),
                content=str(request.get("content", "")),
                view_state=dict(request.get("view_state", {}) or {}),
                environment=dict(request.get("environment", {}) or {}),
                compute=str(request.get("compute", "")).strip() or None,
                model_id=str(request.get("model_id", "")).strip() or None,
            )
        raise ValueError(f"Unsupported job type '{job_type}'")

    def _create_job(
        self,
        job_type: str,
        *,
        payload: Dict[str, Any],
        compute_override: str | None,
        owner_user_id: str,
    ) -> Dict[str, Any]:
        job_id = str(uuid.uuid4())
        now = _utc_now()
        record = {
            "id": job_id,
            "owner_user_id": owner_user_id,
            "type": str(job_type),
            "status": "queued",
            "provider": _provider_name(compute_override),
            "compute": compute_override,
            "request": deepcopy(payload),
            "result": None,
            "error": "",
            "attempt": 0,
            "max_attempts": _job_max_attempts(),
            "retry_backoff_seconds": _job_backoff_seconds(),
            "cancel_requested": False,
            "pause_requested": False,
            "checkpoint_id": None,
            "action_id": None,
            "created_at": now,
            "updated_at": now,
            "started_at": None,
            "finished_at": None,
            "history": [{"status": "queued", "at": now, "message": "Queued"}],
        }
        with _JOB_LOCK:
            _JOBS[job_id] = record
            _JOB_ORDER.append(job_id)
            stale = len(_JOB_ORDER) - 400
            if stale > 0:
                for stale_id in _JOB_ORDER[:stale]:
                    _JOBS.pop(stale_id, None)
                del _JOB_ORDER[:stale]
            self._ensure_action_log_locked(job_id)
            _persist_state_locked()
        return _public_job_payload(record)

    def _ensure_action_log_locked(self, job_id: str) -> None:
        payload = _JOBS.get(job_id)
        if payload is None or payload.get("action_id"):
            return
        action = self._context_store().create_action_log(
            action_type="compute_job",
            status=str(payload.get("status", "queued") or "queued"),
            tool_name=f"compute.{payload.get('type', 'job')}",
            input_summary={
                "job_type": payload.get("type"),
                "provider": payload.get("provider"),
            },
            input_payload=deepcopy(dict(payload.get("request", {}) or {})),
            output={"job_id": job_id},
            job_id=job_id,
            budget_snapshot={},
            risk={"level": "compute", "provider": payload.get("provider")},
            provenance=ProvenanceMetadata(
                created_by="compute.runtime",
                source="local",
            ),
        )
        payload["action_id"] = action.action_id

    def _sync_action_log_locked(self, job_id: str) -> None:
        payload = _JOBS.get(job_id)
        if payload is None:
            return
        self._ensure_action_log_locked(job_id)
        action_id = str(payload.get("action_id", "") or "").strip()
        if not action_id:
            return
        self._context_store().update_action_log(
            action_id,
            status=str(payload.get("status", "queued") or "queued"),
            output={
                "job_id": job_id,
                "provider": payload.get("provider"),
                "result_preview": deepcopy(payload.get("result")),
            },
            error=str(payload.get("error", "") or ""),
            job_id=job_id,
            checkpoint_id=str(payload.get("checkpoint_id", "") or ""),
            cost={
                "attempt": payload.get("attempt"),
                "max_attempts": payload.get("max_attempts"),
                "budget_snapshot": {},
            },
            confirmation={
                "cancel_requested": bool(payload.get("cancel_requested")),
                "pause_requested": bool(payload.get("pause_requested")),
            },
        )

    def _create_checkpoint_locked(
        self,
        job_id: str,
        *,
        status: str,
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        payload = _JOBS.get(job_id)
        if payload is None:
            raise KeyError(f"Unknown compute job '{job_id}'")
        checkpoint = self._context_store().create_job_checkpoint(
            job_id=job_id,
            status=status,
            state={
                "request": deepcopy(dict(payload.get("request", {}) or {})),
                "result": deepcopy(payload.get("result")),
                "status": str(payload.get("status", "") or ""),
                "attempt": payload.get("attempt", 0),
            },
            view_state=deepcopy(
                dict(dict(payload.get("request", {}) or {}).get("view_state", {}) or {})
            ),
            metadata={
                "job_type": payload.get("type"),
                "provider": payload.get("provider"),
                **dict(metadata or {}),
            },
        )
        payload["checkpoint_id"] = checkpoint["checkpoint_id"]
        return checkpoint

    def _job_should_pause(self, job_id: str) -> bool:
        with _JOB_LOCK:
            payload = _JOBS.get(job_id)
            if payload is None:
                return False
            return bool(payload.get("pause_requested"))

    def _append_history_locked(self, job_id: str, *, status: str, message: str) -> None:
        payload = _JOBS.get(job_id)
        if payload is None:
            return
        history = payload.get("history")
        if not isinstance(history, list):
            history = []
            payload["history"] = history
        history.append({"status": status, "at": _utc_now(), "message": message})

    def _update_job(self, job_id: str, **changes: Any) -> None:
        with _JOB_LOCK:
            record = _JOBS.get(job_id)
            if record is None:
                return
            status_change = changes.get("status")
            for key, value in changes.items():
                record[key] = value
            record["updated_at"] = _utc_now()
            if isinstance(status_change, str):
                self._append_history_locked(
                    job_id,
                    status=status_change,
                    message=str(changes.get("error", "")) or status_change,
                )
                if status_change in {"completed", "failed", "cancelled", "paused"}:
                    self._finalize_job_locked(
                        job_id,
                        status=status_change,
                        error=str(changes.get("error", "")),
                    )
            self._sync_action_log_locked(job_id)
            _persist_state_locked()

    def _finalize_job_locked(self, job_id: str, *, status: str, error: str) -> None:
        payload = _JOBS.get(job_id)
        if payload is None:
            return
        payload["status"] = status
        payload["error"] = error
        payload["finished_at"] = payload.get("finished_at") or _utc_now()
        payload["updated_at"] = _utc_now()
        payload["pause_requested"] = (
            False if status == "paused" else payload.get("pause_requested", False)
        )
        _JOB_HISTORY.append(deepcopy(payload))
        if len(_JOB_HISTORY) > 500:
            del _JOB_HISTORY[: len(_JOB_HISTORY) - 500]

    def _job_cancelled(self, job_id: str) -> bool:
        with _JOB_LOCK:
            payload = _JOBS.get(job_id)
            if payload is None:
                return True
            return bool(payload.get("cancel_requested"))

    def _claim_job_for_run(self, job_id: str) -> bool:
        with _JOB_LOCK:
            payload = _JOBS.get(job_id)
            if payload is None:
                return False
            status = str(payload.get("status", "")).strip().lower()
            if payload.get("cancel_requested"):
                self._update_job(
                    job_id,
                    status="cancelled",
                    error="Cancelled by user.",
                    finished_at=_utc_now(),
                )
                return False
            if payload.get("pause_requested") or status != "queued":
                return False
            self._update_job(job_id, status="running", started_at=_utc_now(), attempt=1)
            return True

    def _execute_test_job(
        self,
        job_id: str,
        test_id: str,
        parameters: Dict[str, Any],
        compute: str | None,
        model_id: str | None,
    ) -> None:
        max_attempts = _job_max_attempts()
        backoff = _job_backoff_seconds()
        with _JOB_LOCK:
            owner_user_id = _job_owner_user_id(_JOBS.get(job_id, {}))
        if not self._claim_job_for_run(job_id):
            return

        for attempt in range(1, max_attempts + 1):
            if self._job_should_pause(job_id):
                with _JOB_LOCK:
                    self._create_checkpoint_locked(
                        job_id,
                        status="paused",
                        metadata={"reason": "Paused before execution attempt."},
                    )
                self._update_job(
                    job_id,
                    status="paused",
                    error="",
                    finished_at=_utc_now(),
                )
                return
            if self._job_cancelled(job_id):
                self._update_job(
                    job_id,
                    status="cancelled",
                    error="Cancelled by user.",
                    finished_at=_utc_now(),
                )
                return
            self._update_job(job_id, attempt=attempt)
            try:
                result = self.run_test(
                    test_id=test_id,
                    parameters=parameters,
                    compute=compute,
                    model_id=model_id,
                    user_id=owner_user_id or None,
                )
                status = _result_job_state(result)
                if status == "completed":
                    self._update_job(
                        job_id,
                        status=status,
                        result=deepcopy(result),
                        error="",
                        finished_at=_utc_now(),
                    )
                    return
                message = str(result.get("message", "")).strip() or "Test failed."
                if attempt >= max_attempts:
                    self._update_job(
                        job_id,
                        status="failed",
                        result=deepcopy(result),
                        error=message,
                        finished_at=_utc_now(),
                    )
                    return
                self._update_job(job_id, status="retrying", error=message)
            except Exception as exc:
                if attempt >= max_attempts:
                    self._update_job(
                        job_id,
                        status="failed",
                        error=str(exc),
                        result={
                            "status": "error",
                            "message": str(exc),
                            "provider": _provider_name(compute),
                            "job_status": "failed",
                        },
                        finished_at=_utc_now(),
                    )
                    return
                self._update_job(job_id, status="retrying", error=str(exc))
            time.sleep(backoff * attempt)

    def _execute_custom_job(
        self,
        job_id: str,
        code: str,
        name: str,
        parameters: Dict[str, Any],
        model_data: str,
        compute: str | None,
        model_id: str | None,
        trusted_execution: bool = True,
    ) -> None:
        max_attempts = _job_max_attempts()
        backoff = _job_backoff_seconds()
        with _JOB_LOCK:
            owner_user_id = _job_owner_user_id(_JOBS.get(job_id, {}))
        if not self._claim_job_for_run(job_id):
            return

        for attempt in range(1, max_attempts + 1):
            if self._job_should_pause(job_id):
                with _JOB_LOCK:
                    self._create_checkpoint_locked(
                        job_id,
                        status="paused",
                        metadata={"reason": "Paused before execution attempt."},
                    )
                self._update_job(
                    job_id,
                    status="paused",
                    error="",
                    finished_at=_utc_now(),
                )
                return
            if self._job_cancelled(job_id):
                self._update_job(
                    job_id,
                    status="cancelled",
                    error="Cancelled by user.",
                    finished_at=_utc_now(),
                )
                return
            self._update_job(job_id, attempt=attempt)
            try:
                result = self.run_custom_test(
                    code=code,
                    name=name,
                    parameters=parameters,
                    model_data=model_data,
                    compute=compute,
                    model_id=model_id,
                    user_id=owner_user_id or None,
                    trusted_execution=trusted_execution,
                )
                status = _result_job_state(result)
                if status == "completed":
                    self._update_job(
                        job_id,
                        status=status,
                        result=deepcopy(result),
                        error="",
                        finished_at=_utc_now(),
                    )
                    return
                message = (
                    str(result.get("message", "")).strip() or "Custom test failed."
                )
                if attempt >= max_attempts:
                    self._update_job(
                        job_id,
                        status="failed",
                        result=deepcopy(result),
                        error=message,
                        finished_at=_utc_now(),
                    )
                    return
                self._update_job(job_id, status="retrying", error=message)
            except Exception as exc:
                if attempt >= max_attempts:
                    self._update_job(
                        job_id,
                        status="failed",
                        error=str(exc),
                        result={
                            "status": "error",
                            "message": str(exc),
                            "provider": _provider_name(compute),
                            "job_status": "failed",
                        },
                        finished_at=_utc_now(),
                    )
                    return
                self._update_job(job_id, status="retrying", error=str(exc))
            time.sleep(backoff * attempt)

    def _execute_simulation_job(self, job_id: str) -> None:
        with _JOB_LOCK:
            payload = deepcopy(dict(_JOBS.get(job_id, {}).get("request", {}) or {}))
        if not payload:
            self._update_job(
                job_id,
                status="failed",
                error="Simulation request payload is unavailable.",
                finished_at=_utc_now(),
            )
            return

        if not self._claim_job_for_run(job_id):
            return
        if self._job_should_pause(job_id):
            with _JOB_LOCK:
                self._create_checkpoint_locked(
                    job_id,
                    status="paused",
                    metadata={"reason": "Paused before simulation started."},
                )
            self._update_job(job_id, status="paused", error="", finished_at=_utc_now())
            return
        if self._job_cancelled(job_id):
            self._update_job(
                job_id,
                status="cancelled",
                error="Cancelled by user.",
                finished_at=_utc_now(),
            )
            return

        result = {
            "status": "ok",
            "job_status": "completed",
            "provider": _provider_name(str(payload.get("compute", "")).strip() or None),
            "simulation": {
                "name": str(payload.get("name", "Simulation") or "Simulation"),
                "content": str(payload.get("content", "") or ""),
                "environment": deepcopy(dict(payload.get("environment", {}) or {})),
                "view_state": deepcopy(dict(payload.get("view_state", {}) or {})),
            },
        }
        artifacts = self._persist_simulation_artifacts(job_id, payload, result)
        result["artifacts"] = artifacts
        self._update_job(
            job_id,
            status="completed",
            result=result,
            error="",
            finished_at=_utc_now(),
        )

    def _persist_simulation_artifacts(
        self,
        job_id: str,
        payload: Dict[str, Any],
        result: Dict[str, Any],
    ) -> Dict[str, Any]:
        store = self._context_store()
        with _JOB_LOCK:
            action_id = str(_JOBS.get(job_id, {}).get("action_id", "") or "").strip()
        simulation_name = str(payload.get("name", "Simulation") or "Simulation")
        file_record = store.create_file(
            filename=f"simulations\\{job_id}.json",
            content=json.dumps(result, indent=2),
            source="generated",
            title=f"{simulation_name} Result",
            description="Persisted simulation result.",
            tags=["simulation", "environment"],
            role="output",
            source_tool_name="compute.simulation",
        )
        vision = store.promote_file_to_vision(
            file_record.file_id,
            kind="simulation",
            title=simulation_name,
            source="generated",
            description="Simulation artifact",
            tags=["simulation", "environment"],
            role="analysis",
            source_tool_name="compute.simulation",
        )
        saved_view = None
        view_state = dict(payload.get("view_state", {}) or {})
        if view_state:
            saved_view = store.save_view(
                name=f"{simulation_name} View",
                description="Simulation environment view.",
                view_type="SIMULATION",
                state=view_state,
                settings_snapshot={},
                persistence_scope={"job_id": job_id, "type": "simulation"},
                provenance=ProvenanceMetadata(
                    created_by="compute.runtime",
                    source="generated",
                ),
            )
        work_item = store.create_work_item(
            title=simulation_name,
            kind="simulation",
            status="completed",
            content=str(payload.get("content", "") or ""),
            tags=["simulation", "environment"],
            related_vision_ids=[vision.id],
            related_file_ids=[file_record.file_id],
            related_action_ids=[action_id] if action_id else [],
            provenance=ProvenanceMetadata(
                created_by="compute.runtime",
                source="generated",
            ),
        )
        return {
            "file": file_record.to_dict(),
            "vision": vision.to_dict(),
            "saved_view": saved_view.to_dict() if saved_view is not None else None,
            "work_item": work_item.to_dict(),
        }
