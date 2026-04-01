"""Tool parsing and execution helpers for ReactAgent."""

from __future__ import annotations

from typing import List

from .react_agent import LLMResponse, Observation, ReactAgent, ToolCall


def extract_tool_calls(agent: ReactAgent, response: LLMResponse) -> List[ToolCall]:
    return agent._extract_tool_calls(response)


def parse_text_tool_calls(agent: ReactAgent, text: str) -> List[ToolCall]:
    return agent._parse_text_tool_calls(text)


def execute_tools(agent: ReactAgent, tool_calls: List[ToolCall]) -> List[Observation]:
    return agent._execute_tools(tool_calls)
