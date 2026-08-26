"""Reusable base class for external JuLia agent runtimes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
import json
from typing import Any, Callable, Dict, List, Mapping, Optional
from urllib.parse import urljoin

from system.kernel.http_client import HttpRequestError, fetch_url_bytes, validate_http_url
from tools.runtime.tool_payload_safety import strip_internal_tool_approval_flags

from ...adapter_contract import AdapterHealth
from ...contracts import AgentAdapterManifest, AgentAdapterReference


ExternalTransport = Callable[
    [str, str, Dict[str, Any], Dict[str, str], float],
    Dict[str, Any],
]


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _context_value(context: Any, key: str) -> Any:
    if isinstance(context, Mapping):
        return context.get(key)
    return getattr(context, key, None)


def _normalize_status(value: Any, *, ok: bool) -> str:
    token = str(value or "").strip().lower()
    if token in {"connected", "ready", "available", "healthy", "ok"}:
        return "connected"
    if token in {"degraded", "warning"}:
        return "degraded"
    if token in {"misconfigured", "invalid", "configuration_error"}:
        return "misconfigured"
    if token in {"unauthorized", "forbidden"}:
        return "unauthorized"
    if token in {"disconnected", "offline", "unavailable"}:
        return "disconnected"
    return "connected" if ok else "degraded"


def _serialize_value(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, Mapping):
        return {str(key): _serialize_value(raw) for key, raw in value.items()}
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_serialize_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


@dataclass(frozen=True)
class ExternalToolCall:
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExternalDecision:
    response: str = ""
    thought: str = ""
    tool_calls: List[ExternalToolCall] = field(default_factory=list)
    clarifying_questions: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    model_used: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)


class BaseExternalAdapter:
    """HTTP-backed adapter that lets an external runtime orchestrate JuLia tools."""

    adapter: str = "external"
    label: str = "External"
    description: str = "External adapter runtime"
    response_endpoint: str = "/agent/respond"
    tool_call_endpoint: str = "/agent/tool-call"
    health_endpoint: str = "/agent/health"
    tools_endpoint: str = "/agent/tools"
    context_endpoint: str = "/agent/context"
    lifecycle_endpoint_template: str = "/agent/lifecycle/{action}"
    connector_protocol: str = "julia.external.rest.v1"
    default_timeout_seconds: int = 15
    default_max_round_trips: int = 6
    secret_fields: tuple[str, ...] = ("api_key",)

    def __init__(
        self,
        *,
        adapter_reference: AgentAdapterReference | Mapping[str, Any] | None = None,
        settings: Dict[str, Any] | None = None,
        transport: ExternalTransport | None = None,
        **_kwargs: Any,
    ) -> None:
        self._adapter_reference = self._coerce_adapter_reference(adapter_reference)
        self._settings = dict(settings or {})
        self._transport = transport
        self._runtime_bindings: Dict[str, Any] = {}
        self._last_error: str = ""

    def _coerce_adapter_reference(
        self,
        value: AgentAdapterReference | Mapping[str, Any] | None,
    ) -> AgentAdapterReference:
        if isinstance(value, AgentAdapterReference):
            return value
        if isinstance(value, Mapping):
            return AgentAdapterReference(
                adapter=value.get("adapter") or value.get("adapter_id") or self.adapter,
                adapter_ref=value.get("adapter_ref"),
                profile=value.get("profile"),
                settings_ref=value.get("settings_ref"),
                metadata=_mapping_to_dict(value.get("metadata")),
            )
        return AgentAdapterReference(adapter=self.adapter)

    @property
    def last_error(self) -> str:
        return self._last_error

    def bind_runtime(self, **kwargs: Any) -> None:
        self._runtime_bindings.update(dict(kwargs))

    def update_config(self, **kwargs: Any) -> None:
        self._settings.update(dict(kwargs))

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        executor = self._runtime_bindings.get("tool_executor")
        if not callable(executor):
            raise RuntimeError(
                "External adapter is not bound to a JuLia tool executor."
            )
        return executor(name, dict(arguments or {}))

    def _approved_tool_ids_for_context(self, context: Any) -> set[str]:
        continuation = _mapping_to_dict(_context_value(context, "continuation"))
        if str(continuation.get("source", "") or "").strip() != "forge_irb":
            return set()
        action_id = str(continuation.get("action_id", "") or "").strip().lower()
        if "approve" not in action_id:
            return set()

        selected_tool_ids = [
            str(item).strip()
            for item in list(_context_value(context, "selected_tool_ids") or [])
            if str(item).strip()
        ]
        state_patch = _mapping_to_dict(continuation.get("state_patch"))
        if not selected_tool_ids:
            selected_tool_ids = [
                str(item).strip()
                for item in list(state_patch.get("selected_tool_ids") or [])
                if str(item).strip()
            ]
        return set(selected_tool_ids)

    def _tool_call_arguments_for_context(
        self,
        call: ExternalToolCall,
        context: Any,
    ) -> Dict[str, Any]:
        payload = strip_internal_tool_approval_flags(call.arguments)
        approved_tool_ids = self._approved_tool_ids_for_context(context)
        if approved_tool_ids and str(call.name).strip() in approved_tool_ids:
            payload["_permission_approved"] = True
        return payload

    def get_budget_snapshot(self) -> Dict[str, Any]:
        tool_manager = self._runtime_bindings.get("tool_manager")
        snapshot_getter = getattr(tool_manager, "get_budget_snapshot", None)
        if callable(snapshot_getter):
            return _mapping_to_dict(snapshot_getter())
        return {}

    def is_native(self) -> bool:
        return True

    def get_settings_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "description": "Optional named profile for the external runtime.",
                },
                "settings_ref": {
                    "type": "string",
                    "description": "Opaque JuLia-managed settings reference.",
                },
                "adapter_ref": {
                    "type": "string",
                    "description": "Optional external runtime identifier or endpoint alias.",
                },
                "engine_url": {
                    "type": "string",
                    "description": "Base URL for the external runtime HTTP service.",
                },
                "api_key": {
                    "type": "string",
                    "description": "Credential used when calling the external runtime.",
                    "format": "password",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 1,
                    "default": self.default_timeout_seconds,
                    "description": "HTTP timeout used for external runtime calls.",
                },
                "max_round_trips": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 12,
                    "default": self.default_max_round_trips,
                    "description": "Maximum tool/result exchanges per JuLia turn.",
                },
            },
        }

    def get_manifest(self) -> AgentAdapterManifest:
        return AgentAdapterManifest(
            adapter_id=self.adapter,
            label=self.label,
            mode="external",
            description=self.description,
            settings_schema=self.get_settings_schema(),
            health_schema={
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "status": {"type": "string"},
                    "details": {"type": "object"},
                },
            },
            capability_discovery={
                "connector_protocol": self.connector_protocol,
                "response_endpoint": self.response_endpoint,
                "tool_call_endpoint": self.tool_call_endpoint,
                "health_endpoint": self.health_endpoint,
                "tools_endpoint": self.tools_endpoint,
                "context_endpoint": self.context_endpoint,
                "tool_execution": "julia_managed",
            },
            feature_flags={
                "supports_runtime_tools": True,
                "supports_connector_protocol": True,
                "requires_remote_runtime": True,
            },
            metadata={
                "display_name": self.label,
                "supports_streaming": False,
                "supports_tool_calling": True,
                "secret_fields": list(self.secret_fields),
                "native_implementation": True,
                "connector_protocol": self.connector_protocol,
            },
        )

    def describe_adapter(self) -> Dict[str, Any]:
        manifest = self.get_manifest().to_dict()
        manifest["display_name"] = self.label
        manifest["supports_streaming"] = False
        manifest["supports_tool_calling"] = True
        return manifest

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(settings or {})
        validated: Dict[str, Any] = {}
        for key in ("profile", "settings_ref", "adapter_ref", "api_key"):
            if key in payload:
                validated[key] = str(payload.get(key) or "").strip()
        if "engine_url" in payload:
            engine_url = str(payload.get("engine_url") or "").strip()
            if engine_url:
                validate_http_url(engine_url)
            validated["engine_url"] = engine_url
        if "timeout_seconds" in payload:
            timeout_seconds = int(payload.get("timeout_seconds") or 0)
            if timeout_seconds < 1:
                raise ValueError("timeout_seconds must be >= 1")
            validated["timeout_seconds"] = timeout_seconds
        if "max_round_trips" in payload:
            max_round_trips = int(payload.get("max_round_trips") or 0)
            if max_round_trips < 1 or max_round_trips > 12:
                raise ValueError("max_round_trips must be between 1 and 12")
            validated["max_round_trips"] = max_round_trips
        return {"validated": True, "settings": validated}

    def get_health(self) -> AdapterHealth:
        engine_url = self._engine_url()
        if engine_url is None:
            return AdapterHealth(
                ok=False,
                status="misconfigured",
                details={
                    "adapter": self.adapter,
                    "reason": "engine_url is required",
                },
            )
        try:
            payload = self._request_json("GET", self.health_endpoint, {})
        except ValueError as exc:
            return AdapterHealth(
                ok=False,
                status="misconfigured",
                details={"adapter": self.adapter, "error": str(exc)},
            )
        except PermissionError as exc:
            return AdapterHealth(
                ok=False,
                status="unauthorized",
                details={"adapter": self.adapter, "error": str(exc)},
            )
        except RuntimeError as exc:
            return AdapterHealth(
                ok=False,
                status="disconnected",
                details={"adapter": self.adapter, "error": str(exc)},
            )

        ok = bool(payload.get("ok", True))
        status = _normalize_status(payload.get("status"), ok=ok)
        details = _mapping_to_dict(payload.get("details"))
        details.setdefault("adapter", self.adapter)
        details.setdefault("engine_url", engine_url)
        return AdapterHealth(ok=ok, status=status, details=details)

    def healthcheck(self) -> Dict[str, Any]:
        return self.get_health().to_dict()

    def respond(self, query: str, context: Any) -> Any:
        cleaned = " ".join(str(query).split())
        if not cleaned:
            return self._build_output(
                response="Please share what you want the external agent to do.",
                steps=[],
                tags=["external"],
            )

        turn_context = self._serialize_turn_context(context)
        workspace_context = self._workspace_context()
        tools = self._tool_schemas()
        steps: List[Dict[str, Any]] = []
        endpoint = self.response_endpoint
        payload: Dict[str, Any] = {
            "query": cleaned,
            "context": turn_context,
            "workspace_context": workspace_context,
            "tools": tools,
            "adapter": {
                "adapter_id": self.adapter,
                "settings_ref": self._settings_ref(),
                "profile": self._profile(),
                "adapter_ref": self._adapter_ref(),
            },
        }
        max_round_trips = self._max_round_trips()
        last_decision: ExternalDecision | None = None

        for _round_trip in range(max_round_trips):
            decision = self._normalize_decision(
                self._request_json("POST", endpoint, payload)
            )
            last_decision = decision
            if decision.response:
                return self._build_output(
                    response=decision.response,
                    steps=steps,
                    tags=decision.tags or ["external"],
                    clarifying_questions=decision.clarifying_questions,
                    model_used=decision.model_used or "external",
                )

            if not decision.tool_calls:
                break

            observations: List[Dict[str, Any]] = []
            for call in decision.tool_calls:
                try:
                    result = self.run_tool(
                        call.name,
                        self._tool_call_arguments_for_context(call, context),
                    )
                    observations.append(
                        {
                            "tool_name": call.name,
                            "result": _serialize_value(result),
                            "success": True,
                            "error": "",
                        }
                    )
                except Exception as exc:
                    observations.append(
                        {
                            "tool_name": call.name,
                            "result": None,
                            "success": False,
                            "error": str(exc),
                        }
                    )

            steps.append(
                {
                    "thought": decision.thought,
                    "tool_calls": [
                        {"name": call.name, "arguments": dict(call.arguments)}
                        for call in decision.tool_calls
                    ],
                    "observations": observations,
                }
            )
            payload = {
                "query": cleaned,
                "context": turn_context,
                "workspace_context": workspace_context,
                "tools": tools,
                "steps": steps,
                "observations": observations,
                "adapter": {
                    "adapter_id": self.adapter,
                    "settings_ref": self._settings_ref(),
                    "profile": self._profile(),
                    "adapter_ref": self._adapter_ref(),
                },
            }
            endpoint = self.tool_call_endpoint

        if last_decision is not None and last_decision.response:
            return self._build_output(
                response=last_decision.response,
                steps=steps,
                tags=last_decision.tags or ["external"],
                clarifying_questions=last_decision.clarifying_questions,
                model_used=last_decision.model_used or "external",
            )
        raise RuntimeError(
            f"External adapter '{self.adapter}' did not return a final response "
            f"within {max_round_trips} round trips."
        )

    def _normalize_decision(self, payload: Dict[str, Any]) -> ExternalDecision:
        tool_calls: List[ExternalToolCall] = []
        raw_tool_calls = payload.get("tool_calls")
        if isinstance(raw_tool_calls, list):
            for item in raw_tool_calls:
                if not isinstance(item, Mapping):
                    continue
                name = _optional_text(item.get("name"))
                if name is None:
                    continue
                arguments = _mapping_to_dict(
                    item.get("arguments")
                    if item.get("arguments") is not None
                    else item.get("args")
                )
                tool_calls.append(ExternalToolCall(name=name, arguments=arguments))
        response = (
            _optional_text(payload.get("response"))
            or _optional_text(payload.get("final_response"))
            or _optional_text(payload.get("message"))
            or _optional_text(payload.get("content"))
            or ""
        )
        clarifying_questions = [
            str(item).strip()
            for item in payload.get("clarifying_questions", [])
            if str(item).strip()
        ]
        tags = [str(item).strip() for item in payload.get("tags", []) if str(item).strip()]
        return ExternalDecision(
            response=response,
            thought=str(payload.get("thought") or ""),
            tool_calls=tool_calls,
            clarifying_questions=clarifying_questions,
            tags=tags,
            model_used=str(payload.get("model_used") or payload.get("model") or ""),
            raw=dict(payload),
        )

    def _request_json(
        self,
        method: str,
        path: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        engine_url = self._engine_url()
        if engine_url is None:
            raise ValueError("engine_url is required")
        url = urljoin(f"{engine_url.rstrip('/')}/", path.lstrip("/"))
        timeout_seconds = self._timeout_seconds()
        headers = self._request_headers()
        body_payload = _serialize_value(payload)

        try:
            if self._transport is not None:
                response = self._transport(
                    str(method).upper(),
                    url,
                    _mapping_to_dict(body_payload),
                    headers,
                    float(timeout_seconds),
                )
            else:
                data = None
                if str(method).upper() != "GET" or body_payload:
                    data = json.dumps(body_payload, ensure_ascii=True).encode("utf-8")
                raw = fetch_url_bytes(
                    url,
                    method=str(method).upper(),
                    headers=headers,
                    data=data,
                    timeout=float(timeout_seconds),
                )
                response = json.loads(raw.body.decode("utf-8") or "{}")
        except HttpRequestError as exc:
            message = exc.reason or f"HTTP {exc.status}"
            if exc.status in {401, 403}:
                raise PermissionError(message) from exc
            raise RuntimeError(message) from exc
        except PermissionError:
            raise
        except ValueError:
            raise
        except OSError as exc:
            raise RuntimeError(str(exc)) from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError("External adapter returned invalid JSON.") from exc

        if not isinstance(response, Mapping):
            raise RuntimeError("External adapter returned a non-object JSON payload.")
        return dict(response)

    def _engine_url(self) -> Optional[str]:
        engine_url = _optional_text(self._settings.get("engine_url"))
        if engine_url is not None:
            validate_http_url(engine_url)
            return engine_url
        adapter_ref = _optional_text(self._settings.get("adapter_ref")) or _optional_text(
            self._adapter_reference.adapter_ref
        )
        if adapter_ref is not None:
            try:
                validate_http_url(adapter_ref)
            except ValueError:
                return None
            return adapter_ref
        return None

    def _timeout_seconds(self) -> int:
        try:
            timeout_seconds = int(
                self._settings.get("timeout_seconds", self.default_timeout_seconds) or 0
            )
        except Exception:
            timeout_seconds = self.default_timeout_seconds
        return max(1, timeout_seconds)

    def _max_round_trips(self) -> int:
        try:
            round_trips = int(
                self._settings.get("max_round_trips", self.default_max_round_trips) or 0
            )
        except Exception:
            round_trips = self.default_max_round_trips
        return max(1, min(round_trips, 12))

    def _settings_ref(self) -> Optional[str]:
        return _optional_text(self._settings.get("settings_ref")) or _optional_text(
            self._adapter_reference.settings_ref
        )

    def _profile(self) -> Optional[str]:
        return _optional_text(self._settings.get("profile")) or _optional_text(
            self._adapter_reference.profile
        )

    def _adapter_ref(self) -> Optional[str]:
        return _optional_text(self._settings.get("adapter_ref")) or _optional_text(
            self._adapter_reference.adapter_ref
        )

    def _request_headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/json"}
        token = _optional_text(self._settings.get("api_key"))
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if self._settings_ref() is not None:
            headers["X-Julia-Settings-Ref"] = str(self._settings_ref())
        if self._profile() is not None:
            headers["X-Julia-Adapter-Profile"] = str(self._profile())
        return headers

    def _tool_schemas(self) -> List[Dict[str, Any]]:
        tool_manager = self._runtime_bindings.get("tool_manager")
        getter = getattr(tool_manager, "get_tool_schemas", None)
        if not callable(getter):
            return []
        payload = getter()
        if not isinstance(payload, list):
            return []
        return [_mapping_to_dict(item) for item in payload if isinstance(item, Mapping)]

    def _workspace_context(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"connector_protocol": self.connector_protocol}

        tool_manager = self._runtime_bindings.get("tool_manager")
        capability_getter = getattr(tool_manager, "get_capability_matrix", None)
        if callable(capability_getter):
            try:
                payload["capability_matrix"] = capability_getter(
                    tool_mode="function_calling",
                    allow_custom_tests=False,
                    include_viewport=False,
                    surface="external_adapter",
                )
            except Exception:
                payload["capability_matrix"] = {}

        view_manager = self._runtime_bindings.get("view_manager")
        capture_view_state = getattr(view_manager, "capture_active_view_state", None)
        if callable(capture_view_state):
            try:
                payload["view_state"] = capture_view_state(include_transient=False)
            except Exception:
                payload["view_state"] = {}

        context_store = self._runtime_bindings.get("context_store")
        if context_store is not None:
            for key, method_name in (
                ("saved_views_count", "list_saved_views"),
                ("files_count", "list_file_records"),
                ("visions_count", "list_vision_records"),
            ):
                getter = getattr(context_store, method_name, None)
                if not callable(getter):
                    continue
                try:
                    rows = getter(limit=200)
                except TypeError:
                    rows = getter()
                except Exception:
                    continue
                if isinstance(rows, list):
                    payload[key] = len(rows)

        payload["tool_count"] = len(self._tool_schemas())
        return payload

    def _serialize_turn_context(self, context: Any) -> Dict[str, Any]:
        payload = _serialize_value(context)
        return _mapping_to_dict(payload)

    def _build_output(
        self,
        *,
        response: str,
        steps: List[Dict[str, Any]],
        tags: List[str],
        clarifying_questions: List[str] | None = None,
        model_used: str = "",
    ) -> Any:
        try:
            from ..react.runtime_agent import AgentOutput

            return AgentOutput(
                response=response,
                clarifying_questions=list(clarifying_questions or []),
                tags=list(tags),
                steps=list(steps),
                model_used=model_used,
            )
        except Exception:
            return {
                "response": response,
                "clarifying_questions": list(clarifying_questions or []),
                "tags": list(tags),
                "steps": list(steps),
                "model_used": model_used,
            }


__all__ = [
    "BaseExternalAdapter",
    "ExternalDecision",
    "ExternalToolCall",
]
