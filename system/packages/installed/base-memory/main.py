"""Base memory plugin."""

from __future__ import annotations

from system.kernel.summarized_memory import SummarizedMemory


class SlidingWindowMemory:
    """Simple fixed-size memory without summarization."""

    def __init__(self, window_size: int = 20):
        self.window_size = max(1, int(window_size))
        self.recent = []

    def clear(self):
        self.recent = []

    def add_turn(self, role: str, content: str):
        text = " ".join(str(content).split())
        if not text:
            return
        self.recent.append({"role": str(role or "user"), "content": text})
        if len(self.recent) > self.window_size:
            self.recent = self.recent[-self.window_size :]

    def get_context(self):
        return [dict(item) for item in self.recent]



def register(memory_registry):
    memory_registry.register("summarized", SummarizedMemory)
    memory_registry.register("sliding_window", SlidingWindowMemory)


def unregister(memory_registry):
    memory_registry.unregister("summarized")
    memory_registry.unregister("sliding_window")
