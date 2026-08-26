"""Storage and reference helpers for SettingsRegistry."""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Dict, List


class SettingsRegistryStorageMixin:
    def load(self) -> Dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        raw: Dict[str, Any] = {}
        if self.path.exists():
            try:
                candidate = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(candidate, dict):
                    raw = candidate
            except Exception:
                raw = {}

        payload = self._normalize(self._migrate(raw))
        if not self.path.exists() or raw != payload:
            self.save(payload)
        return payload

    def save(self, payload: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        normalized = self._normalize(payload)
        self.path.write_text(json.dumps(normalized, indent=2), encoding="utf-8")

    def get(self, key: str, default: Any = None) -> Any:
        payload = self.load()
        return self.get_payload_value(payload, key, default)

    def set(self, key: str, value: Any) -> None:
        payload = self.load()
        self.set_payload_value(payload, key, value)
        self.save(payload)

    def apply_overrides(
        self,
        payload: Dict[str, Any],
        overrides: Dict[str, Any],
    ) -> Dict[str, Any]:
        target = copy.deepcopy(payload)
        if not isinstance(overrides, dict):
            return self._normalize(target)
        for key, value in overrides.items():
            dotted = str(key).strip()
            if not dotted:
                continue
            self.set_payload_value(target, dotted, value)
        return self._normalize(target)

    @classmethod
    def parse_settings_ref(cls, settings_ref: str) -> List[str]:
        token = str(settings_ref or "").strip()
        if not token:
            raise ValueError("settings_ref is required")
        prefix = "settings://"
        if not token.startswith(prefix):
            raise ValueError("settings_ref must start with settings://")
        raw_path = token[len(prefix) :].strip().strip("/")
        segments = [segment.strip() for segment in raw_path.split("/") if segment.strip()]
        if not segments:
            raise ValueError("settings_ref must include at least one path segment")
        invalid = [
            segment
            for segment in segments
            if re.fullmatch(r"[A-Za-z0-9_.-]+", segment) is None
        ]
        if invalid:
            raise ValueError(
                "settings_ref contains invalid path segments: "
                + ", ".join(sorted(invalid))
            )
        return segments

    @classmethod
    def settings_ref_key(cls, settings_ref: str) -> str:
        segments = cls.parse_settings_ref(settings_ref)
        return "agent_settings.entries/" + "/".join(segments)

    def get_settings_by_ref(
        self,
        settings_ref: str,
        default: Any = None,
    ) -> Any:
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node: Any = self.get_payload_value(payload, "agent_settings.entries", {})
        for segment in segments:
            if not isinstance(node, dict) or segment not in node:
                return copy.deepcopy(default)
            node = node[segment]
        return copy.deepcopy(node)

    def put_settings_by_ref(
        self,
        settings_ref: str,
        value: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError("settings payload must be an object")
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node = self.get_payload_value(payload, "agent_settings.entries", {})
        if not isinstance(node, dict):
            node = {}
            self.set_payload_value(payload, "agent_settings.entries", node)
        cursor = node
        for segment in segments[:-1]:
            child = cursor.get(segment)
            if not isinstance(child, dict):
                child = {}
                cursor[segment] = child
            cursor = child
        cursor[segments[-1]] = copy.deepcopy(value)
        self.save(payload)
        return copy.deepcopy(value)

    def delete_settings_by_ref(self, settings_ref: str) -> bool:
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node: Any = self.get_payload_value(payload, "agent_settings.entries", {})
        if not isinstance(node, dict):
            return False
        for segment in segments[:-1]:
            if not isinstance(node, dict) or segment not in node:
                return False
            node = node[segment]
        if not isinstance(node, dict):
            return False
        removed = node.pop(segments[-1], None)
        if removed is None:
            return False
        self.save(payload)
        return True

    @staticmethod
    def get_payload_value(
        payload: Dict[str, Any], key: str, default: Any = None
    ) -> Any:
        if not isinstance(payload, dict):
            return default
        node: Any = payload
        for token in str(key).split("."):
            part = token.strip()
            if not part:
                continue
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @staticmethod
    def set_payload_value(payload: Dict[str, Any], key: str, value: Any) -> None:
        if not isinstance(payload, dict):
            return
        parts = [part.strip() for part in str(key).split(".") if part.strip()]
        if not parts:
            return
        node: Dict[str, Any] = payload
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = value

    @classmethod
    def is_secret_setting_key(cls, key: str) -> bool:
        tokens = [part.strip().lower() for part in str(key).split(".") if part.strip()]
        for token in tokens:
            normalized = token.replace("-", "_")
            if any(hint in normalized for hint in cls.SECRET_FIELD_HINTS):
                return True
        return False

    @classmethod
    def redact_for_logging(cls, value: Any, key: str = "") -> Any:
        if cls.is_secret_setting_key(key):
            return "***REDACTED***"
        if isinstance(value, dict):
            redacted: Dict[str, Any] = {}
            for child_key, child_value in value.items():
                token = str(child_key).strip()
                child_path = f"{key}.{token}" if key else token
                redacted[child_key] = cls.redact_for_logging(child_value, child_path)
            return redacted
        if isinstance(value, list):
            return [cls.redact_for_logging(item, key) for item in value]
        return value

