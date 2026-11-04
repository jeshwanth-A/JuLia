"""Sliding-window memory with optional summarization."""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional


Message = Dict[str, str]
MAX_SUMMARY_CHARS = 4000
logger = logging.getLogger(__name__)


class SummarizedMemory:
    """Stores recent turns and compacts older context into one summary string."""

    def __init__(
        self,
        window_size: int = 20,
        summarizer: Optional[Callable[[List[Message]], str]] = None,
    ):
        self.window_size = max(6, int(window_size))
        self.summary: str = ""
        self.recent: List[Message] = []
        self._summarizer = summarizer

    def clear(self) -> None:
        self.summary = ""
        self.recent = []

    def add_turn(self, role: str, content: str) -> None:
        text = " ".join(str(content).split())
        if not text:
            return

        self.recent.append({"role": str(role or "user"), "content": text})
        if len(self.recent) <= self.window_size:
            return

        overflow = len(self.recent) - self.window_size
        chunk_size = max(2, overflow)
        batch = self.recent[:chunk_size]
        batch_summary = self._summarize_batch(batch)
        self.recent = self.recent[chunk_size:]
        if batch_summary:
            if self.summary:
                self.summary = f"{self.summary} {batch_summary}".strip()
            else:
                self.summary = batch_summary
        if len(self.summary) > MAX_SUMMARY_CHARS:
            self.summary = "..." + self.summary[-(MAX_SUMMARY_CHARS - 3):]

    def get_context(self) -> List[Message]:
        """Return summary message (if any) plus recent turns."""
        context: List[Message] = []
        if self.summary:
            context.append(
                {
                    "role": "system",
                    "content": f"Conversation summary: {self.summary}",
                }
            )
        context.extend(dict(message) for message in self.recent)
        return context

    def _summarize_batch(self, messages: List[Message]) -> str:
        """Condense old turns with optional LLM-assisted summarizer."""
        if not messages:
            return ""

        if self._summarizer is not None:
            try:
                candidate = " ".join(self._summarizer(messages).split())
                if candidate:
                    return candidate
            except Exception as exc:
                logger.debug("Summarizer callback failed; using fallback summary: %s", exc)

        fragments: List[str] = []
        for message in messages:
            role = str(message.get("role", "user"))
            content = " ".join(str(message.get("content", "")).split())
            if not content:
                continue
            if len(content) > 120:
                content = content[:117] + "..."
            prefix = "U" if role == "user" else "A"
            fragments.append(f"{prefix}:{content}")

        if not fragments:
            return ""

        merged = " | ".join(fragments)
        if len(merged) > 700:
            return merged[:697] + "..."
        return merged
