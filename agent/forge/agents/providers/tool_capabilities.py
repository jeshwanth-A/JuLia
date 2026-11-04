"""Provider/tool execution capability helpers for Forge.

OpenCode/model metadata tells Forge whether a provider model is tool-call
capable. Forge still decides whether that capability can be used as native
schemas, strict text-tool JSON, or not at all for the current adapter path.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
from typing import Any, Dict

NATIVE_TOOLS = "native_tools"
TEXT_TOOL_PROTOCOL = "text_tool_protocol"
TEXT_ONLY = "text_only"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class ProviderToolCapability:
    """Truthful execution contract for a model/provider connection."""

    provider_id: str
    model: str = ""
    tool_protocol: str = UNKNOWN
    label: str = "Chat only"
    reason: str = ""
    can_execute_tools: bool = False
    receives_native_schemas: bool = False
    text_tool_protocol: bool = False
    available: bool = False
    verified: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "model": self.model,
            "tool_protocol": self.tool_protocol,
            "label": self.label,
            "reason": self.reason,
            "can_execute_tools": bool(self.can_execute_tools),
            "receives_native_schemas": bool(self.receives_native_schemas),
            "text_tool_protocol": bool(self.text_tool_protocol),
            "available": bool(self.available),
            "verified": bool(self.verified),
        }


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _coerce_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in {0, 1}:
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1"}:
            return True
        if lowered in {"false", "no", "0"}:
            return False
    return None


def opencode_tool_call_state(model_metadata: Any) -> bool | None:
    """Return OpenCode/models.dev tool-call support when present.

    Supported shapes include the models.dev `tool_call` field and OpenCode's
    runtime `capabilities.toolcall` projection.
    """

    metadata = _as_mapping(model_metadata)
    for key in ("tool_call", "toolcall"):
        parsed = _coerce_bool(metadata.get(key))
        if parsed is not None:
            return parsed

    capabilities = _as_mapping(metadata.get("capabilities"))
    for key in ("toolcall", "tool_call", "tools"):
        parsed = _coerce_bool(capabilities.get(key))
        if parsed is not None:
            return parsed
    return None


def opencode_model_api_npm(model_metadata: Any) -> str:
    """Return the provider SDK package from OpenCode metadata, when present."""

    metadata = _as_mapping(model_metadata)
    api = _as_mapping(metadata.get("api"))
    provider = _as_mapping(metadata.get("provider"))
    return str(api.get("npm") or provider.get("npm") or "").strip()


def capability_from_opencode_metadata(
    *,
    provider_id: str,
    model: str = "",
    model_metadata: Any,
    available: bool = False,
    native_schema_eligible: bool = False,
    text_protocol_eligible: bool = False,
    native_reason: str = "",
    text_reason: str = "",
) -> ProviderToolCapability | None:
    """Resolve a Forge execution contract from OpenCode model metadata.

    This intentionally separates "the model supports tool calls" from "this
    Forge adapter can safely pass native schemas". If the metadata is absent,
    callers should continue to their safe fallback policy.
    """

    tool_call_state = opencode_tool_call_state(model_metadata)
    if tool_call_state is None:
        return None
    if tool_call_state is False:
        return text_only_capability(
            provider_id=provider_id,
            model=model,
            available=available,
            verified=True,
            reason=(
                "OpenCode/model metadata marks this model as not supporting "
                "tool calls, so Forge will not expect workspace tool execution."
            ),
        )
    if native_schema_eligible:
        return native_tools_capability(
            provider_id=provider_id,
            model=model,
            available=available,
            verified=True,
            reason=native_reason
            or "OpenCode/model metadata marks this model as tool-call capable, and this Forge adapter can pass native schemas.",
        )
    if text_protocol_eligible:
        return text_tool_protocol_capability(
            provider_id=provider_id,
            model=model,
            available=available,
            verified=True,
            reason=text_reason
            or "OpenCode/model metadata marks this model as tool-call capable, but this Forge adapter uses strict TOOL_CALLS JSON rather than native schemas.",
        )
    return text_only_capability(
        provider_id=provider_id,
        model=model,
        available=available,
        reason=(
            "OpenCode/model metadata marks this model as tool-call capable, "
            "but this Forge connection is not verified for safe tool execution."
        ),
        verified=False,
    )


def native_tools_capability(
    *,
    provider_id: str,
    model: str = "",
    available: bool = False,
    reason: str = "",
    verified: bool = True,
) -> ProviderToolCapability:
    return ProviderToolCapability(
        provider_id=provider_id,
        model=model,
        tool_protocol=NATIVE_TOOLS,
        label="Tools",
        reason=reason or "This provider path accepts native tool schemas.",
        can_execute_tools=True,
        receives_native_schemas=True,
        text_tool_protocol=False,
        available=available,
        verified=verified,
    )


def text_tool_protocol_capability(
    *,
    provider_id: str,
    model: str = "",
    available: bool = False,
    reason: str = "",
    verified: bool = True,
) -> ProviderToolCapability:
    return ProviderToolCapability(
        provider_id=provider_id,
        model=model,
        tool_protocol=TEXT_TOOL_PROTOCOL,
        label="Text tools",
        reason=reason
        or "This provider cannot receive native schemas; Forge can request strict TOOL_CALLS JSON.",
        can_execute_tools=True,
        receives_native_schemas=False,
        text_tool_protocol=True,
        available=available,
        verified=verified,
    )


def text_only_capability(
    *,
    provider_id: str,
    model: str = "",
    available: bool = False,
    reason: str = "",
    verified: bool = True,
    protocol: str = TEXT_ONLY,
) -> ProviderToolCapability:
    if protocol not in {TEXT_ONLY, UNKNOWN}:
        raise ValueError(f"invalid text-only protocol: {protocol}")
    return ProviderToolCapability(
        provider_id=provider_id,
        model=model,
        tool_protocol=protocol,
        label="Chat only",
        reason=reason or "This provider path is not verified for workspace tool execution.",
        can_execute_tools=False,
        receives_native_schemas=False,
        text_tool_protocol=False,
        available=available,
        verified=verified,
    )


__all__ = [
    "NATIVE_TOOLS",
    "TEXT_ONLY",
    "TEXT_TOOL_PROTOCOL",
    "UNKNOWN",
    "ProviderToolCapability",
    "capability_from_opencode_metadata",
    "native_tools_capability",
    "opencode_model_api_npm",
    "opencode_tool_call_state",
    "text_only_capability",
    "text_tool_protocol_capability",
]
