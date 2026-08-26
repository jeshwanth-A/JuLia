"""View registry for runtime view definitions."""

from __future__ import annotations

from copy import deepcopy
from typing import Dict, List, Optional

from ..contracts import ViewDefinition


class ViewRegistry:
    """Name -> ViewDefinition registry used by view runtime."""

    def __init__(self):
        self._items: Dict[str, ViewDefinition] = {}

    def register(self, definition: ViewDefinition) -> None:
        name = str(definition.name or definition.view_id).strip()
        if not name:
            raise ValueError("View name cannot be empty")
        self._items[name] = ViewDefinition(
            view_id=str(definition.view_id or name),
            name=name,
            view_type=str(definition.view_type or "PERSPECTIVE"),
            state=deepcopy(definition.state),
            is_base=bool(definition.is_base),
            provenance=definition.provenance,
        )

    def unregister(self, name: str) -> None:
        token = str(name).strip()
        if not token:
            return
        self._items.pop(token, None)

    def get(self, name: str) -> Optional[ViewDefinition]:
        token = str(name).strip()
        if not token:
            return None
        definition = self._items.get(token)
        if definition is None:
            return None
        return ViewDefinition(
            view_id=definition.view_id,
            name=definition.name,
            view_type=definition.view_type,
            state=deepcopy(definition.state),
            is_base=definition.is_base,
            provenance=definition.provenance,
        )

    def list_items(self) -> Dict[str, ViewDefinition]:
        result: Dict[str, ViewDefinition] = {}
        for name in sorted(self._items.keys()):
            definition = self.get(name)
            if definition is not None:
                result[name] = definition
        return result

    def list_names(self) -> List[str]:
        return sorted(self._items.keys())

    def clear(self) -> None:
        self._items.clear()
