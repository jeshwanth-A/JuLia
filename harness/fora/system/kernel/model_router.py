"""Model routing helpers for the ReAct agent."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, Mapping, Optional


PRESET_NAMES = ("quick", "design", "tools", "reasoning", "codegen")


DEFAULT_PRESET_DESCRIPTIONS: Dict[str, str] = {
    "quick": "Fast clarifications and lightweight turns",
    "design": "Multimodal and design-heavy prompts",
    "tools": "Function calling and tool orchestration",
    "reasoning": "Deeper analysis for complex tradeoffs",
    "codegen": "Code and test generation",
}


@dataclass
class ModelPreset:
    """A named user-configurable model preset."""

    name: str
    model_id: str
    description: str


class ModelRouter:
    """Routes tasks to user-defined model presets."""

    def __init__(
        self,
        presets: Optional[Mapping[str, str]] = None,
        routing_mode: str = "manual",
        active_model: Optional[str] = "",
    ):
        self.presets: Dict[str, ModelPreset] = {}
        self.routing_mode = "manual"
        self.active_model = str(active_model).strip() if active_model is not None else ""
        self.apply_settings(
            presets=presets,
            routing_mode=routing_mode,
            active_model=active_model,
        )

    def apply_settings(
        self,
        *,
        presets: Optional[Mapping[str, str]] = None,
        routing_mode: Optional[str] = None,
        active_model: Optional[str] = None,
    ) -> None:
        """Update router state from runtime settings."""
        merged = (
            {}
            if presets is not None
            else {
                name: preset.model_id
                for name, preset in self.presets.items()
                if preset.model_id
            }
        )
        if presets is not None:
            for name, model_id in presets.items():
                key = str(name).strip().lower()
                value = str(model_id).strip()
                if key in PRESET_NAMES:
                    if value:
                        merged[key] = value
                    else:
                        merged.pop(key, None)

        self.presets = {
            name: ModelPreset(
                name=name,
                model_id=model_id,
                description=DEFAULT_PRESET_DESCRIPTIONS.get(name, name.title()),
            )
            for name in PRESET_NAMES
            for model_id in [merged.get(name, "")]
            if model_id
        }

        if routing_mode is not None:
            mode = str(routing_mode).strip().lower()
            self.routing_mode = "automatic" if mode == "automatic" else "manual"

        if active_model is not None:
            self.active_model = str(active_model).strip()

        if not self.active_model:
            quick = self.presets.get("quick")
            if quick is not None:
                self.active_model = quick.model_id

    def route(self, task_type: str) -> str:
        """Return the model id for a classified task."""
        if self.routing_mode != "automatic":
            if not self.active_model:
                raise ValueError("no model configured for routing")
            return self.active_model

        normalized = str(task_type).strip().lower()
        mapping = {
            "clarify": "quick",
            "quick": "quick",
            "tool_use": "tools",
            "design": "design",
            "multimodal": "design",
            "reasoning": "reasoning",
            "code_generation": "codegen",
        }
        preset_name = mapping.get(normalized, "quick")
        preset = self.presets.get(preset_name)
        if preset is None:
            if not self.active_model:
                raise ValueError("no model configured for routing")
            return self.active_model
        return preset.model_id

    def classify_task(self, query: str, has_tools: bool, has_images: bool) -> str:
        """Heuristic task classifier used by automatic routing mode."""
        text = " ".join(str(query).split()).lower()
        if has_images:
            return "multimodal"

        if re.search(r"\b(code|python|script|unit test|test code|function)\b", text):
            return "code_generation"

        if has_tools and re.search(
            r"\b(run|set|adjust|export|fetch|generate|test|analyze)\b", text
        ):
            return "tool_use"

        if re.search(
            r"\b(compare|tradeoff|reason|explain why|strategy|architecture|deep)\b",
            text,
        ):
            return "reasoning"

        if re.search(r"\b(style|material|shape|look|design|visual|layout)\b", text):
            return "design"

        if len(text) <= 120 or "?" in text:
            return "clarify"

        return "quick"
