"""Base registry abstraction for plugin-managed entities."""

from __future__ import annotations

from typing import Dict, Generic, List, Optional, Tuple, TypeVar


T = TypeVar("T")


class BaseRegistry(Generic[T]):
    """Simple name -> object registry."""

    def __init__(self):
        self._items: Dict[str, T] = {}

    def register(self, name: str, value: T) -> None:
        token = str(name).strip()
        if not token:
            raise ValueError("Registry name cannot be empty")
        self._items[token] = value

    def unregister(self, name: str) -> None:
        token = str(name).strip()
        if not token:
            return
        self._items.pop(token, None)

    def get(self, name: str) -> Optional[T]:
        token = str(name).strip()
        if not token:
            return None
        return self._items.get(token)

    def has(self, name: str) -> bool:
        token = str(name).strip()
        return bool(token) and token in self._items

    def list_names(self) -> List[str]:
        return sorted(self._items.keys())

    def list_items(self) -> Dict[str, T]:
        return dict(self._items)

    def items(self) -> List[Tuple[str, T]]:
        return sorted(self._items.items(), key=lambda item: item[0])

    def clear(self) -> None:
        self._items.clear()
