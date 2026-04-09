"""Phase 1 visibility firewall for user-visible agent responses.

The firewall is responsible for converting rich internal execution data
into user-safe summaries.  It removes forbidden reminder blocks,
forbidden keys, and raw tool internals before anything reaches the
public response envelope.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Mapping, Sequence

from system.contracts.public_step_summary_v1 import PublicStepSummary, StepResultType
from system.contracts.visibility import FORBIDDEN_USER_KEYS, validate_user_visible


_SYSTEM_REMINDER_BLOCK_RE = re.compile(
    r"<system-reminder>[\s\S]*?</system-reminder>",
    re.IGNORECASE,
)
_INTERNAL_PLANNER_BLOCK_RE = re.compile(
    r"<internal-planner>[\s\S]*?</internal-planner>",
    re.IGNORECASE,
)
_INTERNAL_TRACE_LINE_RE = re.compile(
    r"^\s*Called the [\w .-]+ tool with the following input:.*$",
    re.IGNORECASE | re.MULTILINE,
)
_PLAN_MODE_LINE_RE = re.compile(r"^\s*PLAN MODE:.*$", re.IGNORECASE | re.MULTILINE)
_INTERNAL_NOTE_LINE_RE = re.compile(
    r"^\s*\[(?:SYSTEM NOTE|INTERNAL)\].*$",
    re.IGNORECASE | re.MULTILINE,
)
_WHITESPACE_RE = re.compile(r"[ \t]+")
_BLANK_LINE_RE = re.compile(r"\n{3,}")


@dataclass
class VisibilityFirewall:
    """Converts internal payloads into user-safe summaries."""

    max_error_length: int = 200

    def sanitize_text(self, value: Any) -> str:
        """Strip hidden reminders and normalize user-visible text."""
        text = str(value or "")
        text = _SYSTEM_REMINDER_BLOCK_RE.sub("", text)
        text = _INTERNAL_PLANNER_BLOCK_RE.sub("", text)
        text = _INTERNAL_TRACE_LINE_RE.sub("", text)
        text = _PLAN_MODE_LINE_RE.sub("", text)
        text = _INTERNAL_NOTE_LINE_RE.sub("", text)
        text = text.replace("<system-reminder>", "").replace("</system-reminder>", "")
        text = text.replace("<internal-planner>", "").replace("</internal-planner>", "")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = "\n".join(
            _WHITESPACE_RE.sub(" ", line).rstrip() for line in text.split("\n")
        )
        text = _BLANK_LINE_RE.sub("\n\n", text)
        return text.strip()

    def sanitize_mapping(self, value: Any) -> Any:
        """Recursively remove forbidden keys and reminder text."""
        if isinstance(value, str):
            return self.sanitize_text(value)
        if isinstance(value, Mapping):
            payload: Dict[str, Any] = {}
            for raw_key, raw_value in value.items():
                key = str(raw_key)
                if key in FORBIDDEN_USER_KEYS:
                    continue
                payload[key] = self.sanitize_mapping(raw_value)
            return payload
        if isinstance(value, (list, tuple)):
            return [self.sanitize_mapping(item) for item in value]
        return value

    def build_public_steps(self, raw_steps: Any) -> List[PublicStepSummary]:
        steps: List[PublicStepSummary] = []
        for index, raw_step in enumerate(self._coerce_object_list(raw_steps), start=1):
            tool_calls = self._coerce_object_list(raw_step.get("tool_calls"))
            observations = self._coerce_object_list(raw_step.get("observations"))
            tool_name = self._primary_tool_name(tool_calls, observations)
            status = (
                "failed"
                if any(not bool(obs.get("success")) for obs in observations)
                else "completed"
            )
            description = self._step_description(tool_name, observations)
            result_type = self._result_type(tool_name, observations)
            metadata = self._step_metadata(tool_calls, observations)
            steps.append(
                PublicStepSummary(
                    step_id=f"step_{index}",
                    tool_name=tool_name,
                    status=status,
                    description=description,
                    result_type=result_type,
                    metadata=self.sanitize_mapping(metadata),
                )
            )
        return steps

    def build_observations_summary(self, raw_steps: Any) -> List[Dict[str, Any]]:
        summaries: List[Dict[str, Any]] = []
        for index, raw_step in enumerate(self._coerce_object_list(raw_steps), start=1):
            tool_calls = self._coerce_object_list(raw_step.get("tool_calls"))
            observations = self._coerce_object_list(raw_step.get("observations"))
            fallback_tool_name = self._primary_tool_name(tool_calls, observations)
            for observation in observations:
                tool_name = (
                    str(observation.get("tool_name", "") or fallback_tool_name).strip()
                    or fallback_tool_name
                )
                result = observation.get("result")
                payload: Dict[str, Any] = {
                    "step_id": f"step_{index}",
                    "tool_name": tool_name,
                    "success": bool(observation.get("success")),
                    "result_type": self._result_type(tool_name, [observation]).value,
                }
                count = self._extract_count(result)
                if count is not None:
                    payload["count"] = count
                for key in (
                    "file_id",
                    "vision_id",
                    "view_id",
                    "item_id",
                    "work_item_id",
                    "action_id",
                ):
                    token = ""
                    if isinstance(result, Mapping):
                        token = str(result.get(key, "") or "").strip()
                    if token:
                        payload[key] = token
                if isinstance(result, Mapping):
                    for key in ("created", "updated", "deleted", "applied", "saved"):
                        if key in result:
                            payload[key] = bool(result.get(key))
                if not bool(observation.get("success")):
                    error = self._short_error(observation.get("error"))
                    if error:
                        payload["error"] = error
                summaries.append(self.sanitize_mapping(payload))
        return summaries

    def build_safe_compat_steps(self, raw_steps: Any) -> List[Dict[str, Any]]:
        compat_steps: List[Dict[str, Any]] = []
        public_steps = self.build_public_steps(raw_steps)
        for index, raw_step in enumerate(self._coerce_object_list(raw_steps), start=1):
            tool_calls = self._coerce_object_list(raw_step.get("tool_calls"))
            observations = self._coerce_object_list(raw_step.get("observations"))
            public_step = (
                public_steps[index - 1] if index - 1 < len(public_steps) else None
            )
            compat_steps.append(
                self.sanitize_mapping(
                    {
                        "step_id": f"step_{index}",
                        "tool_name": public_step.tool_name
                        if public_step
                        else self._primary_tool_name(tool_calls, observations),
                        "status": public_step.status if public_step else "completed",
                        "description": public_step.description if public_step else "",
                        "result_type": public_step.result_type.value
                        if public_step
                        else StepResultType.DATA.value,
                        "tool_calls": [
                            {"name": str(call.get("name", "")).strip()}
                            for call in tool_calls
                            if str(call.get("name", "")).strip()
                        ],
                        "observations": [
                            {
                                "tool_name": str(
                                    observation.get("tool_name", "")
                                ).strip()
                                or self._primary_tool_name(tool_calls, observations),
                                "success": bool(observation.get("success")),
                                "error": self._short_error(observation.get("error")),
                                "result": self._safe_result_snapshot(
                                    observation.get("result")
                                ),
                            }
                            for observation in observations
                        ],
                    }
                )
            )
        return compat_steps

    def validate_public_payload(self, payload: Mapping[str, Any]) -> None:
        violations = validate_user_visible(dict(payload))
        if violations:
            raise ValueError("; ".join(violations))

    def _coerce_object_list(self, value: Any) -> List[Dict[str, Any]]:
        if not isinstance(value, list):
            return []
        return [dict(item) for item in value if isinstance(item, Mapping)]

    def _primary_tool_name(
        self,
        tool_calls: Sequence[Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
    ) -> str:
        for call in tool_calls:
            name = str(call.get("name", "")).strip()
            if name:
                return name
        for observation in observations:
            name = str(observation.get("tool_name", "")).strip()
            if name:
                return name
        return "respond"

    def _resource_label(self, tool_name: str) -> str:
        label = str(tool_name or "").strip().lower()
        for prefix in ("list_", "get_", "create_", "update_", "delete_", "save_"):
            if label.startswith(prefix):
                label = label[len(prefix) :]
                break
        return label.replace("_", " ").strip() or "result"

    def _step_description(
        self,
        tool_name: str,
        observations: Sequence[Mapping[str, Any]],
    ) -> str:
        if not observations:
            return f"Prepared a public response for `{tool_name}`."

        first = observations[0]
        if not bool(first.get("success")):
            error = self._short_error(first.get("error"))
            if error:
                return f"`{tool_name}` failed: {error}"
            return f"`{tool_name}` failed."

        result = first.get("result")
        count = self._extract_count(result)
        resource = self._resource_label(tool_name)
        lowered = str(tool_name).strip().lower()

        if lowered.startswith("list_"):
            if count is not None:
                return f"Listed {count} {resource}."
            return f"Listed {resource}."
        if lowered.startswith("get_"):
            return f"Fetched {resource}."
        if isinstance(result, Mapping):
            if bool(result.get("deleted")):
                return f"Deleted {resource}."
            if "file_id" in result:
                return "Updated a file."
            if "vision_id" in result:
                return "Updated a vision."
            if "workspace_state" in result:
                return "Updated the workspace state."
            if bool(result.get("registered")):
                return f"Registered {resource}."
            if bool(result.get("created")):
                return f"Created {resource}."
            if bool(result.get("updated")):
                return f"Updated {resource}."
            if bool(result.get("applied")):
                return f"Applied {resource}."
        return f"Ran `{tool_name}` successfully."

    def _result_type(
        self,
        tool_name: str,
        observations: Sequence[Mapping[str, Any]],
    ) -> StepResultType:
        if any(not bool(observation.get("success")) for observation in observations):
            return StepResultType.ERROR

        for observation in observations:
            result = observation.get("result")
            if isinstance(result, Mapping):
                if any(key in result for key in ("file_id", "path", "download_url")):
                    return StepResultType.FILE
                if any(
                    key in result for key in ("vision_id", "image_url", "thumbnail_url")
                ):
                    return StepResultType.VISION
                if any(
                    key in result
                    for key in (
                        "deleted",
                        "created",
                        "updated",
                        "applied",
                        "registered",
                        "enabled",
                        "disabled",
                    )
                ):
                    return StepResultType.STATUS

        lowered = str(tool_name or "").strip().lower()
        if "file" in lowered or lowered in {"write_file", "export_file"}:
            return StepResultType.FILE
        if "vision" in lowered or "image" in lowered:
            return StepResultType.VISION
        return StepResultType.DATA

    def _step_metadata(
        self,
        tool_calls: Sequence[Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        tool_names = [
            str(call.get("name", "")).strip()
            for call in tool_calls
            if str(call.get("name", "")).strip()
        ]
        metadata: Dict[str, Any] = {
            "tool_names": tool_names,
            "observation_count": len(observations),
            "success_count": sum(
                1 for observation in observations if bool(observation.get("success"))
            ),
            "failure_count": sum(
                1
                for observation in observations
                if not bool(observation.get("success"))
            ),
        }
        for observation in observations:
            result = observation.get("result")
            count = self._extract_count(result)
            if count is not None:
                metadata["count"] = count
                break
        return metadata

    def _extract_count(self, result: Any) -> int | None:
        if not isinstance(result, Mapping):
            return None
        for key in ("count", "total_count", "total"):
            if key in result:
                raw_count = result.get(key)
                if raw_count is None:
                    continue
                try:
                    return int(raw_count)
                except Exception:
                    return None
        for key in ("tools", "agents", "files", "visions", "views", "items"):
            value = result.get(key)
            if isinstance(value, list):
                return len(value)
        return None

    def _short_error(self, value: Any) -> str:
        text = self.sanitize_text(value)
        if len(text) <= self.max_error_length:
            return text
        return text[: self.max_error_length - 1].rstrip() + "…"

    def _safe_result_snapshot(self, result: Any) -> Dict[str, Any]:
        if not isinstance(result, Mapping):
            return {}
        payload: Dict[str, Any] = {}
        count = self._extract_count(result)
        if count is not None:
            payload["count"] = count
        for key in (
            "file_id",
            "vision_id",
            "view_id",
            "item_id",
            "work_item_id",
            "action_id",
            "action_log_id",
        ):
            token = str(result.get(key, "") or "").strip()
            if token:
                payload[key] = token
        for key in ("created", "updated", "deleted", "applied", "saved", "registered"):
            if key in result:
                payload[key] = bool(result.get(key))
        return payload


__all__ = ["VisibilityFirewall"]
