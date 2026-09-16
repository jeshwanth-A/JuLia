"""Core ReAct loop, provider compatibility, multimodal handling, and output shaping."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import json
import os
import re
import time

import requests

from agents.providers.credential_resolver import (
    bind_provider_runtime_scope,
    normalize_provider_id,
    read_auth_state as _read_opencode_auth_state,
    refresh_openai_oauth as _refresh_openai_oauth_state,
    reset_provider_runtime_scope,
    resolve_provider_key as _resolve_workspace_provider_key,
)
from agents.providers.nvidia_provider import (
    GENERIC_OPENAI_COMPATIBLE_BASE_URLS,
    GENERIC_OPENAI_COMPATIBLE_DISPLAY_NAMES,
    NVIDIA_BASE_URL,
    NVIDIA_MODEL_PREFIXES,
    NVIDIA_MODELS,
    NVIDIA_MAX_COMPLETION_TOKENS,
    normalize_nvidia_model,
    nvidia_request_timeout_seconds,
    nvidia_safe_messages,
    nvidia_timeout_message,
    parse_openai_compatible_chat_response,
    provider_http_error_message,
)
from agents.providers.openai_provider import (
    OPENAI_CODEX_API_ENDPOINT,
    OPENAI_MODELS,
    codex_oauth_model_candidates,
    is_codex_oauth_unsupported_model_error,
)
from agents.providers.provider_registry import FALLBACK_CHAIN, LEGACY_REMOVED_MODELS
from agents.providers.tool_capabilities import (
    NATIVE_TOOLS,
    TEXT_TOOL_PROTOCOL,
    UNKNOWN,
    ProviderToolCapability,
    text_only_capability,
)
from system import CollaborationPolicy, TurnInjectionPayload
from system.collaboration.policy_engine import (
    ActionClassification,
    ActionContext,
    CollaborationPolicyEngine,
)
from system.contracts.runtime_axes_v1 import capability_selection_to_execution_mode
from system.kernel.http_client import HttpRequestError, fetch_url_bytes
from system.kernel.turn_intent_resolver import TurnClass, TurnIntent

from .types import (
    AgentContext,
    AgentOutput,
    AgentStep,
    LLMResponse,
    MULTIMODAL_UNSUPPORTED_ERROR_TOKENS,
    NAME_MEMORY_PATTERN,
    ToolCall,
    VISION_ENABLED_MODELS,
    VISUAL_ANALYSIS_QUERY_PATTERN,
    VISUAL_MUTATION_QUERY_PATTERN,
)


class ReactLoopMixin:
    """Mixin providing the main ReAct loop and provider compatibility methods."""

    _TOOL_CONTROL_MARKER_PATTERN = re.compile(
        r"\bTOOL_(?:CALLS|RESULTS)\s*:?",
        re.IGNORECASE,
    )
    _DYNAMIC_TOOL_CRUD_PATTERN = re.compile(
        r"\b(?:create|build|make|add|register|install|scaffold|wire|edit|update|"
        r"modify|delete|remove|drop|test)\b.{0,80}\btools?\b|"
        r"\btools?\b.{0,80}\b(?:create|build|make|add|register|install|scaffold|"
        r"wire|edit|update|modify|delete|remove|drop|test|crud)\b",
        re.IGNORECASE,
    )
    # Live / external lookup turns that should use web tools when available.
    _LIVE_LOOKUP_PATTERN = re.compile(
        r"\b("
        r"who won|match result|final score|live score|kickoff|fixture|"
        r"yesterday'?s (?:match|game|result)|today'?s (?:match|game|result)|"
        r"search (?:the )?web|web search|look(?:ing)? it up|look up|"
        r"latest news|current (?:price|weather|score)|what'?s the weather|"
        r"google\b|duckduckgo"
        r")\b|"
        r"\b(?:match|game|score|result)\b.{0,40}\b(?:yesterday|today|live|latest)\b|"
        r"\b(?:yesterday|today|live|latest)\b.{0,40}\b(?:match|game|score|result)\b",
        re.IGNORECASE,
    )
    # Progress-only prose that must never be shipped as a finished turn.
    _INTENT_PROGRESS_VERB_PATTERN = re.compile(
        r"\b("
        r"(?:i(?:'ll| will|'m going to| am going to)|gonna)\b|"
        r"check(?:ing)?|look(?:ing)?(?:\s+\w+){0,3}\s+up|search(?:ing)?|"
        r"fetch(?:ing)?|retry(?:ing)?|pull(?:ing)?|"
        r"find(?:ing)?|dig(?:ging)?|verify(?:ing)?|"
        r"inspect(?:ing)?|writ(?:e|ing)|creat(?:e|ing)|"
        r"one sec|one moment|hold on|"
        r"chesta|chestunna|teesukuntunna|pick chestunna|rastunna|rayadam|"
        r"continue here|try (?:that |it )?once more|try again|"
        r"format slipped|tool[- ]call format|running in (?:the )?background|"
        r"in the background|background (?:job|run|work)|"
        r"i(?:'ll| will) continue"
        r")\b",
        re.IGNORECASE,
    )
    _INTENT_RECOVERY_COPY_PATTERN = re.compile(
        r"\b("
        r"couldn't|could not|please try again|didn't finish cleanly|"
        r"workspace action cleanly|incomplete_agent_progress|missing_tool_calls|"
        r"couldn't complete that response cleanly|couldn't write the file"
        r")\b",
        re.IGNORECASE,
    )
    # Real finished answers only — do NOT match bare "here" ("continue here" is a punt).
    _INTENT_ANSWER_SIGNAL_PATTERN = re.compile(
        r"\b("
        r"final score|according to|here(?:'s| is) (?:the|what|my)|"
        r"found\b|created `|wrote `|saved `|completed successfully|"
        r"won\b|lost\b|beat\b|defeated\b|drew\b|draw\b"
        r")\b|"
        r"\b\d+\s*[-–:]\s*\d+\b",
        re.IGNORECASE,
    )
    # Explicit false-continuity / protocol-punt phrases from models.
    _FALSE_CONTINUITY_PATTERN = re.compile(
        r"("
        r"tool[- ]call format slipped|"
        r"format slipped|"
        r"try that once more|"
        r"try once more|"
        r"i(?:'ll| will) continue here|"
        r"continue here|"
        r"running in (?:the )?background|"
        r"in the background|"
        r"pick(?:ing)? (?:up )?(?:continuity|from last)|"
        r"last turn crash"
        r")",
        re.IGNORECASE,
    )
    # Workspace write intents including Telugu/Hinglish “rayi/write md”.
    _FILE_WRITE_INTENT_PATTERN = re.compile(
        r"("
        r"\b(?:write|create|save|draft|generate|emit|drop)\b.{0,80}"
        r"\b(?:file|prompt|markdown|\.md|report|notes?)\b|"
        r"\b(?:file|prompt|markdown|\.md|report|notes?)\b.{0,80}"
        r"\b(?:write|create|save|draft|generate)\b|"
        r"\b(?:rayi|raayi|rayyi|rayadam|raayadam|rayandi|raasi|raayi)\b|"
        r"reports[/\\].{0,80}\.md|"
        r"\breports\b.{0,40}\b(?:folder|dir|directory)\b.{0,40}\.md|"
        r"\.md\s+prompt|"
        r"prompt\s+(?:as\s+)?\.md"
        r")",
        re.IGNORECASE,
    )

    def _has_explicit_dynamic_tool_intent(self, query: str) -> bool:
        return bool(self._DYNAMIC_TOOL_CRUD_PATTERN.search(str(query or "")))

    def respond(self, query: str, context: AgentContext) -> AgentOutput:
        cleaned = " ".join(str(query).split())
        if not cleaned:
            return AgentOutput(
                response="Please share what you want to work on.",
                tags=["general"],
            )

        policy = None
        provenance = {}
        if context.personalization and isinstance(context.personalization, dict):
            try:
                payload = TurnInjectionPayload.from_mapping(context.personalization)
                policy = payload.collaboration_policy
                provenance = payload.merge_provenance
            except Exception:
                pass

        self.policy_engine = CollaborationPolicyEngine(
            policy=(policy or CollaborationPolicy()),
            merge_provenance=provenance,
        )

        self._last_deterministic_payload = None
        self._last_output_annotation = {}
        self.steps = []
        self.last_error = ""
        self._turn_input_tokens = 0
        self._turn_output_tokens = 0
        self.project_state.update_context_counts(
            context.attached_context_items,
            context.unresolved_vagueness_count,
        )
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        self.tool_manager.set_enabled_tools(self.config.enabled_tools)
        self.turn_intent_resolver.bind_runtime(tool_manager=self.tool_manager)

        if self.config.include_viewport and context.viewport_widget is not None:
            context.viewport_bytes = self.vision_context.capture_viewport(
                context.viewport_widget
            )
            if context.viewport_bytes:
                context.has_images = True

        turn_intent = self.turn_intent_resolver.resolve(cleaned, context=context)
        base_action_context = self._build_action_context(
            cleaned,
            context=context,
            turn_intent=turn_intent,
        )
        preflight_decision = self.policy_engine.evaluate(base_action_context)
        self._last_output_annotation = self._build_output_annotation(
            turn_intent=turn_intent,
            action_context=base_action_context,
            policy_decision=preflight_decision,
        )
        self._attach_memory_trace_annotation(context)
        user_approved_irb_continuation = self._has_user_approved_irb_continuation(
            context
        )
        work_mode = self._work_mode_from_context(context)
        plan_mode = work_mode == "plan"

        # --- Deterministic pre-routing for inventory queries ---
        inventory_result = self._try_kernel_inventory_pre_route(
            cleaned, context=context
        )
        if inventory_result is None:
            inventory_result = self._try_inventory_pre_route(cleaned)
        if inventory_result is not None:
            inventory_result.annotation = dict(self._last_output_annotation)
            self.memory.add_turn("user", cleaned)
            self.memory.add_turn("assistant", inventory_result.response)
            return inventory_result

        self.memory.add_turn("user", cleaned)

        if turn_intent.primary_class == TurnClass.META:
            final_text = self._deterministic_meta_response(cleaned, context=context)
            self.steps.append(
                AgentStep(
                    thought=final_text,
                    annotation=self._decision_annotation_payload(
                        preflight_decision,
                        turn_intent=turn_intent,
                        action_context=base_action_context,
                    ),
                )
            )
            self.memory.add_turn("assistant", final_text)
            return self._build_output(cleaned, final_text, "deterministic")

        if (
            preflight_decision.classification == ActionClassification.ASK
            and not user_approved_irb_continuation
        ):
            final_text = self._deterministic_confirmation_response(
                turn_intent=turn_intent,
                action_context=base_action_context,
                decision=preflight_decision,
            )
            self.steps.append(
                AgentStep(
                    thought=final_text,
                    annotation=self._decision_annotation_payload(
                        preflight_decision,
                        turn_intent=turn_intent,
                        action_context=base_action_context,
                    ),
                )
            )
            self.policy_engine.register_question_asked()
            self.memory.add_turn("assistant", final_text)
            return self._build_output(cleaned, final_text, "policy")

        final_text = ""
        model_used = self.model_router.route("quick")
        prefer_direct_visual_response = self._should_prefer_direct_visual_response(
            cleaned, context
        )
        explicit_dynamic_tool_intent = self._has_explicit_dynamic_tool_intent(cleaned)
        execution_mode = str(getattr(context, "execution_mode", "") or "").strip().lower()
        if execution_mode not in {"local_files", "dynamic_both"}:
            execution_mode = capability_selection_to_execution_mode(
                getattr(context, "capability_selection", None)
            )
        messages: List[Dict[str, Any]] = []
        text_tool_protocol_retry_count = 0
        incomplete_progress_retry_count = 0

        for _iteration in range(self.config.max_iterations):
            has_tools = bool(self.tool_manager.get_enabled_tools())
            task_type = self.model_router.classify_task(
                cleaned,
                has_tools=has_tools,
                has_images=context.has_images,
            )
            model_used = self.model_router.route(task_type)
            requested_model = (
                str(context.session_overrides.get("selected_model_token") or model_used).strip()
                or str(model_used).strip()
            )
            tool_capability = self._provider_tool_capability_for_model(requested_model)

            tool_schemas = []
            if (
                self.config.tool_mode == "function_calling"
                and not prefer_direct_visual_response
            ):
                tool_schemas = self.tool_manager.get_tool_schemas(
                    execution_mode=execution_mode,
                    capability_selection=getattr(context, "capability_selection", None),
                    explicit_dynamic_tool_intent=explicit_dynamic_tool_intent,
                )
                if plan_mode:
                    tool_schemas = self._read_only_tool_schemas(tool_schemas)
            turn_requires_tools = self._turn_requires_tool_execution(
                cleaned,
                turn_intent=turn_intent,
                context=context,
                tool_schemas=tool_schemas,
            )
            if plan_mode:
                turn_requires_tools = False
            if (
                turn_requires_tools
                and not tool_capability.can_execute_tools
            ):
                routed_model, routed_capability = self._forge_choose_tool_executor(
                    current_model=requested_model,
                    context=context,
                )
                if context.query_mode == "forge_choose" and routed_model:
                    model_used = routed_model
                    context.session_overrides["selected_model_token"] = routed_model
                    tool_capability = routed_capability
                else:
                    final_text = (
                        "This model connection cannot execute workspace tools. "
                        "Switch to a tool-capable model or let Forge route this action."
                    )
                    self.steps.append(
                        AgentStep(
                            thought=final_text,
                            annotation={
                                **self._decision_annotation_payload(
                                    preflight_decision,
                                    turn_intent=turn_intent,
                                    action_context=base_action_context,
                                ),
                                "provider_tool_capability": tool_capability.to_dict(),
                            },
                        )
                    )
                    break
            context.session_overrides["provider_tool_capability"] = (
                tool_capability.to_dict()
            )
            provider_tools = (
                tool_schemas
                if (
                    tool_capability.receives_native_schemas
                    or tool_capability.text_tool_protocol
                )
                else []
            )
            if not messages:
                messages = self._build_prompt(cleaned, context)
            has_completed_tool_step = any(
                step.tool_calls and step.observations for step in self.steps
            )
            active_provider_tools = (
                []
                if (
                    has_completed_tool_step
                    and tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL
                )
                else provider_tools
            )

            response = self._call_llm_with_fallback(
                messages=messages,
                model=model_used,
                tools=active_provider_tools,
                context=context,
            )
            model_used = response.model or model_used

            tool_calls = (
                []
                if prefer_direct_visual_response
                else self._extract_tool_calls(
                    response,
                    allow_text_tool_protocol=(
                        tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL
                    ),
                )
            )
            write_required = self._turn_requires_file_write(cleaned, turn_intent)
            tool_retry_budget = self._text_tool_protocol_retry_limit(context)
            # File-write intents get one extra silent retry when retries are enabled.
            if tool_retry_budget > 0 and write_required:
                tool_retry_budget = max(tool_retry_budget, 2)
            if (
                not tool_calls
                and turn_requires_tools
                and tool_capability.can_execute_tools
                and not has_completed_tool_step
                and not self._contains_tool_control_marker(response.text)
                and text_tool_protocol_retry_count < tool_retry_budget
            ):
                text_tool_protocol_retry_count += 1
                retry_response = self._retry_required_tool_execution_once(
                    messages=messages,
                    model=model_used,
                    tools=active_provider_tools,
                    context=context,
                    tool_capability=tool_capability,
                    write_required=write_required,
                )
                if retry_response is not None:
                    response = retry_response
                    model_used = response.model or model_used
                    tool_calls = self._extract_tool_calls(
                        response,
                        allow_text_tool_protocol=(
                            tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL
                        ),
                    )
            if (
                not tool_calls
                and not has_completed_tool_step
                and tool_capability.can_execute_tools
                and bool(active_provider_tools or provider_tools)
                and (
                    self._is_intent_only_progress_text(response.text)
                    or self._is_false_continuity_or_punt_text(response.text)
                    or (write_required and self._is_write_intent_punt_text(response.text))
                )
                and incomplete_progress_retry_count < tool_retry_budget
            ):
                incomplete_progress_retry_count += 1
                retry_response = self._retry_incomplete_progress_once(
                    messages=messages,
                    model=model_used,
                    tools=active_provider_tools or provider_tools,
                    context=context,
                    tool_capability=tool_capability,
                    write_required=write_required,
                )
                if retry_response is not None:
                    response = retry_response
                    model_used = response.model or model_used
                    tool_calls = self._extract_tool_calls(
                        response,
                        allow_text_tool_protocol=(
                            tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL
                        ),
                    )
            if not tool_calls:
                response_text = response.text.strip()
                if has_completed_tool_step and (
                    self._contains_tool_control_marker(response_text)
                    or self._is_bare_tool_status(response_text)
                    or self._is_intent_only_progress_text(response_text)
                ):
                    last_calls: List[ToolCall] = []
                    last_obs: List[Any] = []
                    for step in reversed(self.steps):
                        if step.observations:
                            last_obs = list(step.observations)
                            last_calls = list(step.tool_calls) or [
                                ToolCall(
                                    name=str(
                                        getattr(obs, "tool_name", "") or "tool"
                                    ),
                                    arguments={},
                                )
                                for obs in last_obs
                            ]
                            break
                    thought = self._finalize_tool_execution_with_model(
                        query=cleaned,
                        base_messages=messages,
                        model=model_used,
                        response=response,
                        tool_calls=last_calls,
                        observations=last_obs,
                        context=context,
                    )
                    if not thought:
                        thought = self._friendly_tool_execution_summary_from_steps(
                            query=cleaned
                        )
                    if not thought and self._is_conversational_or_knowledge_query(
                        cleaned
                    ):
                        thought = (
                            "I don't have a reliable live sports feed in this turn, "
                            "so I shouldn't invent a match winner. "
                            "If you want, ask me to check again with web access, "
                            "or tell me which fixture you mean."
                        )
                    if not thought:
                        thought = (
                            "I ran some steps but don't have a clear answer yet. "
                            "Please try again or rephrase."
                        )
                    self.steps.append(AgentStep(thought=thought))
                    final_text = thought
                    break
                if self._contains_tool_control_marker(
                    response_text
                ) and not self._contains_tool_control_marker(cleaned):
                    protocol_failure = self._protocol_failure_payload(
                        kind=(
                            "malformed_tool_calls"
                            if turn_requires_tools
                            else "control_marker_leak"
                        ),
                        message=(
                            "The model returned tool-control markers without a valid "
                            "tool-call payload, so Forge stopped before showing the "
                            "internal protocol text."
                        ),
                        tool_capability=tool_capability,
                        selected_tool_ids=list(
                            getattr(context, "selected_tool_ids", []) or []
                        ),
                    )
                    annotation = {
                        **self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                        "provider_tool_capability": tool_capability.to_dict(),
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self._last_output_annotation = {
                        **self._last_output_annotation,
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    final_text = self._protocol_failure_user_text(
                        kind=(
                            "malformed_tool_calls"
                            if turn_requires_tools
                            else "control_marker_leak"
                        ),
                        write_required=write_required,
                    )
                    self.steps.append(
                        AgentStep(
                            thought=final_text,
                            annotation=annotation,
                        )
                    )
                    break
                if (
                    turn_requires_tools
                    and tool_capability.can_execute_tools
                    and not has_completed_tool_step
                ):
                    protocol_failure = self._protocol_failure_payload(
                        kind="missing_tool_calls",
                        message=(
                            "The model returned normal text for a turn that needed "
                            "workspace tool execution."
                        ),
                        tool_capability=tool_capability,
                        selected_tool_ids=list(
                            getattr(context, "selected_tool_ids", []) or []
                        ),
                    )
                    thought = self._protocol_failure_user_text(
                        kind="missing_tool_calls",
                        write_required=write_required,
                    )
                    annotation = {
                        **self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                        "provider_tool_capability": tool_capability.to_dict(),
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self._last_output_annotation = {
                        **self._last_output_annotation,
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self.steps.append(
                        AgentStep(
                            thought=thought,
                            annotation=annotation,
                        )
                    )
                    final_text = thought
                    break
                if (
                    not has_completed_tool_step
                    and tool_capability.can_execute_tools
                    and bool(active_provider_tools or provider_tools)
                    and (
                        self._is_intent_only_progress_text(response_text)
                        or self._is_false_continuity_or_punt_text(response_text)
                        or (
                            write_required
                            and self._is_write_intent_punt_text(response_text)
                        )
                    )
                ):
                    protocol_failure = self._protocol_failure_payload(
                        kind="incomplete_agent_progress",
                        message=(
                            "The model only announced progress, claimed background "
                            "work, or punted a write without tool calls, so Forge "
                            "stopped instead of shipping a fake mid-turn reply."
                        ),
                        tool_capability=tool_capability,
                        selected_tool_ids=list(
                            getattr(context, "selected_tool_ids", []) or []
                        ),
                    )
                    thought = self._protocol_failure_user_text(
                        kind="incomplete_agent_progress",
                        write_required=write_required,
                    )
                    annotation = {
                        **self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                        "provider_tool_capability": tool_capability.to_dict(),
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self._last_output_annotation = {
                        **self._last_output_annotation,
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self.steps.append(
                        AgentStep(
                            thought=thought,
                            annotation=annotation,
                        )
                    )
                    final_text = thought
                    break
                # Write intents must not finish as pure apology/identity prose.
                if (
                    write_required
                    and tool_capability.can_execute_tools
                    and not has_completed_tool_step
                    and bool(active_provider_tools or provider_tools)
                ):
                    protocol_failure = self._protocol_failure_payload(
                        kind="missing_tool_calls",
                        message=(
                            "The model returned prose for an explicit file-write "
                            "request without executing write_file."
                        ),
                        tool_capability=tool_capability,
                        selected_tool_ids=list(
                            getattr(context, "selected_tool_ids", []) or []
                        ),
                    )
                    thought = self._protocol_failure_user_text(
                        kind="missing_tool_calls",
                        write_required=True,
                    )
                    annotation = {
                        **self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                        "provider_tool_capability": tool_capability.to_dict(),
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self._last_output_annotation = {
                        **self._last_output_annotation,
                        "classification": "provider_tool_protocol_failure",
                        "protocol_failure": protocol_failure,
                    }
                    self.steps.append(
                        AgentStep(
                            thought=thought,
                            annotation=annotation,
                        )
                    )
                    final_text = thought
                    break
                thought = response_text
                self.steps.append(
                    AgentStep(
                        thought=thought,
                        annotation=self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                    )
                )
                final_text = thought
                break

            if plan_mode:
                blocked_tool_calls = [
                    tool_call
                    for tool_call in tool_calls
                    if not self._is_read_only_tool_call(tool_call)
                ]
                if blocked_tool_calls:
                    blocked_names = [
                        str(tool_call.name).strip()
                        for tool_call in blocked_tool_calls
                        if str(tool_call.name).strip()
                    ]
                    thought = response.text.strip()
                    guardrail = (
                        "Plan mode is active, so Forge did not execute "
                        f"{', '.join(f'`{name}`' for name in blocked_names)}. "
                        "Switch to Build mode when you want these actions applied."
                    )
                    final_text = f"{thought}\n\n{guardrail}" if thought else guardrail
                    self.steps.append(
                        AgentStep(
                            thought=final_text,
                            annotation={
                                **self._decision_annotation_payload(
                                    preflight_decision,
                                    turn_intent=turn_intent,
                                    action_context=base_action_context,
                                ),
                                "work_mode": work_mode,
                                "blocked_tool_calls": blocked_names,
                                "classification": "plan_mode_blocked_mutation",
                            },
                        )
                    )
                    break

            tool_action_context = self._build_action_context(
                cleaned,
                context=context,
                turn_intent=turn_intent,
                tool_calls=tool_calls,
            )
            decision = self.policy_engine.evaluate(tool_action_context)
            self._last_output_annotation = self._build_output_annotation(
                turn_intent=turn_intent,
                action_context=tool_action_context,
                policy_decision=decision,
            )

            if (
                decision.classification == ActionClassification.ASK
                and not self._has_user_approved_irb_continuation(
                    context,
                    tool_calls=tool_calls,
                )
            ):
                thought = f"I need to ask in order to proceed safely: {decision.reason}"
                self.steps.append(
                    AgentStep(
                        thought=thought,
                        annotation=self._decision_annotation_payload(
                            decision,
                            turn_intent=turn_intent,
                            action_context=tool_action_context,
                        ),
                    )
                )
                self.policy_engine.register_question_asked()
                final_text = thought
                break

            observations = self._execute_tools_with_recovery(
                tool_calls,
                query=cleaned,
                context=context,
                turn_intent=turn_intent,
                action_context=tool_action_context,
            )
            step = AgentStep(
                thought=(
                    ""
                    if self._response_contains_text_tool_payload(response, tool_calls)
                    else response.text.strip()
                ),
                tool_calls=tool_calls,
                observations=observations,
                annotation=self._decision_annotation_payload(
                    decision,
                    turn_intent=turn_intent,
                    action_context=tool_action_context,
                ),
            )
            self.steps.append(step)
            self._update_project_state(observations)

            messages = self._append_tool_observations_to_messages(
                messages,
                query=cleaned,
                response=response,
                tool_calls=tool_calls,
                observations=observations,
            )

            if self.config.self_correct:
                continue

            final_text = (
                self._finalize_tool_execution_with_model(
                    query=cleaned,
                    base_messages=messages,
                    model=model_used,
                    response=response,
                    tool_calls=tool_calls,
                    observations=observations,
                    context=context,
                )
                or self._friendly_tool_execution_summary(tool_calls, observations)
            )
            if final_text:
                break

            if not self.config.self_correct:
                candidate = response.text.strip()
                if self._is_intent_only_progress_text(candidate):
                    final_text = (
                        self._friendly_tool_execution_summary(tool_calls, observations)
                        or "I completed the tool step but could not finish the answer cleanly. Please try again."
                    )
                else:
                    final_text = candidate
                break

        if not final_text:
            final_text = self._final_response_from_steps(cleaned)
        final_text = self._coerce_finished_agent_response(final_text)
        # Last-line honesty: never leave the loop with success prose over failed tools.
        # Preserve useful non-tool content (e.g. math) by appending, not wiping.
        failure_summary = self._friendly_tool_execution_summary_from_steps(query=cleaned)
        if failure_summary and "failed" in failure_summary.lower():
            final_text = self._apply_failure_honesty_to_public_text(
                final_text, failure_summary
            )

        self.memory.add_turn("assistant", final_text)
        return self._build_output(cleaned, final_text, model_used)

    def _is_read_only_tool_call(self, tool_call: ToolCall) -> bool:
        tool_name = str(getattr(tool_call, "name", "") or "").strip()
        if not tool_name:
            return False
        lower_name = tool_name.lower()
        if lower_name.startswith(
            (
                "apply_",
                "archive_",
                "authorize_",
                "complete_",
                "connect_",
                "create_",
                "delete_",
                "disconnect_",
                "execute_",
                "export_",
                "favorite_",
                "generate_",
                "import_",
                "promote_",
                "register_",
                "remove_",
                "restore_",
                "run_",
                "save_",
                "send_",
                "set_",
                "transfer_",
                "unarchive_",
                "update_",
                "write_",
            )
        ):
            return False
        if lower_name.startswith(
            (
                "describe_",
                "find_",
                "get_",
                "inspect_",
                "list_",
                "read_",
                "search_",
                "summarize_",
            )
        ):
            return True
        checker = getattr(self.tool_manager, "is_tool_read_only", None)
        if callable(checker):
            try:
                return bool(checker(tool_name))
            except Exception:
                return False
        return False

    def _read_only_tool_schemas(
        self,
        tool_schemas: Sequence[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for schema in tool_schemas:
            if not isinstance(schema, dict):
                continue
            name = str(schema.get("name") or schema.get("id") or "").strip()
            if not name:
                function = schema.get("function")
                if isinstance(function, dict):
                    name = str(function.get("name") or "").strip()
            if name and self._is_read_only_tool_call(ToolCall(name=name, arguments={})):
                rows.append(dict(schema))
        return rows

    def _append_tool_observations_to_messages(
        self,
        messages: List[Dict[str, Any]],
        *,
        query: str,
        response: LLMResponse,
        tool_calls: List[ToolCall],
        observations: List[Any],
    ) -> List[Dict[str, Any]]:
        if not tool_calls or not observations:
            return messages
        next_messages = list(messages)
        assistant_text = str(getattr(response, "text", "") or "").strip()
        if (
            assistant_text
            and not self._contains_tool_control_marker(assistant_text)
            and not self._response_contains_text_tool_payload(response, tool_calls)
        ):
            next_messages.append({"role": "assistant", "content": assistant_text})
        # Use user role (not system) so providers that forbid assistant prefill
        # and require the final turn to be user still accept the tool-result step.
        next_messages.append(
            {
                "role": "user",
                "content": (
                    "Forge executed workspace tools for the user's current request. "
                    "Use these observations as ground truth. Continue the agent loop: "
                    "if more workspace actions are required, choose the next tool; "
                    "if the request is complete, reply to the user in normal assistant text. "
                    "Do not expose raw JSON or internal observation labels.\n\n"
                    f"USER_REQUEST: {query}\n"
                    "TOOL_RESULTS:\n"
                    f"{json.dumps(self._tool_results_payload(tool_calls, observations), ensure_ascii=False)}"
                ),
            }
        )
        return next_messages

    def _tool_results_payload(
        self,
        tool_calls: List[ToolCall],
        observations: List[Any],
    ) -> List[Dict[str, Any]]:
        tool_results: List[Dict[str, Any]] = []
        for index, observation in enumerate(observations):
            call = tool_calls[index] if index < len(tool_calls) else None
            result = getattr(observation, "result", None)
            result_text = self._compact_tool_result_for_prompt(result)
            tool_results.append(
                {
                    "tool": str(
                        getattr(observation, "tool_name", "")
                        or getattr(call, "name", "")
                    ),
                    "arguments": dict(getattr(call, "arguments", {}) or {}),
                    "success": bool(getattr(observation, "success", False)),
                    "result": result_text,
                    "error": str(getattr(observation, "error", "") or ""),
                }
            )
        return tool_results

    def _finalize_tool_execution_with_model(
        self,
        *,
        query: str,
        base_messages: List[Dict[str, Any]],
        model: str,
        response: LLMResponse,
        tool_calls: List[ToolCall],
        observations: List[Any],
        context: AgentContext,
    ) -> str:
        """Ask the model to turn completed tool observations into the final reply."""

        if not tool_calls or not observations:
            return ""

        finalization_messages = list(base_messages)
        assistant_text = str(getattr(response, "text", "") or "").strip()
        if (
            assistant_text
            and not self._contains_tool_control_marker(assistant_text)
            and not self._response_contains_text_tool_payload(response, tool_calls)
        ):
            finalization_messages.append({"role": "assistant", "content": assistant_text})
        finalization_messages.append(
            {
                "role": "user",
                "content": (
                    "Write the final user-facing answer to USER_REQUEST.\n"
                    "Answer the human's actual question clearly using structured Markdown "
                    "(use headings, bullet lists, markdown tables, or code/tree blocks when appropriate "
                    "rather than monolithic walls of prose).\n"
                    "Do not call more tools. Do not expose raw JSON or internal labels.\n"
                    "Never reply with only 'Completed N workspace tool actions successfully'.\n"
                    "If tools were irrelevant or failed for a chat/knowledge question, "
                    "say what you know (or that you lack live data) instead of summarizing tool plumbing.\n"
                    "If this was workspace work and tools succeeded, clearly summarize what changed "
                    "or present the requested information (paths, file trees, tables, or changes).\n\n"
                    f"USER_REQUEST: {query}\n"
                    "TOOL_RESULTS:\n"
                    f"{json.dumps(self._tool_results_payload(tool_calls, observations), ensure_ascii=False)}"
                ),
            }
        )

        try:
            final_response = self._call_llm_with_fallback(
                messages=finalization_messages,
                model=model,
                tools=[],
                context=context,
            )
        except Exception:
            return ""

        final_text = str(getattr(final_response, "text", "") or "").strip()
        if (
            not final_text
            or re.search(r"\bTOOL_(?:CALLS|RESULTS)\s*:?", final_text, re.IGNORECASE)
            or self._is_bare_tool_status(final_text, tool_calls=tool_calls)
        ):
            return ""
        return final_text

    def _compact_tool_result_for_prompt(self, result: Any) -> str:
        try:
            text = json.dumps(result, ensure_ascii=False, default=str)
        except Exception:
            text = str(result)
        if len(text) > 2000:
            return text[:2000] + "... [truncated]"
        return text

    def _is_conversational_or_knowledge_query(self, query: str) -> bool:
        """True for chat / trivia / sports / opinions — not workspace construction."""
        text = str(query or "").strip()
        if not text:
            return False
        if self._has_explicit_dynamic_tool_intent(text):
            return False
        lowered = text.lower()
        workspace_markers = (
            "file",
            "folder",
            "directory",
            "workspace",
            "create a",
            "write a",
            "edit ",
            "refactor",
            "implement",
            ".py",
            ".ts",
            ".tsx",
            ".js",
            ".md",
            "run_script",
            "tool ",
            "program",
        )
        if any(marker in lowered for marker in workspace_markers):
            return False
        chat_markers = (
            "who won",
            "what happened",
            "how are you",
            "hey",
            "hi ",
            "hello",
            "babe",
            "lol",
            "match",
            "fifa",
            "world cup",
            "score",
            "weather",
            "news",
            "tell me",
            "what is",
            "who is",
            "why did",
            "when did",
            "opinion",
            "do you think",
            "let's talk",
            "lets talk",
        )
        if any(marker in lowered for marker in chat_markers):
            return True
        # Short casual turns without workspace verbs → chat
        words = lowered.split()
        if len(words) <= 18 and not any(
            w in lowered
            for w in ("create", "write", "save", "delete", "implement", "refactor")
        ):
            return True
        return bool(self._LIVE_LOOKUP_PATTERN.search(text))

    def _observation_tool_name(self, observation: Any) -> str:
        if isinstance(observation, Mapping):
            return str(
                observation.get("tool_name") or observation.get("name") or "tool"
            ).strip() or "tool"
        return str(getattr(observation, "tool_name", "") or "tool").strip() or "tool"

    def _observation_result_map(self, observation: Any) -> Dict[str, Any]:
        if isinstance(observation, Mapping):
            result = observation.get("result")
        else:
            result = getattr(observation, "result", None)
        if isinstance(result, Mapping):
            return dict(result)
        return {}

    def _observation_error_text(self, observation: Any) -> str:
        """Surface outer error or nested result-payload failure detail."""
        if isinstance(observation, Mapping):
            error = str(observation.get("error") or "").strip()
            result = observation.get("result")
        else:
            error = str(getattr(observation, "error", "") or "").strip()
            result = getattr(observation, "result", None)
        if error:
            return error
        if isinstance(result, Mapping):
            nested = str(
                result.get("error")
                or result.get("stderr")
                or result.get("message")
                or ""
            ).strip()
            if nested:
                return nested
            if result.get("passed") is False:
                return "reported failure in its result payload"
            if result.get("success") is False:
                return "reported success=false in its result payload"
            if result.get("written") is False:
                return "did not write durable content"
            exit_code = result.get("exit_code")
            try:
                if exit_code is not None and int(exit_code) != 0:
                    return f"exited with code {exit_code}"
            except (TypeError, ValueError):
                pass
        return "unknown error"

    def _observation_is_failure(self, observation: Any) -> bool:
        """Align with create_finish_gate result-payload failure signals."""
        if isinstance(observation, Mapping):
            success = observation.get("success")
            error = str(observation.get("error") or "").strip()
            status = str(observation.get("status") or "").strip().lower()
            result = observation.get("result")
            if success is False or bool(error):
                return True
            if status in {
                "blocked",
                "failed",
                "error",
                "unauthorized",
                "permission_denied",
                "pending_confirmation",
                "awaiting_confirmation",
            }:
                return True
            if isinstance(result, Mapping):
                if result.get("passed") is False or result.get("success") is False:
                    return True
                if result.get("written") is False:
                    return True
                exit_code = result.get("exit_code")
                try:
                    if exit_code is not None and int(exit_code) != 0:
                        return True
                except (TypeError, ValueError):
                    pass
            return False
        success = getattr(observation, "success", None)
        error = str(getattr(observation, "error", "") or "").strip()
        if success is False or bool(error):
            return True
        result = getattr(observation, "result", None)
        if isinstance(result, Mapping):
            if result.get("passed") is False or result.get("success") is False:
                return True
            if result.get("written") is False:
                return True
            exit_code = result.get("exit_code")
            try:
                if exit_code is not None and int(exit_code) != 0:
                    return True
            except (TypeError, ValueError):
                pass
        return False

    def _build_honest_tool_public_summary(
        self,
        tool_calls: List[ToolCall],
        observations: List[Any],
    ) -> str:
        """One honest public summary: successes + failures for last-step tools.

        Used by friendly summary, coerce, and build-output so partial multi-tool
        turns never ship whole-answer success claims.
        """
        if not observations:
            return ""
        failures = [
            observation
            for observation in observations
            if self._observation_is_failure(observation)
        ]
        if not failures:
            return ""
        successes = [
            observation
            for observation in observations
            if not self._observation_is_failure(observation)
        ]
        fail_parts = [
            f"`{self._observation_tool_name(obs)}` failed: {self._observation_error_text(obs)}"
            for obs in failures
        ]
        if successes:
            ok_names = [f"`{self._observation_tool_name(obs)}`" for obs in successes]
            ok_clause = ", ".join(ok_names)
            fail_clause = "; ".join(fail_parts)
            return f"Partial result: {ok_clause} succeeded; {fail_clause}."
        first = failures[0]
        tool_name = self._observation_tool_name(first)
        error = self._observation_error_text(first)
        if len(failures) == 1:
            return f"I tried to run `{tool_name}`, but it failed: {error}"
        # Multiple pure failures — still lead with failure language, list tools.
        extra = "; ".join(fail_parts[1:])
        return f"I tried to run `{tool_name}`, but it failed: {error}. Also: {extra}."

    def _apply_failure_honesty_to_public_text(
        self,
        text: str,
        failure_summary: str,
    ) -> str:
        """Ensure failed tools are honest without wiping useful non-tool answers.

        False success / progress-only prose is replaced. Substantive answers
        (math, explanations, lists) that omit failure language keep their content
        and get the failure summary appended.
        """
        value = str(text or "").strip()
        summary = str(failure_summary or "").strip()
        if not summary or "failed" not in summary.lower():
            return value
        if not value:
            return summary
        lower = value.lower()
        acknowledges_failure = any(
            token in lower
            for token in (
                "failed",
                "failure",
                "error",
                "blocked",
                "could not",
                "couldn't",
                "permission confirmation",
                "but it failed",
                "exit code",
                "non-zero",
            )
        )
        if acknowledges_failure:
            return value
        from system.kernel.create_finish_gate import public_text_claims_tool_success

        if public_text_claims_tool_success(value):
            return summary
        if self._is_intent_only_progress_text(value) or self._is_false_continuity_or_punt_text(
            value
        ):
            return summary
        # Short done-ish claims that imply tools worked (even without exact markers).
        if len(value) < 160 and re.search(
            r"\b(is ready|are ready|created|wrote|written|saved|completed|all set|"
            r"finished|successfully)\b",
            lower,
        ):
            return summary
        # Keep substantive multi-part / knowledge content; append honesty.
        if len(value) >= 12:
            return f"{value.rstrip()}\n\n{summary}"
        return summary

    def _friendly_tool_execution_summary(
        self,
        tool_calls: List[ToolCall],
        observations: List[Any],
        *,
        query: str = "",
    ) -> str:
        if not tool_calls or not observations:
            return ""
        # Never ship "Completed N workspace tool actions" for casual/chat questions.
        if query and self._is_conversational_or_knowledge_query(query):
            return ""
        honest = self._build_honest_tool_public_summary(tool_calls, observations)
        if honest:
            # Never claim success when any last-step tool failed.
            return honest

        if len(tool_calls) == 1 and str(tool_calls[0].name) == "write_file":
            args = dict(getattr(tool_calls[0], "arguments", {}) or {})
            path = str(args.get("path") or args.get("filename") or "").strip()
            if path:
                return f"Created `{path}` successfully."
            return "Created the file successfully."

        if len(tool_calls) == 1:
            name = str(tool_calls[0].name or "tool")
            # Workspace plumbing names are not user answers.
            if name in {
                "run_script",
                "read_file",
                "list_dir",
                "search_files",
                "grep",
                "bash",
            }:
                return ""
            return f"Completed `{name}` successfully."
        # Multi-tool: only summarize when it looks like real workspace work
        names = [str(call.name or "") for call in tool_calls]
        if all(
            name
            in {
                "run_script",
                "read_file",
                "list_dir",
                "search_files",
                "grep",
                "bash",
                "write_file",
            }
            for name in names
        ):
            return ""
        return f"Finished {len(tool_calls)} steps for your request."

    def _friendly_tool_execution_summary_from_steps(self, *, query: str = "") -> str:
        for step in reversed(self.steps):
            if not step.observations:
                continue
            tool_calls = list(step.tool_calls)
            if not tool_calls:
                tool_calls = [
                    ToolCall(
                        name=str(getattr(observation, "tool_name", "") or "tool"),
                        arguments={},
                    )
                    for observation in step.observations
                ]
            return self._friendly_tool_execution_summary(
                tool_calls,
                list(step.observations),
                query=query,
            )
        return ""

    def _response_contains_text_tool_payload(
        self,
        response: LLMResponse,
        tool_calls: Sequence[ToolCall],
    ) -> bool:
        if not tool_calls or list(getattr(response, "tool_calls", []) or []):
            return False
        return bool(self._parse_text_tool_calls(str(getattr(response, "text", "") or "")))

    def _is_bare_tool_status(
        self,
        text: str,
        *,
        tool_calls: Sequence[ToolCall] | None = None,
    ) -> bool:
        value = str(text or "").strip()
        if not value or "\n\n" in value:
            return False
        # Generic multi-tool status is never a real user answer.
        if re.fullmatch(
            r"Completed\s+\d+\s+workspace tool actions successfully\.?",
            value,
            re.IGNORECASE,
        ):
            return True
        if re.fullmatch(
            r"Completed\s+`?[A-Za-z][\w.-]*`?\s+successfully\.?",
            value,
            re.IGNORECASE,
        ):
            return True
        expected_names = {
            str(getattr(call, "name", "") or "").strip().lower()
            for call in list(tool_calls or [])
            if str(getattr(call, "name", "") or "").strip()
        }
        segments = [
            segment.strip()
            for segment in re.split(r"[;\n]+", value)
            if segment.strip()
        ]
        if not segments:
            return False
        for segment in segments:
            match = re.fullmatch(
                r"`?([A-Za-z][\w.-]*)`?\s*:\s*(.+?)\s*[.!]?",
                segment,
            )
            if match is None:
                return False
            name = match.group(1).strip().lower()
            status = match.group(2).strip().lower()
            if expected_names and name not in expected_names:
                return False
            if status not in {
                "ok",
                "done",
                "success",
                "successful",
                "completed",
                "failed",
                "error",
            } and not status.startswith(("failed:", "error:")):
                return False
        return True

    def _public_safe_response(self, text: str) -> str:
        value = str(text or "").strip()
        if not value:
            return ""
        if not self._contains_tool_control_marker(value) and not self._is_bare_tool_status(
            value
        ):
            return value
        summary = self._friendly_tool_execution_summary_from_steps()
        if (
            summary
            and not self._contains_tool_control_marker(summary)
            and not self._is_bare_tool_status(summary)
        ):
            return summary
        # Prefer a non-bare tool-result line over the generic failure string.
        for step in reversed(self.steps):
            if not step.observations:
                continue
            names = [
                str(getattr(call, "name", "") or "").strip()
                for call in list(step.tool_calls or [])
                if str(getattr(call, "name", "") or "").strip()
            ]
            if not names:
                names = [
                    str(getattr(obs, "tool_name", "") or "").strip()
                    for obs in list(step.observations or [])
                    if str(getattr(obs, "tool_name", "") or "").strip()
                ]
            if names:
                return (
                    f"I ran `{names[0]}` and got results, but the final answer step "
                    f"was incomplete. Ask me to summarize."
                )
            break
        return (
            "I couldn't complete that response cleanly after tool execution. "
            "Send the request again if you still want the answer."
        )

    def _text_tool_protocol_retry_limit(self, context: AgentContext) -> int:
        raw_limit: Any = context.session_overrides.get(
            "text_tool_protocol_retry_limit",
            os.getenv("JULIA_TEXT_TOOL_PROTOCOL_RETRY_LIMIT", "1"),
        )
        if isinstance(raw_limit, bool):
            requested = int(raw_limit)
        else:
            try:
                requested = int(str(raw_limit).strip())
            except (TypeError, ValueError):
                requested = 1
        # Base silent retry budget (write intents may lift to 2 in the loop).
        return max(0, min(1, requested))

    def _retry_text_tool_protocol_once(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> Optional[LLMResponse]:
        return self._retry_required_tool_execution_once(
            messages=messages,
            model=model,
            tools=tools,
            context=context,
            tool_capability=text_only_capability(
                provider_id="",
                model=str(model or "").strip(),
                protocol=TEXT_TOOL_PROTOCOL,
                verified=True,
            ),
        )

    def _retry_required_tool_execution_once(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
        tool_capability: ProviderToolCapability,
        write_required: bool = False,
    ) -> Optional[LLMResponse]:
        if write_required and tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL:
            content = (
                "Your previous response failed to write the requested file. Retry now. "
                "Return ONLY one TOOL_CALLS JSON array that calls write_file (or the "
                "project write tool) with path + content. Do not apologize. Do not say "
                "format slipped. Do not ask the user to try again. Do not claim background work."
            )
        elif tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL:
            content = (
                "Your previous response used normal prose for a workspace action "
                "that requires tool execution. Retry once now. Return only one "
                "TOOL_CALLS JSON array containing at least one valid call from the "
                "available tools. Do not include prose, markdown fences, TOOL_RESULTS, "
                "or commentary. Do not ask the user to retry."
            )
        elif write_required:
            content = (
                "Your previous response failed to write the requested file. Retry now. "
                "Call write_file (or the project write tool) with path + content. "
                "Do not apologize, claim background work, or ask the user to try again."
            )
        else:
            content = (
                "Your previous response used normal prose for a turn that requires "
                "tool execution. Retry once now. Call the required tools using the "
                "available tool interface. Do not only announce progress or ask the "
                "user to try again."
            )
        retry_messages = list(messages)
        # User role keeps CLIProxy/Vertex histories ending on a user turn.
        retry_messages.append({"role": "user", "content": content})
        try:
            return self._call_llm_with_fallback(
                messages=retry_messages,
                model=model,
                tools=tools,
                context=context,
            )
        except Exception:
            return None

    def _retry_incomplete_progress_once(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
        tool_capability: ProviderToolCapability,
        write_required: bool = False,
    ) -> Optional[LLMResponse]:
        if write_required and tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL:
            content = (
                "Your previous response only claimed progress or said the tool format "
                "slipped. That is not allowed. Retry once now: return ONLY a TOOL_CALLS "
                "JSON array with write_file (path + full content). Never say you will "
                "continue in the background. Never ask the user to try again."
            )
        elif tool_capability.tool_protocol == TEXT_TOOL_PROTOCOL:
            content = (
                "Your previous response only announced progress (for example "
                "'checking', 'retrying', 'format slipped', or 'continue here') without "
                "tool calls or a finished answer. Retry once now. Either return a "
                "TOOL_CALLS JSON array for the tools you need, or write the final "
                "user-facing answer with real facts. Do not only announce that you will "
                "do the work, and do not claim background execution."
            )
        elif write_required:
            content = (
                "Your previous response only claimed progress or a format slip for a "
                "file-write request. Retry once now: call write_file with path + content. "
                "Do not claim background work."
            )
        else:
            content = (
                "Your previous response only announced progress (for example "
                "'checking' or 'retrying') without tool calls or a finished answer. "
                "Retry once now. Either call the tools you need, or write the final "
                "user-facing answer with real facts. Do not only announce progress or "
                "claim background work."
            )
        retry_messages = list(messages)
        retry_messages.append({"role": "user", "content": content})
        try:
            return self._call_llm_with_fallback(
                messages=retry_messages,
                model=model,
                tools=tools,
                context=context,
            )
        except Exception:
            return None

    def _protocol_failure_user_text(
        self,
        *,
        kind: str,
        write_required: bool = False,
    ) -> str:
        if write_required:
            return (
                "I couldn't write the file this turn — the model never emitted a valid "
                "write tool call after retries. Send the request again (or switch model); "
                "I will not pretend the file was written or that work is running in the background."
            )
        if kind == "incomplete_agent_progress":
            return (
                "I started that but didn't finish cleanly — no tools ran and I won't "
                "claim background work. Send the request again if you still want it done."
            )
        if kind == "malformed_tool_calls":
            return (
                "I couldn't complete that response cleanly — the tool-call format was "
                "invalid after retries. Send the request again if you still want the action."
            )
        return (
            "I couldn't run that workspace action cleanly after retries. "
            "Send the request again if you still want it done."
        )
    def _provider_tool_capability_for_model(
        self,
        model: str,
    ) -> ProviderToolCapability:
        registry = getattr(self, "provider_registry", None)
        resolver = getattr(registry, "resolve_model_tool_capability", None)
        if callable(resolver):
            try:
                return resolver(model)
            except Exception:
                pass
        provider_id, resolved_model = self._split_provider_scoped_model(model)
        return text_only_capability(
            provider_id=provider_id,
            model=resolved_model or str(model or "").strip(),
            protocol=UNKNOWN,
            verified=False,
        )

    def _contains_tool_control_marker(self, text: str) -> bool:
        return bool(self._TOOL_CONTROL_MARKER_PATTERN.search(str(text or "")))

    def _protocol_failure_payload(
        self,
        *,
        kind: str,
        message: str,
        tool_capability: ProviderToolCapability,
        selected_tool_ids: Sequence[Any] | None = None,
    ) -> Dict[str, Any]:
        return {
            "kind": str(kind or "protocol_failure"),
            "message": str(message or ""),
            "tool_protocol": str(tool_capability.tool_protocol or ""),
            "provider_id": str(tool_capability.provider_id or ""),
            "model": str(tool_capability.model or ""),
            "selected_tool_ids": [
                str(item).strip()
                for item in list(selected_tool_ids or [])
                if str(item).strip()
            ],
            "recovery_actions": [
                "retry_as_text",
                "retry_with_tools",
                "change_model_or_options",
            ],
        }

    def _forge_choose_tool_executor(
        self,
        *,
        current_model: str,
        context: AgentContext,
    ) -> tuple[str, ProviderToolCapability]:
        if context.query_mode != "forge_choose":
            return "", self._provider_tool_capability_for_model(current_model)
        candidates = [
            str(self.config.model_presets.get("tools", "") or "").strip(),
            "openai/gpt-5",
            "gpt-5",
        ]
        seen: set[str] = set()
        for candidate in candidates:
            if not candidate or candidate in seen or candidate == current_model:
                continue
            seen.add(candidate)
            capability = self._provider_tool_capability_for_model(candidate)
            if (
                capability.tool_protocol == NATIVE_TOOLS
                and capability.receives_native_schemas
                and capability.available
            ):
                return candidate, capability
        return "", self._provider_tool_capability_for_model(current_model)

    def _turn_requires_file_write(
        self,
        query: str,
        turn_intent: TurnIntent | None = None,
    ) -> bool:
        """True when the user is asking to create/write a project file (incl. Telugu)."""
        text = str(query or "")
        # Chat-only drafts (e.g. "draft IRB in markdown — no tools") are not file writes.
        if re.search(
            r"\b(no tools|without tools|do not use tools|don't use tools|no file writes?)\b",
            text,
            re.I,
        ):
            return False
        if self._FILE_WRITE_INTENT_PATTERN.search(text):
            return True
        if turn_intent is not None and bool(getattr(turn_intent, "wants_artifact", False)):
            lowered = text.lower()
            if any(token in lowered for token in (".md", "report", "file", "prompt", "folder")):
                return True
        return False

    def _turn_requires_tool_execution(
        self,
        query: str,
        *,
        turn_intent: TurnIntent,
        context: AgentContext,
        tool_schemas: List[Dict[str, Any]],
    ) -> bool:
        if not tool_schemas:
            return False
        # Explicit no-tools asks must not force a tool-capable model gate.
        if re.search(r"\b(no tools|without tools|do not use tools|don't use tools)\b", str(query or ""), re.I):
            return False
        # Pure chat / sports / knowledge: never force tools.
        if self._is_conversational_or_knowledge_query(query):
            # Live lookup may use web tools only when those tools exist.
            if self._turn_needs_live_lookup(query, tool_schemas):
                return True
            # Explicit write-a-file requests are never pure chat.
            if self._turn_requires_file_write(query, turn_intent):
                return True
            return False
        if bool(
            getattr(context, "recovery_requires_project_inspection", False)
        ):
            return True
        serious_mission = self._serious_mission_payload(context)
        if bool(serious_mission.get("requires_capability_check")):
            return True
        if list(getattr(context, "selected_tool_ids", []) or []):
            return True
        if bool(turn_intent.needs_confirmation) or bool(turn_intent.wants_artifact):
            return True
        if self._turn_requires_file_write(query, turn_intent):
            return True
        if self._turn_needs_live_lookup(query, tool_schemas):
            return True
        lowered = str(query or "").lower()
        action_markers = (
            "create",
            "make",
            "write",
            "save",
            "edit",
            "update",
            "delete",
            "remove",
            "run",
            "execute",
            "read",
            "list",
            "open",
            "inspect",
            # Telugu / Hinglish write/do markers used by the creator.
            "rayi",
            "raayi",
            "rayadam",
            "raayadam",
            "rayandi",
            "raasi",
            "chestha",
            "cheyyi",
            "cheyyi",
            "do it",
            "ippudu",
        )
        workspace_markers = (
            "file",
            "folder",
            "directory",
            "program",
            "script",
            "tool",
            "workspace",
            "report",
            "reports",
            "prompt",
            ".txt",
            ".md",
            ".py",
            ".js",
            ".ts",
            ".tsx",
            ".json",
        )
        return any(marker in lowered for marker in action_markers) and any(
            marker in lowered for marker in workspace_markers
        )

    def _tool_schema_names(self, tool_schemas: Sequence[Dict[str, Any]]) -> set[str]:
        names: set[str] = set()
        for schema in list(tool_schemas or []):
            if not isinstance(schema, dict):
                continue
            direct = str(schema.get("name") or "").strip()
            if direct:
                names.add(direct)
                continue
            function = schema.get("function")
            if isinstance(function, dict):
                nested = str(function.get("name") or "").strip()
                if nested:
                    names.add(nested)
        return names

    def _turn_needs_live_lookup(
        self,
        query: str,
        tool_schemas: Sequence[Dict[str, Any]],
    ) -> bool:
        names = {name.lower() for name in self._tool_schema_names(tool_schemas)}
        if not names.intersection({"web_search", "read_url"}):
            return False
        return bool(self._LIVE_LOOKUP_PATTERN.search(str(query or "")))

    def _is_intent_only_progress_text(self, text: str) -> bool:
        """True when the model only announces work instead of finishing the turn."""

        value = str(text or "").strip()
        if not value or len(value) > 500:
            return False
        if self._contains_tool_control_marker(value):
            return False
        if self._is_false_continuity_or_punt_text(value):
            return True
        if self._INTENT_RECOVERY_COPY_PATTERN.search(value):
            return False
        if self._INTENT_ANSWER_SIGNAL_PATTERN.search(value):
            return False
        if not self._INTENT_PROGRESS_VERB_PATTERN.search(value):
            return False
        # Multi-section answers are not pure progress chatter.
        if value.count("\n") > 4:
            return False
        return True

    def _is_false_continuity_or_punt_text(self, text: str) -> bool:
        """True for fake background work / format-slip punts."""
        value = str(text or "").strip()
        if not value or len(value) > 800:
            return False
        if self._contains_tool_control_marker(value):
            return False
        return bool(self._FALSE_CONTINUITY_PATTERN.search(value))

    def _is_write_intent_punt_text(self, text: str) -> bool:
        """True when prose talks about writing/continuing without a finished write."""
        value = str(text or "").strip()
        if not value:
            return False
        if self._contains_tool_control_marker(value):
            return False
        if re.search(
            r"\b(created `|wrote `|saved `|Created `|Wrote `)",
            value,
        ):
            return False
        return bool(
            re.search(
                r"("
                r"tool[- ]call format|"
                r"format slipped|"
                r"try that once more|"
                r"continue here|"
                r"i(?:'ll| will) (?:write|create|save|continue)|"
                r"pick(?:ing)? (?:up )?(?:continuity|from)"
                r")",
                value,
                re.IGNORECASE,
            )
        )

    def _coerce_finished_agent_response(self, text: str) -> str:
        """Never ship mid-turn progress prose as the completed assistant response."""

        value = str(text or "").strip()
        if not value:
            return value
        # Keep intentional plan-mode / policy guardrails intact.
        if re.search(
            r"\b("
            r"plan mode is active|"
            r"did not execute|"
            r"switch to build mode|"
            r"plan_mode_blocked"
            r")\b",
            value,
            re.IGNORECASE,
        ):
            return value
        # Failed last tools: honesty wins, but keep useful non-tool answers (math, etc.).
        failure_summary = self._friendly_tool_execution_summary_from_steps()
        if failure_summary and "failed" in failure_summary.lower():
            return self._apply_failure_honesty_to_public_text(value, failure_summary)
        needs_coerce = self._is_false_continuity_or_punt_text(
            value
        ) or self._is_intent_only_progress_text(value)
        if not needs_coerce:
            return value
        summary = failure_summary or self._friendly_tool_execution_summary_from_steps()
        if (
            summary
            and "workspace tool actions successfully" not in summary.lower()
            and not self._is_intent_only_progress_text(summary)
            and not self._contains_tool_control_marker(summary)
            and not self._is_bare_tool_status(summary)
        ):
            return summary
        # Tools already ran — never claim "no tools ran"; name the last tool.
        for step in reversed(self.steps):
            if not step.observations:
                continue
            failed_obs = [
                obs
                for obs in list(step.observations or [])
                if self._observation_is_failure(obs)
            ]
            names = [
                str(getattr(call, "name", "") or "").strip()
                for call in list(step.tool_calls or [])
                if str(getattr(call, "name", "") or "").strip()
            ]
            if not names:
                names = [
                    str(getattr(obs, "tool_name", "") or "").strip()
                    for obs in list(step.observations or [])
                    if str(getattr(obs, "tool_name", "") or "").strip()
                ]
            if failed_obs:
                first = failed_obs[0]
                tool_name = self._observation_tool_name(first) or (
                    names[0] if names else "tool"
                )
                error = self._observation_error_text(first)
                return f"I tried to run `{tool_name}`, but it failed: {error}"
            if len(names) == 1:
                # Avoid "Completed `tool` successfully." — public_safe treats that as a bare status.
                return (
                    f"I ran `{names[0]}` and got results, but the model never wrote a "
                    f"final answer from them. Ask me to summarize the result."
                )
            if names:
                return (
                    f"I ran {len(names)} tool steps, but the model never wrote a final "
                    f"answer from them. Ask me to continue."
                )
            break
        return self._protocol_failure_user_text(
            kind="incomplete_agent_progress",
            write_required=False,
        )

    def _build_action_context(
        self,
        query: str,
        *,
        context: AgentContext,
        turn_intent: TurnIntent,
        tool_calls: List[ToolCall] | None = None,
    ) -> ActionContext:
        primary_class = str(turn_intent.primary_class or TurnClass.OPERATIONAL)
        action_type = "tool_exec"
        risk_level = "routine"
        is_external = primary_class == TurnClass.EXTERNAL
        if primary_class == TurnClass.META:
            action_type = "meta"
        elif primary_class == TurnClass.RETRIEVAL:
            action_type = "inspect"
        elif primary_class == TurnClass.CREATIVE:
            action_type = "artifact_create"
        elif primary_class == TurnClass.DESTRUCTIVE:
            action_type = "file_delete"
            risk_level = "destructive"
        elif primary_class == TurnClass.EXTERNAL:
            action_type = "external_call"
            risk_level = "moderate"

        route_candidates = [
            dict(item)
            for item in list(getattr(context, "route_candidates", []) or [])
            if isinstance(item, dict)
        ]
        if not route_candidates:
            route_candidates = [
                dict(item) for item in list(turn_intent.route_candidates or [])
            ]
        serious_mission = self._serious_mission_payload(context)
        if serious_mission:
            route_candidates.append(
                {
                    "route_id": "serious_mission.context",
                    "label": "Serious mission context",
                    "tool_names": [],
                    "allowed": True,
                    "metadata": {
                        "source": "serious_mission",
                        "serious_mission": serious_mission,
                    },
                }
            )
        effective_tool_calls = list(tool_calls or [])
        tool_name = effective_tool_calls[0].name if effective_tool_calls else ""
        estimated_steps = max(
            1,
            len(effective_tool_calls)
            or len(list(getattr(context, "selected_tool_ids", []) or []))
            or len(list(getattr(context, "selected_agent_ids", []) or [])),
        )
        return ActionContext(
            action_type=action_type,
            risk_level=risk_level,
            is_multi_step=estimated_steps > 1,
            estimated_steps=estimated_steps,
            has_ambiguity=bool(turn_intent.has_ambiguity),
            missing_information=list(turn_intent.missing_user_facts),
            missing_user_facts=list(turn_intent.missing_user_facts),
            action_description=str(turn_intent.action_summary or query),
            tool_name=tool_name,
            is_external=is_external,
            turn_class=primary_class,
            route_candidates=route_candidates,
        )

    def _has_user_approved_irb_continuation(
        self,
        context: AgentContext,
        *,
        tool_calls: Sequence[ToolCall] | None = None,
    ) -> bool:
        continuation = (
            dict(context.continuation) if isinstance(context.continuation, dict) else {}
        )
        if str(continuation.get("source", "") or "").strip() != "forge_irb":
            return False
        action_id = str(continuation.get("action_id", "") or "").strip().lower()
        if "approve" not in action_id:
            return False
        selected_tool_ids = [
            str(item).strip()
            for item in list(getattr(context, "selected_tool_ids", []) or [])
            if str(item).strip()
        ]
        state_patch = continuation.get("state_patch")
        if not selected_tool_ids and isinstance(state_patch, dict):
            selected_tool_ids = [
                str(item).strip()
                for item in list(state_patch.get("selected_tool_ids") or [])
                if str(item).strip()
            ]
        if not selected_tool_ids:
            return False
        if tool_calls is None:
            return True
        selected = set(selected_tool_ids)
        requested = {
            str(getattr(tool_call, "name", "") or "").strip()
            for tool_call in tool_calls
            if str(getattr(tool_call, "name", "") or "").strip()
        }
        return bool(requested) and requested.issubset(selected)

    def _decision_annotation_payload(
        self,
        decision: Any,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> Dict[str, Any]:
        payload = (
            decision.to_dict()
            if hasattr(decision, "to_dict")
            else {"classification": str(getattr(decision, "classification", ""))}
        )
        classification = getattr(decision, "classification", None)
        if classification is not None:
            payload["classification"] = str(
                getattr(classification, "value", classification)
            )
        payload["turn_intent"] = turn_intent.to_dict()
        payload["action_context"] = action_context.to_dict()
        serious_mission = self._serious_mission_payload_from_action_context(
            action_context
        )
        if serious_mission:
            payload["serious_mission"] = serious_mission
        return payload

    def _build_output_annotation(
        self,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
        policy_decision: Any,
    ) -> Dict[str, Any]:
        payload = {
            "turn_intent": turn_intent.to_dict(),
            "action_context": action_context.to_dict(),
            "policy_decision": (
                policy_decision.to_dict() if hasattr(policy_decision, "to_dict") else {}
            ),
            "route_candidates": [
                dict(item) for item in list(turn_intent.route_candidates or [])
            ],
        }
        serious_mission = self._serious_mission_payload_from_action_context(
            action_context
        )
        if serious_mission:
            payload["serious_mission"] = serious_mission
        return payload

    def _serious_mission_payload(self, context: AgentContext) -> Dict[str, Any]:
        payload = getattr(context, "serious_mission", {}) or {}
        return dict(payload) if isinstance(payload, dict) else {}

    def _serious_mission_payload_from_action_context(
        self,
        action_context: ActionContext,
    ) -> Dict[str, Any]:
        for candidate in list(getattr(action_context, "route_candidates", []) or []):
            if not isinstance(candidate, dict):
                continue
            metadata = candidate.get("metadata")
            if not isinstance(metadata, dict):
                continue
            serious_mission = metadata.get("serious_mission")
            if isinstance(serious_mission, dict):
                return dict(serious_mission)
        return {}

    def _attach_memory_trace_annotation(self, context: AgentContext) -> None:
        bundle = (
            dict(context.memory_context_bundle)
            if isinstance(context.memory_context_bundle, dict)
            else {}
        )
        trace = dict(bundle.get("memory_trace") or {})
        memory_error = (
            dict(context.memory_context_error)
            if isinstance(context.memory_context_error, dict)
            else {}
        )
        if not trace and not memory_error:
            return
        prompt_blocks = [
            dict(item)
            for item in list(bundle.get("rendered_prompt_blocks") or [])
            if isinstance(item, dict)
        ]
        token_budget = (
            dict(trace.get("token_budget"))
            if isinstance(trace.get("token_budget"), dict)
            else {}
        )
        instruction_blocks = [
            str(block.get("kind") or "")
            for block in prompt_blocks
            if str(block.get("kind") or "")
            in {"workspace_instructions", "project_instructions"}
        ]
        self._last_output_annotation["memory_trace"] = {
            "schema": "forge_memory_trace_v1",
            "id": str(trace.get("id") or ""),
            "selected_memory_scope": str(
                trace.get("selected_memory_scope") or context.memory_scope or "conversation"
            ),
            "included_recent_message_ids": [
                str(item) for item in list(trace.get("included_recent_message_ids") or []) if str(item)
            ],
            "included_summary_ids": [
                str(item) for item in list(trace.get("included_summary_ids") or []) if str(item)
            ],
            "included_note_ids": [
                str(item) for item in list(trace.get("included_note_ids") or []) if str(item)
            ],
            "included_durable_memory_ids": [
                str(item) for item in list(trace.get("included_durable_memory_ids") or []) if str(item)
            ],
            "excluded_candidates": [
                {
                    "id": str(item.get("id") or ""),
                    "reason": str(item.get("reason") or ""),
                }
                for item in list(trace.get("excluded_candidates") or [])
                if isinstance(item, dict)
            ],
            "conflicts": [
                {
                    "winner_id": str(item.get("winner_id") or ""),
                    "loser_id": str(item.get("loser_id") or ""),
                    "reason": str(item.get("reason") or ""),
                }
                for item in list(trace.get("conflicts") or [])
                if isinstance(item, dict)
            ],
            "token_budget": {
                "max_context_tokens": int(token_budget.get("max_context_tokens") or 0),
                "memory_tokens_used": int(token_budget.get("memory_tokens_used") or 0),
                "summary_tokens_used": int(token_budget.get("summary_tokens_used") or 0),
                "recent_turn_tokens_used": int(token_budget.get("recent_turn_tokens_used") or 0),
            },
            "prompt_block_order": [
                str(block.get("kind") or block.get("id") or "")
                for block in prompt_blocks
                if str(block.get("kind") or block.get("id") or "")
            ],
            "included_instruction_blocks": instruction_blocks,
            "memory_context_error": memory_error or None,
        }

    def _deterministic_meta_response(
        self,
        _query: str,
        *,
        context: AgentContext,
    ) -> str:
        personalization = (
            dict(context.personalization)
            if isinstance(context.personalization, dict)
            else {}
        )
        user_profile = (
            dict(personalization.get("user_profile_slice"))
            if isinstance(personalization.get("user_profile_slice"), dict)
            else {}
        )
        project_profile = (
            dict(personalization.get("project_profile_slice"))
            if isinstance(personalization.get("project_profile_slice"), dict)
            else {}
        )
        project_conventions = (
            dict(project_profile.get("project_conventions"))
            if isinstance(project_profile.get("project_conventions"), dict)
            else {}
        )
        ephemeral_hints = (
            dict(personalization.get("ephemeral_session_hints"))
            if isinstance(personalization.get("ephemeral_session_hints"), dict)
            else {}
        )
        chat_memory_notes = [
            str(note).strip()
            for note in list(ephemeral_hints.get("chat_memory_notes") or [])
            if str(note).strip()
        ]
        remembered_name = self._remembered_name_from_authoritative_context(
            context,
            chat_memory_notes=chat_memory_notes,
        )

        known: List[str] = []
        if remembered_name:
            known.append(f"you told me your name is {remembered_name}")
        language = str(user_profile.get("language", "") or "").strip()
        if language:
            known.append(f"your visible response language is {language}")
        tone = str(user_profile.get("tone", "") or "").strip()
        if tone:
            known.append(f"your preferred tone currently looks {tone}")
        project_id = str(context.project_id or "").strip()
        if project_id:
            known.append(f"we are working in project `{project_id}`")
        if context.attachment_paths:
            known.append(
                f"you attached {len(context.attachment_paths)} file(s) for this turn"
            )

        likely: List[str] = []
        description = str(project_conventions.get("description", "") or "").strip()
        if description:
            likely.append(description)
        if not likely and context.attachment_paths:
            likely.append("the attached files are probably relevant to the next step")

        unknown = [
            "the exact next outcome you want beyond the visible workspace context"
        ]
        if not remembered_name:
            unknown.insert(
                0, "your personal name or private details unless you tell me"
            )

        lines = [
            "I'm Fora, the intelligence working inside this workspace.",
            "",
            "Known right now:",
        ]
        lines.extend(
            [f"- {item}" for item in known]
            or ["- I only know the context that is visible in this workspace turn."]
        )
        lines.append("")
        lines.append("Likely context:")
        lines.extend(
            [f"- {item}" for item in likely]
            or ["- I can infer only limited local context from this turn."]
        )
        lines.append("")
        lines.append("I don't yet know:")
        lines.extend([f"- {item}" for item in unknown])
        return "\n".join(lines)

    def _remembered_name_from_authoritative_context(
        self,
        context: AgentContext,
        *,
        chat_memory_notes: List[str],
    ) -> str:
        candidates: List[str] = []
        candidates.extend(chat_memory_notes)
        bundle = (
            dict(context.memory_context_bundle)
            if isinstance(context.memory_context_bundle, dict)
            else {}
        )
        for key in ("durable_memories", "saved_context_notes"):
            for record in list(bundle.get(key) or []):
                if isinstance(record, dict):
                    candidates.append(str(record.get("content") or ""))
        for block in list(bundle.get("rendered_prompt_blocks") or []):
            if isinstance(block, dict):
                candidates.append(str(block.get("text") or ""))
        for instruction in list(bundle.get("instruction_blocks") or []):
            candidates.append(str(instruction or ""))

        for item in reversed([value for value in candidates if str(value).strip()]):
            match = NAME_MEMORY_PATTERN.search(str(item))
            if not match:
                continue
            candidate = re.split(
                r"[,.!?;]|\s+(?:and|but|because)\b",
                match.group(1),
                maxsplit=1,
            )[0]
            remembered = " ".join(candidate.split()).strip(" .,-'")
            if remembered:
                return remembered
        return ""

    def _deterministic_confirmation_response(
        self,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
        decision: Any,
    ) -> str:
        missing_information = list(turn_intent.missing_user_facts or [])
        if missing_information:
            return (
                "I need one focused confirmation before I proceed: "
                + ", ".join(missing_information)
                + "."
            )
        if turn_intent.primary_class == TurnClass.DESTRUCTIVE:
            return "This would cross that boundary and requires confirmation before I proceed."
        if (
            turn_intent.primary_class == TurnClass.EXTERNAL
            or action_context.is_external
        ):
            return "This requires confirmation before I use an external path."
        reason = str(getattr(decision, "reason", "") or "").strip()
        if reason:
            return f"This requires confirmation before I proceed: {reason}"
        return "This requires confirmation before I proceed."

    # ------------------------------------------------------------------
    # Deterministic pre-routing for inventory queries (Phase 3)
    # ------------------------------------------------------------------

    def _call_llm_with_fallback(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        requested_model = (
            str(context.session_overrides.get("selected_model_token") or model).strip()
            or str(model).strip()
        )
        hinted_provider, _resolved_model = self._split_provider_scoped_model(
            requested_model
        )
        strict_provider_scope = bool(hinted_provider)
        chain = (
            [requested_model]
            if strict_provider_scope
            else [requested_model]
            + [candidate for candidate in FALLBACK_CHAIN if candidate != requested_model]
        )
        last_error: Optional[Exception] = None

        for candidate in chain:
            try:
                response = self._call_llm_single(
                    messages=messages,
                    model=candidate,
                    tools=tools,
                    context=context,
                )
                response.model = response.model or candidate
                self.last_error = ""
                try:
                    self._turn_input_tokens += max(
                        0, int(getattr(response, "input_tokens", 0) or 0)
                    )
                    self._turn_output_tokens += max(
                        0, int(getattr(response, "output_tokens", 0) or 0)
                    )
                except Exception:
                    pass
                return response
            except Exception as exc:
                last_error = exc
                self.last_error = str(exc)
                if strict_provider_scope:
                    raise
                if self._is_provider_availability_error(exc):
                    continue

        provider_unavailable = (
            last_error is not None and self._is_provider_availability_error(last_error)
        )
        provider_hint = (
            self._provider_availability_hint(last_error)
            if provider_unavailable and last_error is not None
            else ""
        )
        text, clarifiers, test_proposals, custom_tests = self._deterministic_response(
            query=self._latest_user_text(messages),
            attached_context_items=context.attached_context_items,
            unresolved_vagueness_count=context.unresolved_vagueness_count,
            test_catalog=context.test_catalog,
            provider_unavailable=provider_unavailable,
            provider_hint=provider_hint,
        )
        self._last_deterministic_payload = (
            text,
            clarifiers,
            test_proposals,
            custom_tests,
        )
        return LLMResponse(text=text, tool_calls=[], raw={}, model="deterministic")

    @staticmethod
    def _is_provider_availability_error(exc: Exception) -> bool:
        message = str(exc).strip().lower()
        if not message:
            return False
        provider_error_markers = (
            "api key is required",
            "invalid api key",
            "authentication",
            "unauthorized",
            "forbidden",
            "insufficient_quota",
            "rate limit",
            "connection error",
            "connection refused",
            "all connection attempts failed",
            "timed out",
            "timeout",
            "proxy unavailable",
            "service unavailable",
            "temporarily unavailable",
            "could not be reached",
            "name or service not known",
            "nodename nor servname",
            "failed to establish a new connection",
            "proxy api key is required",
            "proxy unavailable",
            "proxy http error",
            # CLIProxy / Vertex message-shape failures should not hard-kill
            # non-strict fallback chains after local recovery already failed.
            "assistant message prefill",
            "must end with a user message",
            "invalid_request_error",
            "request contains an invalid argument",
        )
        return any(marker in message for marker in provider_error_markers)

    @staticmethod
    def _normalize_provider_id(provider_id: Any) -> str:
        token = str(provider_id or "").strip().lower()
        if not token:
            return ""
        return normalize_provider_id(token)

    @classmethod
    def _split_provider_scoped_model(cls, model: str) -> Tuple[str, str]:
        token = str(model or "").strip()
        if "/" not in token:
            return "", token

        provider_candidate, model_candidate = token.split("/", 1)
        provider_id = cls._normalize_provider_id(provider_candidate)
        if model_candidate.strip():
            return provider_id, model_candidate.strip()
        return "", token

    @staticmethod
    def _provider_availability_hint(exc: Exception) -> str:
        message = str(exc or "").strip().lower()
        if not message:
            return "Live provider is currently unavailable."
        if any(
            token in message
            for token in (
                "api key",
                "authentication",
                "unauthorized",
                "forbidden",
                "invalid api key",
                "401",
            )
        ):
            return "Live provider authentication failed. Check provider API key and connection settings."
        if any(
            token in message
            for token in (
                "rate limit",
                "quota",
                "429",
            )
        ):
            return "Live provider is rate limited or out of quota right now."
        return "Live provider could not be reached from this runtime."

    def _resolve_active_provider_ids(self) -> Tuple[List[str], bool]:
        sentinel = object()
        raw = self.plugin_manager.get_setting("plugin.providers.active", sentinel)
        explicit = raw is not sentinel
        if raw is sentinel:
            raw = ["openai", "nvidia_nim"]
        raw_items = raw if isinstance(raw, list) else [raw]
        tokens: List[str] = []
        for item in raw_items:
            normalized = self._normalize_provider_id(item)
            if normalized and normalized not in tokens:
                tokens.append(normalized)
        return (tokens or ["openai", "nvidia_nim"], explicit)

    @staticmethod
    def _append_provider_once(providers: List[str], provider_id: str) -> None:
        token = str(provider_id).strip().lower()
        if token and token not in providers:
            providers.append(token)

    def _provider_sequence_for_model(self, model: str) -> List[str]:
        providers: List[str] = []

        hinted_provider, resolved_model = self._split_provider_scoped_model(model)
        if hinted_provider and hinted_provider != "proxy":
            self._append_provider_once(providers, hinted_provider)

        active_provider_ids, has_explicit_active_providers = (
            self._resolve_active_provider_ids()
        )
        for provider_id in active_provider_ids:
            if provider_id != "proxy":
                self._append_provider_once(providers, provider_id)

        model_token = resolved_model or str(model).strip()
        if model_token in NVIDIA_MODELS or model_token.startswith(
            NVIDIA_MODEL_PREFIXES
        ):
            self._append_provider_once(providers, "nvidia_nim")

        # Auto-discover providers that have valid API keys available
        # (from environment variables, plugin settings, or OpenCode auth.json).
        # This ensures that when a user connects a provider through the UI,
        # it is automatically included in the fallback chain.
        _discovery_map = {
            "openai": lambda: bool(
                _resolve_workspace_provider_key(
                    "openai",
                    os.getenv("OPENAI_API_KEY"),
                    legacy_key=self.plugin_manager.get_setting(
                        "plugin.providers.openai.api_key", ""
                    ),
                )
            ),
            "nvidia_nim": lambda: bool(
                _resolve_workspace_provider_key(
                    "nvidia_nim",
                    os.getenv("NVIDIA_NIM_API_KEY"),
                    os.getenv("NVIDIA_API_KEY"),
                    os.getenv("JULIA_NVIDIA_API_KEY"),
                    legacy_key=self.config.nvidia_api_key
                    or self.plugin_manager.get_setting(
                        "plugin.providers.nvidia_nim.api_key", ""
                    ),
                )
            ),
            "netmind_nim": lambda: bool(
                _resolve_workspace_provider_key(
                    "netmind_nim",
                    os.getenv("NETMIND_API_KEY"),
                    os.getenv("JULIA_NETMIND_API_KEY"),
                    legacy_key=self.plugin_manager.get_setting(
                        "plugin.providers.netmind_nim.api_key", ""
                    ),
                )
            ),
        }

        # Add generic providers backed by the OpenAI-compatible transport.
        for auto_prov in GENERIC_OPENAI_COMPATIBLE_BASE_URLS:
            if auto_prov not in _discovery_map:
                # Capture `auto_prov` specifically inside lambda by defaulting it
                _discovery_map[auto_prov] = lambda p=auto_prov: bool(
                    _resolve_workspace_provider_key(
                        p,
                        os.getenv(f"{p.upper()}_API_KEY"),
                        legacy_key=self.plugin_manager.get_setting(
                            f"plugin.providers.{p}.api_key", ""
                        ),
                    )
                )

        # Only auto-discover providers when the user has not explicitly pinned
        # the active provider list. This keeps connected UI providers working
        # out of the box while preventing unrelated machine-level env vars from
        # silently reshaping an intentionally configured fallback chain.
        if not has_explicit_active_providers:
            for candidate_id, has_key_fn in _discovery_map.items():
                if candidate_id not in providers:
                    try:
                        if has_key_fn():
                            self._append_provider_once(providers, candidate_id)
                    except Exception:
                        pass

        self._append_provider_once(providers, "proxy")
        return providers

    def _call_llm_single(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        scope_tokens = bind_provider_runtime_scope(context.user_id)
        try:
            return self._call_llm_single_scoped(
                messages=messages,
                model=model,
                tools=tools,
                context=context,
            )
        finally:
            reset_provider_runtime_scope(scope_tokens)

    def _call_llm_single_scoped(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        openai_api_key = str(
            _resolve_workspace_provider_key(
                "openai",
                os.getenv("OPENAI_API_KEY"),
                legacy_key=self.plugin_manager.get_setting(
                    "plugin.providers.openai.api_key", ""
                ),
            )
        ).strip()
        openai_base_url = (
            str(
                os.getenv("OPENAI_BASE_URL")
                or self.plugin_manager.get_setting(
                    "plugin.providers.openai.base_url",
                    "https://api.openai.com/v1",
                )
            ).strip()
            or "https://api.openai.com/v1"
        )
        openai_auth_state = _read_opencode_auth_state("openai")

        nvidia_api_key = str(
            _resolve_workspace_provider_key(
                "nvidia_nim",
                os.getenv("NVIDIA_NIM_API_KEY"),
                os.getenv("NVIDIA_API_KEY"),
                os.getenv("JULIA_NVIDIA_API_KEY"),
                legacy_key=self.config.nvidia_api_key
                or self.plugin_manager.get_setting(
                    "plugin.providers.nvidia_nim.api_key", ""
                ),
            )
        ).strip()
        nvidia_base_url = (
            str(
                self.plugin_manager.get_setting(
                    "plugin.providers.nvidia_nim.base_url",
                    NVIDIA_BASE_URL,
                )
            ).strip()
            or NVIDIA_BASE_URL
        )

        netmind_api_key = str(
            _resolve_workspace_provider_key(
                "netmind_nim",
                os.getenv("NETMIND_API_KEY"),
                os.getenv("JULIA_NETMIND_API_KEY"),
                legacy_key=self.plugin_manager.get_setting(
                    "plugin.providers.netmind_nim.api_key", ""
                ),
            )
        ).strip()
        netmind_base_url = str(
            os.getenv("NETMIND_BASE_URL")
            or self.plugin_manager.get_setting(
                "plugin.providers.netmind_nim.base_url", ""
            )
        ).strip()

        hinted_provider, resolved_model = self._split_provider_scoped_model(model)
        strict_provider_scope = bool(hinted_provider)

        # Map generic or legacy model names to valid equivalents for each provider.
        _OPENAI_FALLBACK_MODEL = OPENAI_MODELS[0] if OPENAI_MODELS else "gpt-5"
        _NVIDIA_FALLBACK_MODEL = (
            NVIDIA_MODELS[0] if NVIDIA_MODELS else "deepseek-ai/deepseek-v3.2"
        )

        def _model_for_provider(provider_id: str, base_model: str) -> str:
            if strict_provider_scope and base_model:
                return base_model
            if provider_id == "openai":
                if not base_model:
                    return _OPENAI_FALLBACK_MODEL
                if base_model in OPENAI_MODELS:
                    return base_model
                return _OPENAI_FALLBACK_MODEL
            if provider_id in {"nvidia_nim", "netmind_nim"}:
                if (
                    not base_model
                    or base_model in LEGACY_REMOVED_MODELS
                    or base_model in OPENAI_MODELS
                ):
                    return _NVIDIA_FALLBACK_MODEL
                return base_model
            if provider_id == "proxy" and (
                not base_model or base_model in LEGACY_REMOVED_MODELS
            ):
                return _OPENAI_FALLBACK_MODEL
            return base_model

        last_error: Optional[Exception] = None
        provider_sequence = (
            [hinted_provider]
            if strict_provider_scope
            else self._provider_sequence_for_model(model)
        )
        for provider_id in provider_sequence:
            try:
                provider_model = _model_for_provider(provider_id, resolved_model)

                if provider_id == "openai":
                    has_explicit_openai_api_key = bool(
                        str(os.getenv("OPENAI_API_KEY") or "").strip()
                        or str(
                            self.plugin_manager.get_setting(
                                "plugin.providers.openai.api_key", ""
                            )
                            or ""
                        ).strip()
                    )
                    if (
                        openai_auth_state.get("type") == "oauth"
                        and openai_auth_state.get("present")
                        and not openai_auth_state.get("disconnected")
                        and not has_explicit_openai_api_key
                    ):
                        return self._call_openai_codex_oauth(
                            auth_state=dict(openai_auth_state),
                            provider_name="OpenAI",
                            no_choices_message="OpenAI returned no choices",
                            empty_response_message="OpenAI returned an empty response",
                            messages=messages,
                            model=provider_model,
                            tools=tools,
                            context=context,
                        )
                    return self._call_openai_compatible(
                        base_url=openai_base_url,
                        api_key=openai_api_key,
                        provider_name="OpenAI",
                        missing_api_key_message="OpenAI API key is required. Set OPENAI_API_KEY or update Settings > APIs > OpenAI API key.",
                        no_choices_message="OpenAI returned no choices",
                        empty_response_message="OpenAI returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id == "nvidia_nim":
                    return self._call_openai_compatible_streaming(
                        base_url=nvidia_base_url,
                        api_key=nvidia_api_key,
                        provider_name="NVIDIA",
                        missing_api_key_message="NVIDIA API key is required. Set NVIDIA_NIM_API_KEY/NVIDIA_API_KEY or update Settings > APIs > NVIDIA API key.",
                        no_choices_message="NVIDIA NIM returned no choices",
                        empty_response_message="NVIDIA NIM returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id == "netmind_nim":
                    if not netmind_base_url:
                        raise RuntimeError(
                            "NetMind base URL is required. Set NETMIND_BASE_URL or update Settings > APIs > NetMind base URL."
                        )
                    return self._call_openai_compatible_streaming(
                        base_url=netmind_base_url,
                        api_key=netmind_api_key,
                        provider_name="NetMind",
                        missing_api_key_message="NetMind API key is required. Set NETMIND_API_KEY or update Settings > APIs > NetMind API key.",
                        no_choices_message="NetMind returned no choices",
                        empty_response_message="NetMind returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id in GENERIC_OPENAI_COMPATIBLE_BASE_URLS:
                    generic_key = _resolve_workspace_provider_key(
                        provider_id,
                        os.getenv(f"{provider_id.upper()}_API_KEY"),
                        legacy_key=self.plugin_manager.get_setting(
                            f"plugin.providers.{provider_id}.api_key", ""
                        ),
                    )
                    default_base_url = GENERIC_OPENAI_COMPATIBLE_BASE_URLS[
                        provider_id
                    ]
                    generic_base_url = (
                        str(
                            self.plugin_manager.get_setting(
                                f"plugin.providers.{provider_id}.base_url",
                                default_base_url,
                            )
                        ).strip()
                        or default_base_url
                    )
                    provider_name = GENERIC_OPENAI_COMPATIBLE_DISPLAY_NAMES.get(
                        provider_id, provider_id.capitalize()
                    )
                    return self._call_openai_compatible(
                        base_url=generic_base_url,
                        api_key=generic_key,
                        provider_name=provider_name,
                        missing_api_key_message=f"{provider_name} API key is required. Connect it in Settings > Model Connections.",
                        no_choices_message=f"{provider_name} returned no choices",
                        empty_response_message=f"{provider_name} returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id != "proxy" and hasattr(self, "provider_registry"):
                    provider_model = _model_for_provider(provider_id, resolved_model)
                    request_messages = self._merge_messages_with_visual_context(
                        messages,
                        model=provider_model,
                        context=context,
                    )
                    return self.provider_registry.get_provider(provider_id).call(
                        messages=request_messages,
                        model=provider_model,
                        tools=tools,
                        timeout_seconds=self.config.timeout_seconds,
                        session_id=context.session_id,
                    )

                if provider_id == "proxy":
                    return self._call_via_proxy(
                        messages=messages,
                        model=resolved_model,
                        tools=tools,
                        context=context,
                    )
            except Exception as exc:
                last_error = exc
                if strict_provider_scope:
                    raise
                if self._is_provider_availability_error(exc):
                    continue
                continue

        if last_error is not None:
            raise last_error
        raise RuntimeError("No compatible model provider is configured.")

    def _call_via_proxy(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        system_parts: List[str] = []
        non_system_messages: List[Dict[str, Any]] = []

        for message in request_messages:
            role = str(message.get("role", "user"))
            content = message.get("content", "")
            if role == "system":
                if isinstance(content, str):
                    system_parts.append(content)
                elif isinstance(content, list):
                    text_fragments: List[str] = []
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            text_fragments.append(str(block.get("text", "")))
                    if text_fragments:
                        system_parts.append("\n".join(text_fragments))
                continue

            non_system_messages.append(self._to_messages_api_item(role, content))

        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": 1800,
            "system": "\n\n".join([item for item in system_parts if item]),
            "messages": non_system_messages,
        }

        if tools and self.config.tool_mode == "function_calling":
            payload["tools"] = tools

        try:
            response_json = self._post_messages(payload)
        except RuntimeError as exc:
            if not self._looks_like_multimodal_unsupported_error(exc):
                raise
            fallback_messages = self._merge_messages_with_visual_context(
                messages,
                model=model,
                context=context,
                text_only=True,
            )
            if fallback_messages == request_messages:
                raise

            fallback_system_parts: List[str] = []
            fallback_non_system_messages: List[Dict[str, Any]] = []
            for message in fallback_messages:
                role = str(message.get("role", "user"))
                content = message.get("content", "")
                if role == "system":
                    if isinstance(content, str):
                        fallback_system_parts.append(content)
                    elif isinstance(content, list):
                        text_fragments: List[str] = []
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text_fragments.append(str(block.get("text", "")))
                        if text_fragments:
                            fallback_system_parts.append("\n".join(text_fragments))
                    continue

                fallback_non_system_messages.append(
                    self._to_messages_api_item(role, content)
                )

            payload = {
                **payload,
                "system": "\n\n".join([item for item in fallback_system_parts if item]),
                "messages": fallback_non_system_messages,
            }
            response_json = self._post_messages(payload)
        text, tool_calls = self._extract_response_payload(response_json)
        if not text and not tool_calls:
            raise RuntimeError("Proxy returned an empty response")
        return LLMResponse(text=text, tool_calls=tool_calls, raw=response_json)

    def _call_openai_compatible(
        self,
        *,
        base_url: str,
        api_key: str,
        provider_name: str,
        missing_api_key_message: str,
        no_choices_message: str,
        empty_response_message: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
        reasoning_effort: str = "",
    ) -> LLMResponse:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                f"openai package is required for {provider_name} models. Install with: pip install openai"
            ) from exc

        if not api_key:
            raise RuntimeError(missing_api_key_message)

        client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=self.config.timeout_seconds,
            max_retries=0,
        )
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        try:
            from agents.providers.openai_provider import ensure_messages_end_with_user
        except Exception:
            ensure_messages_end_with_user = None  # type: ignore[assignment]
        safe_request_messages = (
            ensure_messages_end_with_user(request_messages)
            if ensure_messages_end_with_user is not None
            else request_messages
        )
        openai_messages = [
            self._to_openai_message(message) for message in safe_request_messages
        ]
        openai_tools = self._to_openai_tools(tools)

        request_payload: Dict[str, Any] = {
            "model": model,
            "messages": openai_messages,
            "max_tokens": 4096,
        }
        if openai_tools:
            request_payload["tools"] = openai_tools
            request_payload["tool_choice"] = "auto"

        def _request_completion(payload: Dict[str, Any]) -> Any:
            completion = None
            if reasoning_effort:
                payload_with_reasoning = dict(payload)
                payload_with_reasoning["reasoning"] = {"effort": reasoning_effort}
                try:
                    completion = client.chat.completions.create(
                        **payload_with_reasoning
                    )
                except TypeError:
                    completion = None
                except Exception as exc:
                    message = str(exc).lower()
                    if "reasoning" in message and any(
                        token in message
                        for token in {
                            "unknown",
                            "unsupported",
                            "invalid",
                            "unrecognized",
                        }
                    ):
                        completion = None
                    else:
                        raise RuntimeError(
                            f"{provider_name} unavailable: {exc}"
                        ) from exc

            if completion is None:
                try:
                    completion = client.chat.completions.create(**payload)
                except Exception as exc:
                    raise RuntimeError(f"{provider_name} unavailable: {exc}") from exc
            return completion

        try:
            completion = _request_completion(request_payload)
        except RuntimeError as exc:
            if not self._looks_like_multimodal_unsupported_error(exc):
                raise
            fallback_messages = self._merge_messages_with_visual_context(
                messages,
                model=model,
                context=context,
                text_only=True,
            )
            if fallback_messages == request_messages:
                raise
            safe_fallback = (
                ensure_messages_end_with_user(fallback_messages)
                if ensure_messages_end_with_user is not None
                else fallback_messages
            )
            fallback_payload = {
                **request_payload,
                "messages": [
                    self._to_openai_message(message) for message in safe_fallback
                ],
            }
            completion = _request_completion(fallback_payload)
        if not getattr(completion, "choices", None):
            raise RuntimeError(no_choices_message)

        message = completion.choices[0].message
        text = ""
        if isinstance(message.content, str):
            text = message.content.strip()
        elif isinstance(message.content, list):
            parts: List[str] = []
            for part in message.content:
                if isinstance(part, dict) and part.get("type") == "text":
                    parts.append(str(part.get("text", "")).strip())
            text = "\n".join([item for item in parts if item]).strip()

        tool_calls: List[ToolCall] = []
        raw_tool_calls = getattr(message, "tool_calls", None)
        if raw_tool_calls:
            for item in raw_tool_calls:
                function = getattr(item, "function", None)
                name = str(getattr(function, "name", "") or "").strip()
                args_raw = getattr(function, "arguments", {})
                args = self._coerce_json_object(args_raw)
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))

        if not text and not tool_calls:
            raise RuntimeError(empty_response_message)

        return LLMResponse(text=text, tool_calls=tool_calls, raw={})

    def _call_openai_compatible_streaming(
        self,
        *,
        base_url: str,
        api_key: str,
        provider_name: str,
        missing_api_key_message: str,
        no_choices_message: str,
        empty_response_message: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        if not api_key:
            raise RuntimeError(missing_api_key_message)

        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        if self._current_provider_tool_protocol(context) == TEXT_TOOL_PROTOCOL:
            request_messages = self._append_text_tool_protocol_to_latest_user(
                request_messages,
                tools,
            )
        provider_model = normalize_nvidia_model(model)
        request_timeout_seconds = nvidia_request_timeout_seconds(
            self.config.timeout_seconds
        )
        payload: Dict[str, Any] = {
            "model": provider_model,
            "messages": [
                self._to_openai_message(message)
                for message in nvidia_safe_messages(request_messages)
            ],
            "max_tokens": NVIDIA_MAX_COMPLETION_TOKENS,
            "stream": False,
        }
        del tools
        # NVIDIA-compatible endpoints stall when OpenAI tool schemas are attached.
        # Keep these requests text-only and rely on Forge's prompt/parser path.

        try:
            response = requests.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=(10, request_timeout_seconds),
            )
        except requests.Timeout as exc:
            raise RuntimeError(
                nvidia_timeout_message(
                    provider_name, provider_model, request_timeout_seconds
                )
            ) from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"{provider_name} unavailable: {exc}") from exc
        if response.status_code >= 400:
            detail = response.text.strip()
            raise RuntimeError(
                provider_http_error_message(
                    provider_name,
                    provider_model,
                    status_code=response.status_code,
                    detail=detail,
                )
            )

        try:
            response_json = response.json()
        except ValueError as exc:
            raise RuntimeError(f"{provider_name} returned a non-JSON response") from exc
        if not isinstance(response_json, dict):
            raise RuntimeError(f"{provider_name} returned a malformed response")

        text, tool_calls, has_choices = parse_openai_compatible_chat_response(
            response_json
        )
        if not has_choices:
            raise RuntimeError(no_choices_message)
        if not text and not tool_calls:
            raise RuntimeError(empty_response_message)
        return LLMResponse(
            text=text, tool_calls=tool_calls, raw=response_json, model=provider_model
        )

    def _call_openai_codex_oauth(
        self,
        *,
        auth_state: Dict[str, Any],
        provider_name: str,
        no_choices_message: str,
        empty_response_message: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        if not auth_state.get("access"):
            raise RuntimeError(
                "OpenAI browser authentication is incomplete. Reconnect OpenAI in Settings > Model Connections."
            )

        expires = int(auth_state.get("expires") or 0)
        if expires and expires <= int(time.time() * 1000) + 3_000:
            auth_state = _refresh_openai_oauth_state(auth_state)

        provider_models = codex_oauth_model_candidates(model)
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        user_text_parts: List[str] = []
        system_text_parts: List[str] = []
        for message in request_messages:
            role = str(message.get("role", "")).strip()
            content = message.get("content")
            if role == "system":
                if isinstance(content, str) and content.strip():
                    system_text_parts.append(content.strip())
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "text":
                            text = str(part.get("text", "")).strip()
                            if text:
                                system_text_parts.append(text)
                continue
            if role != "user":
                continue
            if isinstance(content, str):
                if content.strip():
                    user_text_parts.append(content.strip())
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = str(part.get("text", "")).strip()
                        if text:
                            user_text_parts.append(text)
        if self._current_provider_tool_protocol(context) == TEXT_TOOL_PROTOCOL:
            protocol = self._text_tool_protocol_block(tools)
            if protocol:
                system_text_parts.append(protocol)

        payload_base: Dict[str, Any] = {
            "instructions": "\n\n".join(
                [
                    "You are Forge, a helpful assistant. Answer the user directly and concisely.",
                    *[item for item in system_text_parts if item],
                ]
            ),
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": "\n\n".join(user_text_parts).strip() or "Hello.",
                        }
                    ],
                }
            ],
            "stream": True,
            "store": False,
        }

        headers = {
            "authorization": f"Bearer {str(auth_state.get('access') or '').strip()}",
            "originator": "opencode",
            "User-Agent": "forge/0.1.0",
            "Content-Type": "application/json",
        }
        account_id = str(auth_state.get("account_id") or "").strip()
        if account_id:
            headers["ChatGPT-Account-Id"] = account_id
        if context.session_id:
            headers["session_id"] = context.session_id

        response = None
        provider_model = provider_models[0]
        for provider_model in provider_models:
            payload = {"model": provider_model, **payload_base}
            response = requests.post(
                OPENAI_CODEX_API_ENDPOINT,
                headers=headers,
                json=payload,
                stream=True,
                timeout=(10, self.config.timeout_seconds),
            )
            if response.status_code < 400:
                break
            detail = response.text.strip()
            if (
                is_codex_oauth_unsupported_model_error(detail)
                and provider_model != provider_models[-1]
            ):
                continue
            raise RuntimeError(
                f"{provider_name} unavailable: {detail or f'HTTP {response.status_code}'}"
            )
        if response is None:
            raise RuntimeError(no_choices_message)

        text_parts: List[str] = []
        chunk_count = 0
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = (
                raw_line.decode("utf-8", errors="ignore")
                if isinstance(raw_line, bytes)
                else str(raw_line)
            )
            if not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if not data:
                continue
            try:
                parsed = json.loads(data)
            except Exception:
                continue
            chunk_count += 1
            event_type = str(parsed.get("type", "") or "")
            if event_type == "response.output_text.delta":
                delta = parsed.get("delta")
                if isinstance(delta, str) and delta:
                    text_parts.append(delta)
            elif event_type == "response.output_text.done":
                text = parsed.get("text")
                if isinstance(text, str) and text and not text_parts:
                    text_parts.append(text)

        if chunk_count == 0:
            raise RuntimeError(no_choices_message)
        text = "".join(text_parts).strip()
        if not text:
            raise RuntimeError(empty_response_message)
        return LLMResponse(
            text=text,
            tool_calls=self._parse_text_tool_calls(text),
            raw={},
            model=provider_model,
        )

    @staticmethod
    def _current_provider_tool_protocol(context: AgentContext) -> str:
        raw_capability = context.session_overrides.get("provider_tool_capability")
        capability = raw_capability if isinstance(raw_capability, dict) else {}
        return str(capability.get("tool_protocol", "") or "").strip()

    def _text_tool_protocol_block(self, tools: List[Dict[str, Any]]) -> str:
        rows: List[Dict[str, Any]] = []
        for tool in tools:
            if not isinstance(tool, dict):
                continue
            name = str(tool.get("name", "") or "").strip()
            if not name:
                continue
            rows.append(
                {
                    "name": name,
                    "description": str(tool.get("description", "") or ""),
                    "input_schema": tool.get("input_schema", {}),
                }
            )
        if not rows:
            return ""
        return (
            "TEXT_TOOL_PROTOCOL:\n"
            "When this request requires a workspace action, respond only with "
            "TOOL_CALLS JSON. Use no prose around the JSON. Use only these tools. "
            "If no tool is needed, answer normally.\n"
            f"AVAILABLE_TOOLS_JSON:{json.dumps(rows, ensure_ascii=True)}"
        )

    def _append_text_tool_protocol_to_latest_user(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        block = self._text_tool_protocol_block(tools)
        if not block:
            return messages
        updated = [dict(message) for message in messages]
        for index in range(len(updated) - 1, -1, -1):
            if str(updated[index].get("role", "")).strip() != "user":
                continue
            content = updated[index].get("content", "")
            if isinstance(content, str):
                updated[index]["content"] = f"{content.strip()}\n\n{block}".strip()
                return updated
            if isinstance(content, list):
                next_content = [dict(item) if isinstance(item, dict) else item for item in content]
                next_content.append({"type": "text", "text": block})
                updated[index]["content"] = next_content
                return updated
        updated.append({"role": "user", "content": block})
        return updated

    def _call_via_nvidia(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        api_key = _resolve_workspace_provider_key(
            "nvidia_nim",
            os.getenv("NVIDIA_NIM_API_KEY"),
            os.getenv("NVIDIA_API_KEY"),
            os.getenv("JULIA_NVIDIA_API_KEY"),
            legacy_key=self.config.nvidia_api_key,
        )
        return self._call_openai_compatible(
            base_url=NVIDIA_BASE_URL,
            api_key=api_key,
            provider_name="NVIDIA",
            missing_api_key_message="NVIDIA API key is required. Set it in Settings > NVIDIA API key.",
            no_choices_message="NVIDIA NIM returned no choices",
            empty_response_message="NVIDIA NIM returned an empty response",
            messages=messages,
            model=model,
            tools=tools,
            context=context,
        )

    def _build_multimodal_messages_for_model(
        self, model: str, context: AgentContext, *, text_only: bool = False
    ) -> List[Dict[str, Any]]:
        images = [blob for blob in context.image_bytes if blob]
        viewport = context.viewport_bytes if context.viewport_bytes else None
        if not images and not viewport:
            return []

        if not text_only and self._should_send_multimodal_messages(model):
            return self.vision_context.build_multimodal_messages(
                text="Attached visual context for this turn.",
                images=images,
                viewport=viewport,
            )

        description = self.vision_context.describe_images_for_text_only(
            images, viewport
        )
        if not description:
            return []
        return [{"role": "user", "content": description}]

    def _merge_messages_with_visual_context(
        self,
        messages: List[Dict[str, Any]],
        *,
        model: str,
        context: AgentContext,
        text_only: bool = False,
    ) -> List[Dict[str, Any]]:
        merged = [dict(message) for message in messages]
        merged.extend(
            self._build_multimodal_messages_for_model(
                model,
                context,
                text_only=text_only,
            )
        )
        return merged

    def _should_send_multimodal_messages(self, model: str) -> bool:
        enabled = {
            str(item).strip().lower()
            for item in VISION_ENABLED_MODELS
            if str(item).strip()
        }
        if not enabled:
            return True
        return str(model or "").strip().lower() in enabled

    def _looks_like_multimodal_unsupported_error(self, exc: Exception) -> bool:
        message = str(exc or "").strip().lower()
        if not message:
            return False
        if "unsupported" in message and "image" in message:
            return True
        return any(token in message for token in MULTIMODAL_UNSUPPORTED_ERROR_TOKENS)

    def _should_prefer_direct_visual_response(
        self, query: str, context: AgentContext
    ) -> bool:
        if not (context.image_bytes or context.viewport_bytes or context.has_images):
            return False
        if context.selected_tool_ids or context.selected_agent_ids:
            return False
        lowered = str(query or "").strip().lower()
        if not lowered:
            return True
        if VISUAL_MUTATION_QUERY_PATTERN.search(lowered):
            return False
        if VISUAL_ANALYSIS_QUERY_PATTERN.search(lowered):
            return True
        if "?" in lowered:
            return True
        return len(lowered.split()) <= 12

    def _post_messages(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        api_key = str(self.config.api_key or "").strip()
        if not api_key:
            raise RuntimeError(
                "Proxy API key is required. Set JULIA_PROXY_API_KEY/PROXY_API_KEY or update settings."
            )
        body = json.dumps(payload).encode("utf-8")

        try:
            response = fetch_url_bytes(
                f"{self.config.base_url.rstrip('/')}/v1/messages",
                method="POST",
                data=body,
                headers={
                    "content-type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=self.config.timeout_seconds,
            )
            raw = response.body.decode("utf-8", errors="replace")
        except HttpRequestError as exc:
            detail = exc.body.decode("utf-8", errors="replace")
            message = detail.strip().splitlines()[0] if detail.strip() else str(exc)
            raise RuntimeError(f"Proxy HTTP error {exc.status}: {message}") from exc
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Proxy unavailable: {exc}") from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Proxy returned non-JSON response") from exc

        if not isinstance(parsed, dict):
            raise RuntimeError("Unexpected proxy response shape")
        return parsed

    def _extract_response_payload(
        self, payload: Dict[str, Any]
    ) -> Tuple[str, List[ToolCall]]:
        text_parts: List[str] = []
        tool_calls: List[ToolCall] = []

        content = payload.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    text = str(block.get("text", "")).strip()
                    if text:
                        text_parts.append(text)
                elif block_type in {"tool_use", "tool_call", "function_call"}:
                    name = str(
                        block.get("name") or block.get("tool_name") or ""
                    ).strip()
                    args = self._coerce_json_object(
                        block.get("input", block.get("arguments", {}))
                    )
                    if name:
                        tool_calls.append(ToolCall(name=name, arguments=args))

        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            text_parts.append(output_text.strip())

        text_value = payload.get("text")
        if isinstance(text_value, str) and text_value.strip():
            text_parts.append(text_value.strip())

        payload_tool_calls = payload.get("tool_calls")
        if isinstance(payload_tool_calls, list):
            for item in payload_tool_calls:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                args = self._coerce_json_object(item.get("arguments", {}))
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))

        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                message = first.get("message")
                if isinstance(message, dict):
                    message_text = message.get("content")
                    if isinstance(message_text, str) and message_text.strip():
                        text_parts.append(message_text.strip())

                    message_tool_calls = message.get("tool_calls")
                    if isinstance(message_tool_calls, list):
                        for item in message_tool_calls:
                            if not isinstance(item, dict):
                                continue
                            function = item.get("function")
                            if isinstance(function, dict):
                                name = str(function.get("name", "")).strip()
                                args = self._coerce_json_object(
                                    function.get("arguments", {})
                                )
                            else:
                                name = str(item.get("name", "")).strip()
                                args = self._coerce_json_object(
                                    item.get("arguments", {})
                                )
                            if name:
                                tool_calls.append(ToolCall(name=name, arguments=args))

        text = "\n".join(
            [
                fragment
                for fragment in text_parts
                if isinstance(fragment, str) and fragment
            ]
        ).strip()
        return text, tool_calls

    # ------------------------------------------------------------------
    # Tool extraction and execution
    # ------------------------------------------------------------------

    def _build_output(
        self, query: str, final_text: str, model_used: str
    ) -> AgentOutput:
        tags = self._extract_tags(query)

        if self._last_deterministic_payload is not None:
            response_text, clarifiers, test_proposals, custom_tests = (
                self._last_deterministic_payload
            )
        else:
            (
                response_text,
                clarifiers,
                test_proposals,
                custom_tests,
            ) = self._parse_structured_blocks(final_text)

        if not response_text.strip():
            # Never default to bare "Done." when tools may have failed.
            fallback = self._final_response_from_steps(query)
            response_text = final_text.strip() or fallback or "I could not finish cleanly."
        response_text = self._public_safe_response(response_text)

        steps_payload = self._steps_to_dict()
        annotation = dict(self._last_output_annotation)
        try:
            from system.kernel.create_finish_gate import (
                evaluate_create_finish_gate,
                sanitize_public_text_for_create_finish,
            )

            gate = evaluate_create_finish_gate(
                steps=steps_payload,
                status=annotation.get("status") or "complete",
                annotation=annotation,
            )
            if not gate.may_complete:
                annotation["status"] = gate.status
                annotation["classification"] = (
                    str(annotation.get("classification") or "").strip()
                    or "create_finish_blocked"
                )
                annotation["blocker_reason"] = gate.blocker_reason
                annotation["create_finish_gate"] = gate.to_dict()
                # Prefer explicit failure summary, but keep useful non-tool prose.
                failure_summary = self._friendly_tool_execution_summary_from_steps()
                if failure_summary and "failed" in failure_summary.lower():
                    response_text = self._apply_failure_honesty_to_public_text(
                        response_text, failure_summary
                    )
                else:
                    response_text = sanitize_public_text_for_create_finish(
                        response_text,
                        gate,
                    )
        except Exception:
            pass

        return AgentOutput(
            response=response_text,
            clarifying_questions=clarifiers,
            tags=tags,
            test_proposals=test_proposals,
            custom_tests=custom_tests,
            steps=steps_payload,
            model_used=model_used,
            annotation=annotation,
            tokens={
                "input": max(0, int(getattr(self, "_turn_input_tokens", 0) or 0)),
                "output": max(0, int(getattr(self, "_turn_output_tokens", 0) or 0)),
            },
        )

    def _steps_to_dict(self) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for step in self.steps:
            payload.append(
                {
                    "thought": step.thought,
                    "tool_calls": [
                        {"name": call.name, "arguments": dict(call.arguments)}
                        for call in step.tool_calls
                    ],
                    "observations": [
                        {
                            "tool_name": observation.tool_name,
                            "result": observation.result,
                            "success": observation.success,
                            "error": observation.error,
                        }
                        for observation in step.observations
                    ],
                    "annotation": dict(step.annotation),
                }
            )
        return payload

    def _final_response_from_steps(self, _query: str | None = None) -> str:
        if not self.steps:
            return "I processed your request."
        summary = self._friendly_tool_execution_summary_from_steps(query=_query or "")
        if summary:
            return summary
        # If tools ran but produced no friendly summary, never claim vague success.
        for step in reversed(self.steps):
            if not step.observations:
                continue
            failed = [obs for obs in step.observations if self._observation_is_failure(obs)]
            if failed:
                honest = self._build_honest_tool_public_summary(
                    list(step.tool_calls or []),
                    list(step.observations),
                )
                if honest:
                    return honest
                first = failed[0]
                name = self._observation_tool_name(first)
                error = self._observation_error_text(first)
                return f"I tried to run `{name}`, but it failed: {error}"
            names = [
                str(getattr(obs, "tool_name", "") or "").strip()
                for obs in step.observations
                if str(getattr(obs, "tool_name", "") or "").strip()
            ]
            if names:
                return (
                    f"I ran `{names[0]}` and got results, but could not form a final answer. "
                    f"Ask me to summarize."
                )
            break
        return "I could not finish a clean answer for that turn. Please try again."

    # ------------------------------------------------------------------
    # Compatibility fallback for older marker-shaped outputs.
    # ------------------------------------------------------------------
    def _parse_structured_blocks(
        self, text: str
    ) -> Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
        marker_pattern = re.compile(
            r"^\s*(CLARIFY|PROPOSE_TEST|CUSTOM_TEST)\s*:\s*$",
            re.IGNORECASE,
        )

        response_lines: List[str] = []
        blocks: Dict[str, List[str]] = {
            "CLARIFY": [],
            "PROPOSE_TEST": [],
            "CUSTOM_TEST": [],
        }
        active: Optional[str] = None

        for raw_line in text.splitlines():
            match = marker_pattern.match(raw_line)
            if match:
                active = match.group(1).upper()
                continue
            if active is None:
                response_lines.append(raw_line)
                continue
            blocks[active].append(raw_line)

        response_text = "\n".join(response_lines).strip()
        clarifiers = self._extract_clarifiers("\n".join(blocks["CLARIFY"]))
        test_proposals = self._parse_structured_payload(blocks["PROPOSE_TEST"])
        custom_tests = self._parse_structured_payload(blocks["CUSTOM_TEST"])

        if not response_text:
            if clarifiers:
                response_text = "I need a few clarifications before proceeding."
            elif test_proposals or custom_tests:
                response_text = "I prepared test options for you."

        return response_text, clarifiers, test_proposals, custom_tests

    def _extract_clarifiers(self, text: str) -> List[str]:
        clarifiers: List[str] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            line = re.sub(r"^[-*]\s*", "", line)
            line = re.sub(r"^\d+[.)]\s*", "", line)
            if line:
                clarifiers.append(line)
        return clarifiers

    def _parse_structured_payload(self, lines: List[str]) -> List[Dict[str, Any]]:
        payload_text = "\n".join(lines).strip()
        if not payload_text:
            return []

        parsed_items: List[Dict[str, Any]] = []
        if payload_text.startswith("{") or payload_text.startswith("["):
            parsed = self._try_json_load(payload_text)
            if isinstance(parsed, dict):
                parsed_items.append(parsed)
            elif isinstance(parsed, list):
                parsed_items.extend([item for item in parsed if isinstance(item, dict)])

        if parsed_items:
            return parsed_items

        fallback = self._parse_legacy_payload(payload_text)
        return [fallback] if fallback else []

    def _parse_legacy_payload(self, payload_text: str) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        parameter_lines: List[str] = []
        lines = payload_text.splitlines()
        index = 0
        while index < len(lines):
            raw_line = lines[index]
            stripped = raw_line.strip()
            if not stripped:
                index += 1
                continue

            if stripped.lower() == "parameters:":
                index += 1
                while index < len(lines):
                    child = lines[index]
                    child_text = child.strip()
                    if not child_text:
                        index += 1
                        continue
                    if child.startswith("  ") or child.startswith("\t"):
                        parameter_lines.append(child_text)
                        index += 1
                        continue
                    break
                continue

            if stripped.lower() == "code:":
                code_lines: List[str] = []
                index += 1
                while index < len(lines):
                    child = lines[index]
                    child_text = child.strip()
                    if not child_text:
                        code_lines.append("")
                        index += 1
                        continue
                    if child.startswith("  "):
                        code_lines.append(child[2:])
                        index += 1
                        continue
                    if child.startswith("\t"):
                        code_lines.append(child.lstrip("\t"))
                        index += 1
                        continue
                    break
                data["code"] = "\n".join(code_lines).rstrip("\n")
                continue

            if ":" in stripped:
                key, value = stripped.split(":", 1)
                data[key.strip().lower().replace(" ", "_")] = value.strip()
            index += 1

        if parameter_lines:
            parameters: Dict[str, Any] = {}
            for line in parameter_lines:
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip()
                parsed_value: Any = value.strip()
                if re.fullmatch(r"-?\d+", str(parsed_value)):
                    parsed_value = int(str(parsed_value))
                elif re.fullmatch(r"-?\d+(\.\d+)?", str(parsed_value)):
                    parsed_value = float(str(parsed_value))
                elif str(parsed_value).lower() in {"true", "false"}:
                    parsed_value = str(parsed_value).lower() == "true"
                parameters[key] = parsed_value
            data["parameters"] = parameters

        return data

    # ------------------------------------------------------------------
    # Deterministic fallback + heuristics
    # ------------------------------------------------------------------
    def _deterministic_response(
        self,
        query: str,
        attached_context_items: int,
        unresolved_vagueness_count: int,
        test_catalog: str,
        provider_unavailable: bool = False,
        provider_hint: str = "",
    ) -> Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
        if provider_unavailable:
            clarifiers: List[str] = []
            response_lines = [
                "Live provider calls are currently unavailable, so I switched to local guidance mode using the current workspace context.",
                "Mode status: live unavailable; local guidance available.",
            ]
            hint = str(provider_hint).strip()
            if hint:
                response_lines.append(hint)
            response_lines.append(
                "To restore live responses, connect a reachable model provider in Settings > Model Connections."
            )
        else:
            clarifiers = self._build_clarifiers(query)
            response_lines = [
                "I can continue in local guidance mode using the current workspace context.",
            ]
        test_proposals: List[Dict[str, Any]] = []
        custom_tests: List[Dict[str, Any]] = []

        if attached_context_items > 0:
            response_lines.append(
                f"Using {attached_context_items} attached context item(s) for this turn."
            )

        if unresolved_vagueness_count > 0:
            response_lines.append(
                f"There are {unresolved_vagueness_count} unresolved clarification item(s)."
            )

        if clarifiers:
            response_lines.append("I need these clarifications:")
            response_lines.extend([f"- {question}" for question in clarifiers])

        if test_catalog.strip() and self._looks_like_test_query(query):
            fallback_proposal = self._fallback_test_proposal(query)
            if fallback_proposal:
                test_proposals.append(fallback_proposal)
                response_lines.append(
                    "I prepared a fallback test option. Review parameters and run when ready."
                )

        return "\n".join(response_lines), clarifiers, test_proposals, custom_tests

    def _extract_tags(self, query: str) -> List[str]:
        lower = query.lower()
        tags: List[str] = []
        for keyword, tag in self.TAG_KEYWORDS.items():
            if keyword in lower and tag not in tags:
                tags.append(tag)
        if not tags:
            tags.append("general")
        return tags

    def _looks_vague(self, query: str) -> bool:
        lower = query.lower()
        if len(lower) < 30:
            return True

        word_hits = sum(1 for token in self.VAGUE_WORDS if token in lower)
        open_ended = bool(re.search(r"\b(help|make|build|create)\b", lower))
        has_numbers = bool(re.search(r"\d", lower))
        word_count = len(lower.split())

        if word_hits >= 1:
            return True
        # Open-ended verbs only indicate vagueness for short queries;
        # multi-word requests (5+ words) with a clear noun phrase are specific.
        if open_ended and not has_numbers and word_count < 5:
            return True
        return False

    def _build_clarifiers(self, query: str) -> List[str]:
        if not self._looks_vague(query):
            return []

        lower = query.lower()
        questions = [
            "What specific outcome should this produce for you?",
            "Which constraints matter most right now: style, dimensions, or speed?",
        ]

        if any(token in lower for token in ("3d", "model", "mesh", "geometry")):
            questions.append(
                "Do you want a quick concept model or a more detailed geometry draft?"
            )
        elif any(token in lower for token in ("image", "look", "visual", "reference")):
            questions.append(
                "Should the visual direction be realistic, stylized, or diagram-like?"
            )
        else:
            questions.append(
                "Should I prepare image context, 3D context, or both for the next step?"
            )

        return questions

    def _looks_like_test_query(self, query: str) -> bool:
        lower = query.lower()
        return any(
            token in lower
            for token in (
                "test",
                "stress",
                "load",
                "stability",
                "impact",
                "drop",
                "validate",
                "simulation",
            )
        )

    def _fallback_test_proposal(self, query: str) -> Dict[str, Any]:
        lower = query.lower()
        if any(token in lower for token in ("drop", "impact")):
            return {
                "id": "drop_impact",
                "name": "Drop Impact Test",
                "reason": "Query mentions impact/drop behavior.",
                "parameters": {"drop_height_m": 0.3, "mass_kg": 20, "surface": "wood"},
                "compute": "cpu/small",
                "model": "chair",
            }
        if any(token in lower for token in ("stability", "tilt", "tip")):
            return {
                "id": "stability_tilt",
                "name": "Stability Tilt Test",
                "reason": "Query asks about stability behavior.",
                "parameters": {"tilt_angle_deg": 15, "direction": "forward"},
                "compute": "cpu/micro",
                "model": "chair",
            }
        if any(token in lower for token in ("fit", "clearance", "dimension")):
            return {
                "id": "bounding_fit",
                "name": "Bounding Fit Test",
                "reason": "Query asks about dimension and fit constraints.",
                "parameters": {
                    "max_width_cm": 120,
                    "max_depth_cm": 80,
                    "max_height_cm": 100,
                },
                "compute": "cpu/micro",
                "model": "chair",
            }
        if "stress" in lower:
            return {
                "id": "stress_analysis",
                "name": "Mesh Stress Scan",
                "reason": "Query asks for stress analysis.",
                "parameters": {"load_kg": 120, "safety_target": 2.0},
                "compute": "gpu/xsmall",
                "model": "chair",
            }
        return {
            "id": "load_static",
            "name": "Static Load Test",
            "reason": "Default fallback test for structural validation.",
            "parameters": {"load_kg": 100, "load_point": "center_top"},
            "compute": "cpu/small",
            "model": "chair",
        }

    # ------------------------------------------------------------------
    # Utility helpers
    # ------------------------------------------------------------------
    def _latest_user_text(self, messages: List[Dict[str, Any]]) -> str:
        for message in reversed(messages):
            if message.get("role") != "user":
                continue
            content = message.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text = str(block.get("text", "")).strip()
                        if text:
                            return text
        return ""

    def _to_messages_api_item(self, role: str, content: Any) -> Dict[str, Any]:
        if isinstance(content, list):
            blocks: List[Dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    blocks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image":
                    source = block.get("source")
                    if isinstance(source, dict):
                        blocks.append({"type": "image", "source": source})
            if not blocks:
                blocks = [{"type": "text", "text": str(content)}]
            return {"role": role, "content": blocks}
        return {"role": role, "content": [{"type": "text", "text": str(content)}]}

    def _to_openai_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        role = str(message.get("role", "user"))
        content = message.get("content", "")
        if isinstance(content, str):
            return {"role": role, "content": content}

        if isinstance(content, list):
            chunks: List[Dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    chunks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image":
                    source = block.get("source")
                    if not isinstance(source, dict):
                        continue
                    data = str(source.get("data", "")).strip()
                    media_type = str(source.get("media_type", "image/png"))
                    if data:
                        chunks.append(
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{media_type};base64,{data}",
                                },
                            }
                        )
            if chunks:
                return {"role": role, "content": chunks}

        return {"role": role, "content": str(content)}

    def _to_openai_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for tool in tools:
            name = str(tool.get("name", "")).strip()
            if not name:
                continue
            parameters = self._sanitize_openai_tool_schema(tool.get("input_schema", {}))
            payload.append(
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": str(tool.get("description", "")),
                        "parameters": parameters,
                    },
                }
            )
        return payload

    def _sanitize_openai_tool_schema(self, schema: Any) -> Dict[str, Any]:
        if not isinstance(schema, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}

        allowed_keys = {
            "type",
            "properties",
            "required",
            "description",
            "enum",
            "items",
            "additionalProperties",
        }

        def _sanitize(node: Any) -> Any:
            if not isinstance(node, dict):
                return node
            cleaned: Dict[str, Any] = {}
            for key, value in node.items():
                if key not in allowed_keys:
                    continue
                if key == "properties" and isinstance(value, dict):
                    cleaned[key] = {
                        str(prop): _sanitize(prop_schema)
                        for prop, prop_schema in value.items()
                        if isinstance(prop, str)
                    }
                    continue
                if key == "items":
                    cleaned[key] = _sanitize(value)
                    continue
                cleaned[key] = value
            if cleaned.get("type") == "object":
                cleaned.setdefault("properties", {})
                cleaned.setdefault("additionalProperties", False)
            if cleaned.get("type") == "array" and not isinstance(
                cleaned.get("items"), dict
            ):
                cleaned["items"] = {"type": "string"}
            return cleaned

        normalized = _sanitize(schema)
        if not isinstance(normalized, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}
        normalized.setdefault("type", "object")
        if normalized.get("type") == "object":
            normalized.setdefault("properties", {})
            normalized.setdefault("additionalProperties", False)
        if normalized.get("type") == "array" and "items" not in normalized:
            normalized["items"] = {"type": "string"}
        return normalized

    def _coerce_json_object(self, value: Any) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        if isinstance(value, str):
            parsed = self._try_json_load(value)
            if isinstance(parsed, dict):
                return parsed
        return {}

    def _try_json_load(self, text: str) -> Any:
        try:
            return json.loads(text)
        except Exception:
            return None
