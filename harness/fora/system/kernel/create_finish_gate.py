"""Create-mode finish honesty gate.

Prevents local Create turns from reporting success/complete when the last
tool/action outcome was a failure, block, or empty success-without-evidence.
Pure predicates — callable from runtime and tests without re-implementing
orchestrator logic in tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, MutableMapping, Optional, Sequence


SUCCESS_STATUS_TOKENS = frozenset(
    {"", "complete", "completed", "ok", "success", "succeeded", "done"}
)
BLOCKED_STATUS_TOKENS = frozenset(
    {
        "blocked",
        "failed",
        "error",
        "unauthorized",
        "permission_denied",
        "pending_confirmation",
        "awaiting_confirmation",
        "needs_input",
    }
)
# A turn that is paused for the human (IRB / "I choose"), still queued or
# running, or stopped claims no success; the gate must not relabel it
# `blocked` ("Turn status is `waiting`, not a verified success.").
NOT_FINISHED_STATUS_TOKENS = frozenset(
    {
        "waiting",
        "waiting_user",
        "pending",
        "queued",
        "running",
        "in_progress",
        "paused",
        "cancelled",
        "canceled",
        "stopped",
    }
)


@dataclass(frozen=True)
class CreateFinishGate:
    may_complete: bool
    status: str
    blocker_reason: str
    kind: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "may_complete": bool(self.may_complete),
            "status": self.status,
            "blocker_reason": self.blocker_reason,
            "kind": self.kind,
        }


def _as_mapping(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _is_empty_result(result: Any) -> bool:
    if result is None:
        return True
    if isinstance(result, str):
        return not result.strip()
    if isinstance(result, (list, tuple, set, dict)):
        return len(result) == 0
    return False


def _observation_outcome(observation: Mapping[str, Any]) -> tuple[str, str]:
    """Return (kind, reason) where kind is ok|failed|blocked|empty."""
    tool_name = _text(observation.get("tool_name") or observation.get("name")) or "tool"
    success = observation.get("success")
    error = _text(observation.get("error"))
    result = observation.get("result")
    status = _text(
        observation.get("status")
        or _as_mapping(result).get("status")
        or _as_mapping(observation.get("metadata")).get("status")
    ).lower()

    if success is False or (error and success is not True):
        return (
            "failed",
            error or f"Tool `{tool_name}` failed without a success signal.",
        )
    if status in BLOCKED_STATUS_TOKENS:
        return (
            "blocked",
            error or f"Tool `{tool_name}` ended with status `{status}`.",
        )
    result_map = _as_mapping(result)
    nested_error = _text(result_map.get("error") or result_map.get("message"))
    nested_status = _text(result_map.get("status")).lower()
    if nested_status in BLOCKED_STATUS_TOKENS or result_map.get("approval_required") is True:
        return (
            "blocked",
            nested_error
            or error
            or f"Tool `{tool_name}` required confirmation or was blocked.",
        )
    # Explicit negative outcomes returned without raising (tests / writes / runs).
    if result_map:
        if result_map.get("passed") is False or result_map.get("success") is False:
            return (
                "failed",
                nested_error
                or f"Tool `{tool_name}` reported failure in its result payload.",
            )
        # Align with ReAct `_observation_is_failure`: written:false is always failure.
        if result_map.get("written") is False:
            return (
                "failed",
                nested_error or f"Tool `{tool_name}` did not write durable content.",
            )
        exit_code = result_map.get("exit_code")
        if exit_code is not None:
            try:
                if int(exit_code) != 0:
                    return (
                        "failed",
                        nested_error
                        or f"Tool `{tool_name}` exited with code {exit_code}.",
                    )
            except (TypeError, ValueError):
                pass
    if success is True and _is_empty_result(result) and not error:
        return (
            "empty",
            f"Tool `{tool_name}` returned empty success without evidence.",
        )
    if success is True:
        return ("ok", "")
    if _is_empty_result(result) and not error:
        return (
            "empty",
            f"Tool `{tool_name}` produced no observable result.",
        )
    if error:
        return ("failed", error)
    return ("ok", "")


def _iter_step_dicts(steps: Any) -> List[Dict[str, Any]]:
    if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
        return []
    out: List[Dict[str, Any]] = []
    for step in steps:
        if isinstance(step, Mapping):
            out.append(dict(step))
            continue
        thought = _text(getattr(step, "thought", ""))
        tool_calls = getattr(step, "tool_calls", None) or []
        observations = getattr(step, "observations", None) or []
        obs_payload: List[Dict[str, Any]] = []
        for obs in observations:
            if isinstance(obs, Mapping):
                obs_payload.append(dict(obs))
            else:
                obs_payload.append(
                    {
                        "tool_name": getattr(obs, "tool_name", ""),
                        "result": getattr(obs, "result", None),
                        "success": getattr(obs, "success", None),
                        "error": getattr(obs, "error", ""),
                    }
                )
        call_payload: List[Dict[str, Any]] = []
        for call in tool_calls:
            if isinstance(call, Mapping):
                call_payload.append(dict(call))
            else:
                call_payload.append(
                    {
                        "name": getattr(call, "name", ""),
                        "arguments": dict(getattr(call, "arguments", {}) or {}),
                    }
                )
        out.append(
            {
                "thought": thought,
                "tool_calls": call_payload,
                "observations": obs_payload,
            }
        )
    return out


def _last_tool_observations(steps: Any) -> List[Dict[str, Any]]:
    for step in reversed(_iter_step_dicts(steps)):
        observations = step.get("observations")
        if isinstance(observations, list) and observations:
            return [
                dict(item) if isinstance(item, Mapping) else {}
                for item in observations
            ]
        tool_calls = step.get("tool_calls")
        if isinstance(tool_calls, list) and tool_calls and not observations:
            return [
                {
                    "tool_name": _text(
                        (item.get("name") if isinstance(item, Mapping) else "")
                        or "tool"
                    ),
                    "success": False,
                    "error": "Tool was requested but produced no observation.",
                    "result": None,
                }
                for item in tool_calls
            ]
    return []


def evaluate_create_finish_gate(
    *,
    steps: Any = None,
    status: Any = "complete",
    annotation: Optional[Mapping[str, Any]] = None,
    protocol_failure: Optional[Mapping[str, Any]] = None,
) -> CreateFinishGate:
    """Decide whether a Create turn may report complete/success."""
    incoming = _text(status).lower() or "complete"
    annotation_map = _as_mapping(annotation)
    failure = _as_mapping(protocol_failure) or _as_mapping(
        annotation_map.get("protocol_failure")
    )
    if failure:
        reason = _text(failure.get("message") or failure.get("kind")) or (
            "Provider/tool protocol failure blocked completion."
        )
        return CreateFinishGate(
            may_complete=False,
            status="blocked",
            blocker_reason=reason,
            kind="protocol_failure",
        )

    classification = _text(annotation_map.get("classification")).lower()
    if classification in {
        "provider_tool_protocol_failure",
        "plan_mode_blocked_mutation",
        "tool_execution_failed",
        "create_finish_blocked",
    }:
        reason = _text(annotation_map.get("blocker_reason")) or (
            f"Turn classified as `{classification}` and cannot complete as success."
        )
        return CreateFinishGate(
            may_complete=False,
            status="blocked",
            blocker_reason=reason,
            kind=classification or "annotation_block",
        )

    observations = _last_tool_observations(steps)
    if observations:
        kinds = [_observation_outcome(obs) for obs in observations]
        failed = [item for item in kinds if item[0] == "failed"]
        blocked = [item for item in kinds if item[0] == "blocked"]
        empty = [item for item in kinds if item[0] == "empty"]
        if failed:
            return CreateFinishGate(
                may_complete=False,
                status="failed",
                blocker_reason=failed[0][1],
                kind="tool_failure",
            )
        if blocked:
            return CreateFinishGate(
                may_complete=False,
                status="blocked",
                blocker_reason=blocked[0][1],
                kind="tool_blocked",
            )
        if empty and not any(item[0] == "ok" for item in kinds):
            return CreateFinishGate(
                may_complete=False,
                status="blocked",
                blocker_reason=empty[0][1],
                kind="empty_success_without_evidence",
            )

    if incoming in BLOCKED_STATUS_TOKENS:
        return CreateFinishGate(
            may_complete=False,
            status=incoming if incoming in {"blocked", "failed", "error"} else "blocked",
            blocker_reason=_text(annotation_map.get("blocker_reason"))
            or f"Turn status is `{incoming}`.",
            kind="status_token",
        )

    if incoming in SUCCESS_STATUS_TOKENS:
        return CreateFinishGate(
            may_complete=True,
            status="complete",
            blocker_reason="",
            kind="ok",
        )

    if incoming in NOT_FINISHED_STATUS_TOKENS:
        return CreateFinishGate(
            may_complete=True,
            status=incoming,
            blocker_reason="",
            kind="not_finished",
        )

    if not incoming:
        return CreateFinishGate(
            may_complete=True,
            status="complete",
            blocker_reason="",
            kind="ok",
        )

    return CreateFinishGate(
        may_complete=False,
        status="blocked",
        blocker_reason=f"Turn status is `{incoming}`, not a verified success.",
        kind="unknown_status",
    )


# Public text that falsely implies success when tools failed.
_SUCCESS_CLAIM_MARKERS = (
    "completed successfully",
    "completed `",
    "created the file successfully",
    "created `",
    "all done",
    "finished successfully",
    "workspace tool actions successfully",
    "i completed the tool step",
    "done.",
)


def public_text_claims_tool_success(text: Any) -> bool:
    """True when user-facing copy asserts tool success without failure language."""
    value = _text(text).lower()
    if not value:
        return False
    if any(
        token in value
        for token in (
            "failed",
            "failure",
            "error",
            "blocked",
            "could not",
            "couldn't",
            "but it failed",
            "permission confirmation",
            "empty success without evidence",
        )
    ):
        return False
    return any(marker in value for marker in _SUCCESS_CLAIM_MARKERS) or value in {
        "done",
        "done.",
        "ok",
        "success",
        "all done!",
        "all done.",
    }


def sanitize_public_text_for_create_finish(
    text: Any,
    gate: CreateFinishGate,
) -> str:
    """Rewrite public text that would claim success when the finish gate blocked."""
    raw = _text(text)
    if gate.may_complete:
        return raw
    if not raw or public_text_claims_tool_success(raw):
        return gate.blocker_reason
    # Keep honest model prose that already mentions failure; still prefer blocker if
    # the prose is empty progress.
    lower = raw.lower()
    if any(token in lower for token in ("failed", "error", "blocked", "could not", "couldn't")):
        return raw
    return gate.blocker_reason or raw


def sync_public_surfaces_for_envelope(
    payload: MutableMapping[str, Any],
    *,
    sanitize: Any = None,
) -> tuple[CreateFinishGate, str, str]:
    """Apply finish gate and return (gate, response_text, public_text) for envelope compose.

    Use these returned strings as ``response_text`` for PresentationComposer —
    never a pre-gate local copy.
    """
    if not _text(payload.get("public_text")) and _text(payload.get("response")):
        payload["public_text"] = _text(payload.get("response"))
    if not _text(payload.get("response")) and _text(payload.get("public_text")):
        payload["response"] = _text(payload.get("public_text"))
    gate = apply_create_finish_gate_to_payload(payload)
    public = _text(payload.get("public_text") or payload.get("response"))
    if not gate.may_complete and not public:
        public = gate.blocker_reason
        payload["public_text"] = public
        payload["response"] = public
    if callable(sanitize) and public:
        public = str(sanitize(public) or public)
        payload["public_text"] = public
        payload["response"] = public
    return gate, public, public


def apply_create_finish_gate_to_payload(
    payload: MutableMapping[str, Any],
) -> CreateFinishGate:
    """Mutate a response payload so false complete cannot ship for Create."""
    annotation = _as_mapping(payload.get("annotation"))
    gate = evaluate_create_finish_gate(
        steps=payload.get("steps"),
        status=payload.get("status", "complete"),
        annotation=annotation,
        protocol_failure=payload.get("protocol_failure"),
    )
    if not gate.may_complete:
        payload["status"] = gate.status
        annotation["classification"] = (
            _text(annotation.get("classification")) or "create_finish_blocked"
        )
        annotation["blocker_reason"] = gate.blocker_reason
        annotation["create_finish_gate"] = gate.to_dict()
        payload["annotation"] = annotation
        if not _text(payload.get("blocker_reason")):
            payload["blocker_reason"] = gate.blocker_reason
        # Public surfaces must not claim success when the last tools failed.
        for key in ("public_text", "response"):
            if key in payload or key == "public_text":
                current = payload.get(key)
                if current is not None or key in payload:
                    payload[key] = sanitize_public_text_for_create_finish(
                        current if current is not None else payload.get("response"),
                        gate,
                    )
        if _text(payload.get("public_text")) and not _text(payload.get("response")):
            payload["response"] = payload["public_text"]
        if _text(payload.get("response")) and not _text(payload.get("public_text")):
            payload["public_text"] = payload["response"]
    return gate


__all__ = [
    "CreateFinishGate",
    "NOT_FINISHED_STATUS_TOKENS",
    "evaluate_create_finish_gate",
    "apply_create_finish_gate_to_payload",
    "sync_public_surfaces_for_envelope",
    "public_text_claims_tool_success",
    "sanitize_public_text_for_create_finish",
    "SUCCESS_STATUS_TOKENS",
    "BLOCKED_STATUS_TOKENS",
]
