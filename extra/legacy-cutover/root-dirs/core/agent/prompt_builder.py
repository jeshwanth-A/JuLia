"""Prompt construction helpers for ReactAgent."""

from __future__ import annotations

from typing import Any, Dict, List

from .react_agent import AgentContext, ReactAgent


def build_prompt(
    agent: ReactAgent, query: str, context: AgentContext
) -> List[Dict[str, Any]]:
    return agent._build_prompt(query, context)


def system_prompt(agent: ReactAgent, context: AgentContext) -> str:
    return agent._system_prompt(context)


def build_multimodal_messages_for_model(
    agent: ReactAgent,
    messages: List[Dict[str, Any]],
    context: AgentContext,
    model: str,
) -> List[Dict[str, Any]]:
    return agent._build_multimodal_messages_for_model(messages, context, model)
