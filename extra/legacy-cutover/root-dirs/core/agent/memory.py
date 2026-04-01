"""Conversation memory helpers used by the ReAct agent."""

from __future__ import annotations

from typing import Any, Dict, List

from .react_agent import ReactAgent


def latest_user_text(agent: ReactAgent, messages: List[Dict[str, Any]]) -> str:
    return agent._latest_user_text(messages)


def steps_to_dict(agent: ReactAgent) -> List[Dict[str, Any]]:
    return agent._steps_to_dict()


def final_response_from_steps(agent: ReactAgent) -> str:
    return agent._final_response_from_steps()
