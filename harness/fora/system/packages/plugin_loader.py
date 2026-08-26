"""Dynamic plugin loading for tools and model classes."""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from types import ModuleType
from pathlib import Path
from typing import Any, Dict, List, Optional, Type


class PluginLoader:
    """Scans plugin directories and imports supported plugin modules."""

    def __init__(self):
        self.last_errors: Dict[str, str] = {}

    def validate_plugin(self, path: Path) -> bool:
        candidate = Path(path)
        if not candidate.exists() or not candidate.is_file():
            return False
        if candidate.suffix.lower() != ".py":
            return False
        if candidate.name.startswith("_"):
            return False
        return True

    def load_tool_plugins(self, tool_manager, directory: Path) -> List[str]:
        """Load tool plugins exposing register(tool_manager)."""
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        loaded: List[str] = []

        for path in sorted(root.glob("*.py")):
            if not self.validate_plugin(path):
                continue
            module = self._load_module(path)
            if module is None:
                continue
            register = getattr(module, "register", None)
            if not callable(register):
                self.last_errors[str(path)] = "Missing register(tool_manager)"
                continue
            try:
                register(tool_manager)
                loaded.append(path.stem)
            except Exception as exc:
                self.last_errors[str(path)] = str(exc)

        return loaded

    def load_model_plugins(self, directory: Path) -> Dict[str, Type[Any]]:
        """Load model plugins and return discovered Part subclasses."""
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        discovered: Dict[str, Type[Any]] = {}

        for path in sorted(root.glob("*.py")):
            if not self.validate_plugin(path):
                continue
            module = self._load_module(path)
            if module is None:
                continue

            for name in dir(module):
                candidate = getattr(module, name)
                if self._looks_like_model_part(candidate):
                    discovered[name] = candidate

        return discovered

    def _looks_like_model_part(self, candidate: Any) -> bool:
        if not isinstance(candidate, type):
            return False
        for attr in ("build", "get_params", "set_param"):
            if not callable(getattr(candidate, attr, None)):
                return False
        return True

    def _load_module(self, path: Path) -> Optional[ModuleType]:
        module_name = f"julia_plugin_{path.stem}_{abs(hash(path))}"
        try:
            spec = spec_from_file_location(module_name, str(path))
            if spec is None or spec.loader is None:
                self.last_errors[str(path)] = "Could not build import spec"
                return None
            module = module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        except Exception as exc:
            self.last_errors[str(path)] = str(exc)
            return None
