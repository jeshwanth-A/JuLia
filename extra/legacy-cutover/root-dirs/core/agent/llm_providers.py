"""LLM provider call helpers for ReactAgent."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .react_agent import AgentContext, LLMResponse, ReactAgent


def call_llm_with_fallback(
    agent: ReactAgent,
    messages: List[Dict[str, Any]],
    tool_schemas: Optional[List[Dict[str, Any]]] = None,
    *,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_llm_with_fallback(messages, tool_schemas, context=context)


def call_llm_single(
    agent: ReactAgent,
    model: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    *,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_llm_single(model, messages, tools, context=context)


def call_via_proxy(
    agent: ReactAgent,
    model: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    *,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_via_proxy(model, messages, tools, context=context)


def call_via_openai(
    agent: ReactAgent,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    *,
    base_url: str,
    api_key: str,
    model: str,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_openai_compatible(
        messages,
        tools,
        base_url=base_url,
        api_key=api_key,
        model=model,
        context=context,
    )


def call_via_anthropic(
    agent: ReactAgent,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    *,
    base_url: str,
    api_key: str,
    model: str,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_openai_compatible(
        messages,
        tools,
        base_url=base_url,
        api_key=api_key,
        model=model,
        context=context,
    )


def call_via_nvidia(
    agent: ReactAgent,
    model: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    *,
    context: Optional[AgentContext] = None,
) -> LLMResponse:
    return agent._call_via_nvidia(model, messages, tools, context=context)
