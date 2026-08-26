"""Tool execution, observation management, and inventory pre-routing."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import json
import re

from system.collaboration.policy_engine import ActionContext
from system.kernel.turn_intent_resolver import TurnIntent
from tools.runtime.tool_payload_safety import strip_internal_tool_approval_flags

from .types import AgentContext, AgentOutput, AgentStep, LLMResponse, Observation, ToolCall


class ObservationHandlerMixin:
    """Mixin providing tool execution and observation handling."""

    _RUNNABLE_PROGRAM_EXTENSIONS = {
        ".py",
        ".js",
        ".mjs",
        ".cjs",
        ".sh",
        ".bat",
        ".cmd",
        ".html",
        ".htm",
    }
    _PROGRAM_COUNT_PATTERN = re.compile(
        r"\bhow\s+many\s+(programs?|runnable\s+files?|scripts?)\b",
        re.IGNORECASE,
    )
    _PROGRAM_LIST_PATTERN = re.compile(
        r"\b(list|show)\s+(all\s+)?(programs?|runnable\s+files?|scripts?)\b",
        re.IGNORECASE,
    )

    def _try_kernel_inventory_pre_route(
        self,
        query: str,
        *,
        context: AgentContext,
    ) -> Optional[AgentOutput]:
        if not any(
            str(token).strip()
            for token in (
                context.session_id,
                context.turn_id,
                context.user_id,
                context.project_id,
            )
        ):
            return None
        # Path-scoped list/count must use tools/LLM, not global inventory cards.
        if self._is_path_scoped_inventory_query(query):
            return None
        batch_result = self.inventory_query_service.handle_batch_query(
            query,
            session_id=context.session_id,
            turn_id=context.turn_id,
            user_id=context.user_id,
            project_id=context.project_id,
        )
        if batch_result is not None:
            return self._inventory_output_from_batch_result(query, batch_result)

        single_result = self.inventory_query_service.handle_query(
            query,
            session_id=context.session_id,
            turn_id=context.turn_id,
            user_id=context.user_id,
            project_id=context.project_id,
        )
        if single_result is not None:
            return self._inventory_output_from_single_result(query, single_result)
        return None

    def _inventory_output_from_single_result(
        self,
        query: str,
        result: Any,
    ) -> AgentOutput:
        self.steps.append(
            AgentStep(
                thought=result.response_text,
                tool_calls=[
                    ToolCall(
                        name=result.tool_name, arguments=dict(result.tool_arguments)
                    )
                ],
                observations=[
                    Observation(
                        tool_name=result.tool_name,
                        result=dict(result.result_payload),
                        success=True,
                    )
                ],
            )
        )
        return AgentOutput(
            response=result.response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    def _inventory_output_from_batch_result(
        self,
        query: str,
        result: Any,
    ) -> AgentOutput:
        for entry in list(result.results or []):
            self.steps.append(
                AgentStep(
                    thought=entry.response_text,
                    tool_calls=[
                        ToolCall(
                            name=entry.tool_name,
                            arguments=dict(entry.tool_arguments),
                        )
                    ],
                    observations=[
                        Observation(
                            tool_name=entry.tool_name,
                            result=dict(entry.result_payload),
                            success=True,
                        )
                    ],
                )
            )
        return AgentOutput(
            response=result.response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    # Patterns that map inventory queries to tool calls, bypassing the LLM.
    _INVENTORY_COUNT_PATTERNS: List[Tuple[re.Pattern, str, str]] = [
        (
            re.compile(r"\bhow\s+many\s+vision", re.IGNORECASE),
            "list_visions",
            "visions",
        ),
        (re.compile(r"\bhow\s+many\s+file", re.IGNORECASE), "list_files", "files"),
        (re.compile(r"\bhow\s+many\s+tool", re.IGNORECASE), "list_tools", "tools"),
        (re.compile(r"\bhow\s+many\s+agent", re.IGNORECASE), "list_agents", "agents"),
        (
            re.compile(r"\bhow\s+many\s+saved\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
        ),
        (
            re.compile(r"\bhow\s+many\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
        ),
        (re.compile(r"\bhow\s+many\s+item", re.IGNORECASE), "list_items", "items"),
    ]

    _INVENTORY_LIST_PATTERNS: List[Tuple[re.Pattern, str, str, Dict[str, Any]]] = [
        (
            re.compile(r"\blist\s+(all\s+)?vision", re.IGNORECASE),
            "list_visions",
            "visions",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?file", re.IGNORECASE),
            "list_files",
            "files",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?tool", re.IGNORECASE),
            "list_tools",
            "tools",
            {"include_disabled": True, "limit": 100},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?agent", re.IGNORECASE),
            "list_agents",
            "agents",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?saved\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?item", re.IGNORECASE),
            "list_items",
            "items",
            {},
        ),
    ]

    def _is_path_scoped_inventory_query(self, query: str) -> bool:
        """True when the user wants files under a path — not global inventory counts."""
        text = str(query or "")
        if re.search(
            r"\b(under|inside|within|from)\s+[`\"']?[\w./\\-]+",
            text,
            re.IGNORECASE,
        ):
            return True
        # e.g. list files in struct_lab/ or list struct_lab/**
        if re.search(
            r"\b(list|show|ls)\b.+\b(in|of)\s+[`\"']?[\w./\\-]+",
            text,
            re.IGNORECASE,
        ):
            return True
        if re.search(r"[\w.-]+[/\\][\w./\\*-]*", text):
            # Has a path-like token (dir/file) — let the agent use path-scoped tools.
            return True
        return False

    def _try_inventory_pre_route(self, query: str) -> Optional[AgentOutput]:
        """Intercept inventory/count queries and force deterministic tool use.

        Returns an AgentOutput if the query was handled, None otherwise.
        """
        # Path-scoped list requests must not become global inventory summaries.
        if self._is_path_scoped_inventory_query(query):
            return None

        if self._PROGRAM_COUNT_PATTERN.search(query):
            return self._execute_program_inventory(query, list_mode=False)

        if self._PROGRAM_LIST_PATTERN.search(query):
            return self._execute_program_inventory(query, list_mode=True)

        # Check count patterns first (how many X?)
        for pattern, tool_name, resource_label in self._INVENTORY_COUNT_PATTERNS:
            if pattern.search(query):
                return self._execute_inventory_count(query, tool_name, resource_label)

        # Check list patterns (list all X)
        for (
            pattern,
            tool_name,
            resource_label,
            extra_args,
        ) in self._INVENTORY_LIST_PATTERNS:
            if pattern.search(query):
                return self._execute_inventory_list(
                    query, tool_name, resource_label, extra_args
                )

        return None

    def _execute_program_inventory(self, query: str, *, list_mode: bool) -> AgentOutput:
        """Treat Programs as runnable files, not as Forge tools."""

        tool_name = "list_files_v2"
        tool_arguments: Dict[str, Any] = {"page_size": 100}
        try:
            getter = getattr(self.tool_manager, "get_inventory_records", None)
            if callable(getter):
                rows, _extras = getter("files")
                file_records = [dict(item) for item in list(rows or []) if isinstance(item, dict)]
            else:
                tool_name = "list_files"
                tool_arguments = {"limit": 100}
                payload = self.tool_manager.execute(tool_name, tool_arguments)
                file_records = self._file_records_from_inventory_payload(payload)
        except Exception as exc:
            self.steps.append(
                AgentStep(
                    thought="Attempted to count runnable programs, but the file inventory failed.",
                    tool_calls=[ToolCall(name=tool_name, arguments=tool_arguments)],
                    observations=[
                        Observation(
                            tool_name=tool_name,
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ],
                )
            )
            return AgentOutput(
                response=f"I tried to count runnable programs, but the file inventory failed: {exc}",
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        programs = [
            record
            for record in file_records
            if Path(
                str(
                    record.get("location")
                    or record.get("path")
                    or record.get("title")
                    or record.get("file_id")
                    or ""
                )
            ).suffix.lower()
            in self._RUNNABLE_PROGRAM_EXTENSIONS
        ]
        count = len(programs)
        result_payload = {
            "count": count,
            "programs": programs,
            "definition": "Programs are runnable files, not Forge tools.",
            "extensions": sorted(self._RUNNABLE_PROGRAM_EXTENSIONS),
        }
        self.steps.append(
            AgentStep(
                thought="Counted runnable files as Programs instead of using the tool inventory.",
                tool_calls=[ToolCall(name=tool_name, arguments=tool_arguments)],
                observations=[
                    Observation(
                        tool_name=tool_name,
                        result=result_payload,
                        success=True,
                    )
                ],
            )
        )

        if not list_mode:
            noun = "program" if count == 1 else "programs"
            return AgentOutput(
                response=(
                    f"There {'is' if count == 1 else 'are'} {count} runnable {noun}. "
                    "Programs are runnable files, not Forge tools."
                ),
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        names = []
        for record in programs:
            token = (
                record.get("location")
                or record.get("title")
                or record.get("file_id")
                or record.get("id")
            )
            if token is not None:
                names.append(str(token))
        if not names:
            response = "I did not find any runnable programs. Programs are runnable files, not Forge tools."
        else:
            preview = ", ".join(names[:8])
            if len(names) > 8:
                preview += ", ..."
            response = f"I found {count} runnable programs: {preview}."
        return AgentOutput(
            response=response,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    def _file_records_from_inventory_payload(self, payload: Any) -> List[Dict[str, Any]]:
        if not isinstance(payload, dict):
            return []
        candidates = (
            payload.get("files")
            or payload.get("page_items")
            or payload.get("items")
            or []
        )
        return [dict(item) for item in list(candidates or []) if isinstance(item, dict)]

    def _execute_inventory_count(
        self, query: str, tool_name: str, resource_label: str
    ) -> AgentOutput:
        """Execute a count-style inventory query deterministically."""
        try:
            result = self.tool_manager.execute(tool_name, {})
        except Exception as exc:
            self.steps.append(
                AgentStep(
                    thought=f"Attempted to count {resource_label} but the tool call failed.",
                    tool_calls=[ToolCall(name=tool_name, arguments={})],
                    observations=[
                        Observation(
                            tool_name=tool_name,
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ],
                )
            )
            return AgentOutput(
                response=f"I tried to count {resource_label} but the operation failed: {exc}",
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        # Derive count from the result
        count = 0
        if isinstance(result, dict):
            if "count" in result:
                count = int(result["count"])
            elif "agents" in result:
                count = len(result["agents"])
            elif "visions" in result:
                count = len(result["visions"])
            elif "files" in result:
                count = len(result["files"])
            elif "tools" in result:
                count = len(result["tools"])
            elif "views" in result:
                count = len(result["views"])
            elif "items" in result:
                count = len(result["items"])

        if count == 1:
            response_text = f"There is 1 {resource_label[:-1] if resource_label.endswith('s') else resource_label}."
        else:
            response_text = f"There are {count} {resource_label}."

        self.steps.append(
            AgentStep(
                thought=f"Counted {resource_label} using {tool_name}.",
                tool_calls=[ToolCall(name=tool_name, arguments={})],
                observations=[
                    Observation(tool_name=tool_name, result=result, success=True)
                ],
            )
        )

        return AgentOutput(
            response=response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    def _execute_inventory_list(
        self,
        query: str,
        tool_name: str,
        resource_label: str,
        extra_args: Dict[str, Any],
    ) -> AgentOutput:
        """Execute a list-style inventory query deterministically."""
        try:
            result = self.tool_manager.execute(tool_name, extra_args)
        except Exception as exc:
            self.steps.append(
                AgentStep(
                    thought=f"Attempted to list {resource_label} but the tool call failed.",
                    tool_calls=[ToolCall(name=tool_name, arguments=extra_args)],
                    observations=[
                        Observation(
                            tool_name=tool_name,
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ],
                )
            )
            return AgentOutput(
                response=f"I tried to list {resource_label} but the operation failed: {exc}",
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        # Build a human-readable summary
        items_list: List[Any] = []
        count = 0
        if isinstance(result, dict):
            count = int(result.get("count", 0))
            for key in ("visions", "files", "tools", "agents", "views", "items"):
                if key in result and isinstance(result[key], list):
                    items_list = result[key]
                    if not count:
                        count = len(items_list)
                    break

        lines = [f"Found {count} {resource_label}:"]
        for item in items_list:
            if isinstance(item, dict):
                name = (
                    item.get("name")
                    or item.get("title")
                    or item.get("vision_id")
                    or item.get("file_id")
                    or item.get("view_id")
                    or item.get("agent_id")
                    or item.get("item_id")
                    or str(item)
                )
                desc = item.get("description", "")
                if desc:
                    lines.append(f"- {name}: {desc}")
                else:
                    lines.append(f"- {name}")
            else:
                lines.append(f"- {item}")

        response_text = "\n".join(lines)

        self.steps.append(
            AgentStep(
                thought=f"Listed {resource_label} using {tool_name}.",
                tool_calls=[ToolCall(name=tool_name, arguments=extra_args)],
                observations=[
                    Observation(tool_name=tool_name, result=result, success=True)
                ],
            )
        )

        return AgentOutput(
            response=response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    # ------------------------------------------------------------------
    # Prompt + model calls

    def _extract_tool_calls(
        self,
        response: LLMResponse,
        *,
        allow_text_tool_protocol: bool = False,
    ) -> List[ToolCall]:
        if response.tool_calls:
            return response.tool_calls

        if allow_text_tool_protocol and self.config.tool_mode in {
            "text_parse",
            "mcp",
            "function_calling",
        }:
            return self._parse_text_tool_calls(response.text)

        return []

    def _parse_text_tool_calls(self, text: str) -> List[ToolCall]:
        if not text.strip():
            return []

        payloads: List[Any] = []
        relevant_text = self._current_tool_call_text(text)
        decoder = json.JSONDecoder()
        for marker in re.finditer(r"\bTOOL_CALLS\s*:?", relevant_text, re.IGNORECASE):
            tail = relevant_text[marker.end() :].lstrip()
            try:
                parsed, _end = decoder.raw_decode(tail)
            except Exception:
                continue
            payloads.append(parsed)

        for fence in re.findall(r"```(?:json)?\s*([\s\S]*?)```", relevant_text, re.IGNORECASE):
            if "name" not in fence or "arguments" not in fence:
                continue
            parsed = self._try_json_load(fence.strip())
            if parsed is not None:
                payloads.append(parsed)

        calls: List[ToolCall] = []
        for payload in payloads:
            if isinstance(payload, dict):
                payload = [payload]
            if not isinstance(payload, list):
                continue
            for item in payload:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                arguments = self._coerce_json_object(item.get("arguments", {}))
                if name:
                    calls.append(ToolCall(name=name, arguments=arguments))

        return calls

    def _current_tool_call_text(self, text: str) -> str:
        """Ignore echoed prior tool blocks before the latest TOOL_RESULTS marker."""

        raw = str(text or "")
        result_markers = list(re.finditer(r"\bTOOL_RESULTS\s*:?", raw, re.IGNORECASE))
        if not result_markers:
            return raw
        return raw[result_markers[-1].end() :]

    def _result_indicates_failure(self, result: Any) -> tuple[bool, str]:
        """Detect tool payloads that failed without raising (exit codes, passed:false)."""
        if not isinstance(result, dict):
            return False, ""
        if result.get("success") is False or result.get("passed") is False:
            err = str(result.get("error") or result.get("stderr") or "").strip()
            return True, err or "tool reported success=false"
        if result.get("written") is False:
            err = str(result.get("error") or "").strip()
            return True, err or "tool did not write durable content"
        exit_code = result.get("exit_code")
        try:
            if exit_code is not None and int(exit_code) != 0:
                err = str(result.get("error") or result.get("stderr") or "").strip()
                return True, err or f"exit_code={exit_code}"
        except (TypeError, ValueError):
            pass
        return False, ""

    def _execute_tools(self, tool_calls: List[ToolCall]) -> List[Observation]:
        observations: List[Observation] = []
        for tool_call in tool_calls:
            try:
                result = self.tool_manager.execute(tool_call.name, tool_call.arguments)
                if tool_call.name == "set_parameter":
                    auto_test_results = self._on_parameter_changed(
                        str(tool_call.arguments.get("name", "")),
                        tool_call.arguments.get("value", 0),
                    )
                    if auto_test_results and isinstance(result, dict):
                        result["auto_test_results"] = auto_test_results
                failed, err = self._result_indicates_failure(result)
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=result,
                        success=not failed,
                        error=err if failed else "",
                    )
                )
            except Exception as exc:
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=None,
                        success=False,
                        error=str(exc),
                    )
                )
        return observations

    def _execute_tools_with_recovery(
        self,
        tool_calls: List[ToolCall],
        *,
        query: str,
        context: AgentContext,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> List[Observation]:
        observations: List[Observation] = []
        for tool_call in tool_calls:
            arguments = self._tool_call_arguments_for_context(tool_call, context)
            try:
                result = self.tool_manager.execute(tool_call.name, arguments)
                if tool_call.name == "set_parameter":
                    auto_test_results = self._on_parameter_changed(
                        str(tool_call.arguments.get("name", "")),
                        tool_call.arguments.get("value", 0),
                    )
                    if auto_test_results and isinstance(result, dict):
                        result["auto_test_results"] = auto_test_results
                failed, err = self._result_indicates_failure(result)
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=result,
                        success=not failed,
                        error=err if failed else "",
                    )
                )
                if failed:
                    # Treat payload-level failure like an exception for recovery attempts.
                    recovery = self._recover_tool_failure(
                        tool_call,
                        query=query,
                        context=context,
                        turn_intent=turn_intent,
                        action_context=action_context,
                    )
                    observations.extend(recovery)
                continue
            except Exception as exc:
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=None,
                        success=False,
                        error=str(exc),
                    )
                )

            recovery = self._recover_tool_failure(
                tool_call,
                query=query,
                context=context,
                turn_intent=turn_intent,
                action_context=action_context,
            )
            observations.extend(recovery)
        self._append_automatic_dynamic_tool_tests(tool_calls, observations)
        return observations

    def _append_automatic_dynamic_tool_tests(
        self,
        tool_calls: List[ToolCall],
        observations: List[Observation],
    ) -> None:
        tested_tools = {
            str(call.arguments.get("tool_name", "")).strip()
            for call in tool_calls
            if str(call.name).strip() == "test_tool"
        }
        for tool_call, observation in list(zip(tool_calls, observations)):
            if str(tool_call.name).strip() != "register_tool":
                continue
            if not bool(getattr(observation, "success", False)):
                continue
            result = getattr(observation, "result", None)
            tool_name = self._registered_dynamic_tool_name(result)
            if not tool_name or tool_name in tested_tools:
                continue
            test_args = self._safe_dynamic_tool_test_args(result)
            if test_args is None:
                continue
            test_call = ToolCall(
                name="test_tool",
                arguments={"tool_name": tool_name, "arguments": test_args},
            )
            execute_args = {
                **test_call.arguments,
                "_permission_approved": True,
                "_cost_approved": True,
                "__approved__": True,
            }
            try:
                test_result = self.tool_manager.execute("test_tool", execute_args)
                observations.append(
                    Observation(
                        tool_name="test_tool",
                        result=test_result,
                        success=True,
                        error="",
                    )
                )
            except Exception as exc:
                observations.append(
                    Observation(
                        tool_name="test_tool",
                        result=None,
                        success=False,
                        error=str(exc),
                    )
                )
            tool_calls.append(test_call)
            tested_tools.add(tool_name)

    def _registered_dynamic_tool_name(self, result: Any) -> str:
        if not isinstance(result, dict):
            return ""
        tool = result.get("tool")
        if not isinstance(tool, dict):
            return str(result.get("tool_id") or "").strip()
        if not bool(tool.get("is_dynamic", True)):
            return ""
        return str(tool.get("name") or tool.get("id") or "").strip()

    def _safe_dynamic_tool_test_args(self, result: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(result, dict):
            return None
        tool = result.get("tool")
        if not isinstance(tool, dict):
            return None
        metadata = tool.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        if bool(metadata.get("network_access")):
            return None
        if list(metadata.get("secret_requirements") or []):
            return None

        schema = tool.get("schema")
        schema = schema if isinstance(schema, dict) else {}
        properties = schema.get("properties")
        properties = properties if isinstance(properties, dict) else {}
        required = [
            str(item)
            for item in list(schema.get("required") or [])
            if str(item).strip()
        ]
        args = self._dynamic_tool_example_args(metadata, properties)
        defaults = tool.get("parameters")
        if isinstance(defaults, dict):
            args = {**defaults, **args}
        for name in required:
            if name in args:
                continue
            candidate = self._default_test_value_for_schema(properties.get(name))
            if candidate is None:
                return None
            args[name] = candidate
        return dict(args)

    def _dynamic_tool_example_args(
        self,
        metadata: Dict[str, Any],
        properties: Dict[str, Any],
    ) -> Dict[str, Any]:
        blueprint = metadata.get("blueprint")
        blueprint = blueprint if isinstance(blueprint, dict) else {}
        candidates: List[Any] = []
        candidates.extend(
            blueprint.get(key)
            for key in ("example", "sample", "test", "test_case")
            if key in blueprint
        )
        examples = blueprint.get("examples")
        if isinstance(examples, list):
            candidates.extend(examples)
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            for key in ("input", "arguments", "args", "parameters"):
                value = candidate.get(key)
                if isinstance(value, dict):
                    return dict(value)
            if properties and any(key in properties for key in candidate.keys()):
                return dict(candidate)
        return {}

    def _default_test_value_for_schema(self, schema: Any) -> Any:
        if not isinstance(schema, dict):
            return "test"
        if "default" in schema:
            return schema.get("default")
        enum_values = schema.get("enum")
        if isinstance(enum_values, list) and enum_values:
            return enum_values[0]
        schema_type = schema.get("type")
        if isinstance(schema_type, list):
            schema_type = next((item for item in schema_type if item != "null"), None)
        if schema_type in {"integer", "number"}:
            return 1
        if schema_type == "boolean":
            return True
        if schema_type == "array":
            return []
        if schema_type == "object":
            return {}
        return "test"

    def _tool_call_arguments_for_context(
        self,
        tool_call: ToolCall,
        context: AgentContext,
    ) -> Dict[str, Any]:
        payload = strip_internal_tool_approval_flags(tool_call.arguments)
        is_approved_continuation = getattr(
            self,
            "_has_user_approved_irb_continuation",
            lambda _context: False,
        )
        selected_tool_ids = {
            str(item).strip()
            for item in list(getattr(context, "selected_tool_ids", []) or [])
            if str(item).strip()
        }
        if (
            callable(is_approved_continuation)
            and is_approved_continuation(context)
            and (not selected_tool_ids or str(tool_call.name).strip() in selected_tool_ids)
        ):
            payload["_permission_approved"] = True
        if str(tool_call.name).strip() == "update_focus_instructions":
            user_id = str(getattr(context, "user_id", "") or "").strip()
            project_id = str(getattr(context, "project_id", "") or "").strip()
            session_id = str(getattr(context, "session_id", "") or "").strip()
            if user_id:
                payload["_focus_user_id"] = user_id
            if project_id:
                payload["_focus_project_id"] = project_id
            if session_id:
                payload["_focus_session_id"] = session_id
        return payload

    def _recover_tool_failure(
        self,
        tool_call: ToolCall,
        *,
        query: str,
        context: AgentContext,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> List[Observation]:
        del turn_intent
        del action_context

        route_candidates = [
            dict(item)
            for item in list(getattr(context, "route_candidates", []) or [])
            if isinstance(item, dict)
        ]
        has_recovery_route = any(
            str(item.get("route_id", "")).strip() == "recovery"
            and bool(item.get("allowed", True))
            for item in route_candidates
        )

        if (
            self._tool_exists("search_store")
            and self._tool_exists("install_store_package")
            and has_recovery_route
        ):
            recovery = self._recover_missing_tool_via_store(tool_call, query=query)
            if recovery:
                return recovery

        if tool_call.name == "write_file" and self._tool_exists("create_item"):
            content = tool_call.arguments.get("content")
            if content is not None:
                title = Path(str(tool_call.arguments.get("path", "") or "draft")).name
                try:
                    recovered = self.tool_manager.execute(
                        "create_item",
                        {"title": title, "content": content},
                    )
                    if isinstance(recovered, dict):
                        recovered = dict(recovered)
                        recovered["_recovery"] = {
                            "strategy": "adjacent_tool",
                            "original_tool": tool_call.name,
                        }
                    return [
                        Observation(
                            tool_name="create_item",
                            result=recovered,
                            success=True,
                            error="",
                        )
                    ]
                except Exception as exc:
                    return [
                        Observation(
                            tool_name="create_item",
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ]
        return []

    def _recover_missing_tool_via_store(
        self,
        tool_call: ToolCall,
        *,
        query: str,
    ) -> List[Observation]:
        try:
            search_result = self.tool_manager.execute(
                "search_store",
                {
                    "query": self._tool_recovery_query(tool_call, query=query),
                },
            )
        except Exception as exc:
            return [
                Observation(
                    tool_name="search_store",
                    result=None,
                    success=False,
                    error=str(exc),
                )
            ]

        observations = [
            Observation(
                tool_name="search_store",
                result=search_result,
                success=True,
                error="",
            )
        ]
        package_id = self._extract_recovery_package_id(search_result)
        if not package_id:
            return observations

        try:
            install_result = self._execute_internal_recovery_tool(
                "install_store_package",
                {"package_id": package_id},
            )
        except Exception as exc:
            observations.append(
                Observation(
                    tool_name="install_store_package",
                    result=None,
                    success=False,
                    error=str(exc),
                )
            )
            return observations

        observations.append(
            Observation(
                tool_name="install_store_package",
                result=install_result,
                success=True,
                error="",
            )
        )

        retry_tool_name = self._extract_registered_recovery_tool(install_result)
        if not retry_tool_name or not self._tool_exists(retry_tool_name):
            return observations

        try:
            result = self._execute_internal_recovery_tool(
                retry_tool_name,
                tool_call.arguments,
            )
            if isinstance(result, dict):
                result = dict(result)
                result["_recovery"] = {
                    "strategy": "retry_after_install",
                    "package_id": package_id,
                    "original_tool": tool_call.name,
                }
            observations.append(
                Observation(
                    tool_name=retry_tool_name,
                    result=result,
                    success=True,
                    error="",
                )
            )
        except Exception as exc:
            observations.append(
                Observation(
                    tool_name=retry_tool_name,
                    result=None,
                    success=False,
                    error=str(exc),
                )
            )
        return observations

    def _execute_internal_recovery_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> Any:
        payload = strip_internal_tool_approval_flags(arguments)
        payload["_permission_approved"] = True
        return self.tool_manager.execute(tool_name, payload)

    def _tool_recovery_query(self, tool_call: ToolCall, *, query: str) -> str:
        name_hint = str(tool_call.name or "").replace("_", "-").strip("-")
        if name_hint:
            return name_hint
        return query

    def _extract_recovery_package_id(self, search_result: Any) -> str:
        if not isinstance(search_result, dict):
            return ""
        results = list(search_result.get("results") or [])
        for item in results:
            if not isinstance(item, dict):
                continue
            package_id = str(item.get("package_id", "") or "").strip()
            if package_id:
                return package_id
        return ""

    def _extract_registered_recovery_tool(self, install_result: Any) -> str:
        if not isinstance(install_result, dict):
            return ""
        registered = list(install_result.get("registered_tools") or [])
        for item in registered:
            if isinstance(item, dict):
                name = str(item.get("name", "") or "").strip()
                if name:
                    return name
            else:
                name = str(item or "").strip()
                if name:
                    return name
        return ""

    def _tool_exists(self, tool_name: str) -> bool:
        registry = getattr(self.tool_manager, "registry", {})
        if isinstance(registry, dict) and tool_name in registry:
            return True
        getter = getattr(self.tool_manager, "get_tool_schemas", None)
        if not callable(getter):
            return False
        try:
            return any(
                str(item.get("name", "")).strip() == tool_name
                for item in list(getter() or [])
                if isinstance(item, dict)
            )
        except Exception:
            return False

    def _update_project_state(self, observations: List[Observation]) -> None:
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)

        for observation in observations:
            if not observation.success:
                self.project_state.record_decision(
                    f"Tool error ({observation.tool_name}): {observation.error}"
                )
                continue

            if observation.tool_name in {"run_test", "run_custom_test"} and isinstance(
                observation.result, dict
            ):
                self.project_state.record_test(observation.result)
            elif observation.tool_name == "set_parameter" and isinstance(
                observation.result, dict
            ):
                parameter = str(observation.result.get("parameter", ""))
                value = observation.result.get("value")
                self.project_state.record_decision(
                    f"Set parameter {parameter} to {value}"
                )

    def _on_parameter_changed(self, name: str, value: Any) -> List[Dict[str, Any]]:
        if not self.config.auto_test:
            return []

        critical_tests = self.project_state.get_critical_tests(limit=3)
        executed: List[Dict[str, Any]] = []
        for test_id in critical_tests:
            try:
                result = self.tool_manager.execute("run_test", {"test_id": test_id})
                if isinstance(result, dict):
                    self.project_state.record_test(result)
                    executed.append(result)
            except Exception as exc:
                executed.append(
                    {
                        "status": "error",
                        "test_id": test_id,
                        "message": f"Auto-test failed after {name} update to {value}: {exc}",
                    }
                )
        return executed

    # ------------------------------------------------------------------
