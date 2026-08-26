"""User settings persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class SettingsStore(StoreBase):
    def get_user_settings(self, user_id: str) -> Dict[str, Any] | None:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_SETTINGS.get(token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("user_settings")
                .select("settings")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch user settings: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("settings"))

    def set_user_settings(
        self, user_id: str, settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _json_object(settings)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_SETTINGS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("user_settings")
                .upsert({"user_id": token, "settings": payload}, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save user settings: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("settings"))
        return payload
