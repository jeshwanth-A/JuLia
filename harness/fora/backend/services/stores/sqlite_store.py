"""SQLite-backed persistence store for local Forge desktop/dev storage."""

from __future__ import annotations

# ruff: noqa: F405 - this store shares the existing persistence helper surface.

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from threading import RLock
import sqlite3
from typing import Any, Iterator

from harness.fora.backend.forge_config import FORGE_PRODUCT_NAME, format_card_title
from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


LOCAL_OWNER_ID = "local-owner"
LOCAL_OWNER_EMAIL = "owner@forge.local"
LOCAL_OWNER_NAME = "Forge User"

_SQLITE_CONNECTIONS: dict[Path, sqlite3.Connection] = {}
_SQLITE_LOCK = RLock()


class DesktopFeatureDisabled(RuntimeError):
    """Raised when a cloud-only persistence method is reached in desktop mode."""

    def __init__(self, feature: str) -> None:
        super().__init__(f"Desktop mode does not expose cloud feature '{feature}'.")
        self.feature = feature


_DESKTOP_DISABLED_METHODS = {
    "get_marketplace_user_profile",
    "upsert_marketplace_user_profile",
    "list_plugin_marketplace",
    "get_plugin_marketplace_item",
    "upsert_plugin_marketplace_item",
    "upsert_package_submission",
    "get_package_submission",
    "list_package_submissions",
    "list_marketplace_reviews",
    "get_marketplace_review",
    "upsert_marketplace_review",
    "list_marketplace_receipts",
    "list_entitlements",
    "has_active_entitlement",
    "upsert_entitlement",
    "list_entitlements_for_listing",
    "list_marketplace_orders",
    "get_marketplace_order",
    "get_marketplace_receipt",
    "get_tax_snapshot",
    "upsert_marketplace_order",
    "update_marketplace_order",
    "append_payment_event",
    "list_payment_events",
    "get_seller_profile",
    "upsert_seller_profile",
    "get_seller_stripe_account",
    "find_seller_stripe_account_by_provider_account",
    "upsert_seller_stripe_account",
    "list_seller_profiles",
    "upsert_payout_ledger_entry",
    "get_payout_ledger_entry_by_order",
    "list_payout_ledger_entries",
    "append_marketplace_audit_event",
    "list_marketplace_audit_events",
    "append_marketplace_notification_event",
    "list_marketplace_notification_events",
    "upsert_refund_case",
    "list_refund_cases",
    "upsert_dispute_case",
    "list_dispute_cases",
    "list_review_reports",
    "upsert_review_report",
    "upsert_finance_reconciliation_run",
    "list_finance_reconciliation_runs",
}


def _is_desktop_env() -> bool:
    return str(os.getenv("JULIA_ENV", "")).strip().lower() == "desktop"


# Dev builder state and Publish (end-user) state must never share a database.
SQLITE_DEV_DB_NAME = "forge-dev.db"
SQLITE_PUBLISH_DB_NAME = "forge-publish.db"


def sqlite_data_dir() -> Path:
    """Canonical on-disk root for local Forge SQLite files."""
    # Prefer USERPROFILE/HOME over Path.home() so mode-env patches that wrap
    # os.environ cannot recurse through expanduser during path resolution.
    home = str(os.environ.get("USERPROFILE") or os.environ.get("HOME") or "").strip()
    if home:
        return (Path(home) / ".forge" / "data").resolve()
    return (Path.home() / ".forge" / "data").resolve()


def sqlite_db_name_for_env(julia_env: str | None = None) -> str:
    """Return the default SQLite filename for a JULIA_ENV value.

    - desktop (Publish / Electron / local-owner) → forge-publish.db
    - everything else (Dev builder) → forge-dev.db
    """
    token = str(
        julia_env if julia_env is not None else os.getenv("JULIA_ENV", "")
    ).strip().lower()
    if token == "desktop":
        return SQLITE_PUBLISH_DB_NAME
    return SQLITE_DEV_DB_NAME


def sqlite_default_db_path() -> Path:
    """Resolve the active SQLite path.

    Precedence:
    1. ``JULIA_SQLITE_DB_PATH`` (explicit override / process pin)
    2. Mode-aware default under ``~/.forge/data/``
       (``forge-dev.db`` vs ``forge-publish.db``)
    """
    override = str(os.getenv("JULIA_SQLITE_DB_PATH", "")).strip()
    if override:
        return Path(override).expanduser().resolve()
    data_dir = sqlite_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    return (data_dir / sqlite_db_name_for_env()).resolve()


def _migration_dir() -> Path:
    return Path(__file__).resolve().parent / "sqlite_migrations"


def _json_dumps(value: Any) -> str:
    return json.dumps(
        value if value is not None else {},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def _json_loads(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return deepcopy(default)
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError, json.JSONDecodeError):
        return deepcopy(default)
    if isinstance(default, dict) and isinstance(parsed, dict):
        return parsed
    if isinstance(default, list) and isinstance(parsed, list):
        return parsed
    return deepcopy(default)


def _bool_int(value: Any) -> int:
    return 1 if bool(value) else 0


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _migration_version(path: Path) -> tuple[int, str]:
    prefix, _, rest = path.stem.partition("_")
    try:
        version = int(prefix)
    except ValueError as exc:
        raise RuntimeError(f"Invalid SQLite migration filename: {path.name}") from exc
    return version, rest or path.stem


def _connect_sqlite(db_path: Path) -> sqlite3.Connection:
    with _SQLITE_LOCK:
        connection = _SQLITE_CONNECTIONS.get(db_path)
        if connection is not None:
            return connection
        db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(
            db_path,
            check_same_thread=False,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        _SQLITE_CONNECTIONS[db_path] = connection
        return connection


def close_sqlite_connections() -> None:
    with _SQLITE_LOCK:
        for connection in list(_SQLITE_CONNECTIONS.values()):
            connection.close()
        _SQLITE_CONNECTIONS.clear()


def clear_sqlite_persistence_state(db_path: Path | None = None) -> None:
    target = (db_path or sqlite_default_db_path()).expanduser().resolve()
    with _SQLITE_LOCK:
        connection = _SQLITE_CONNECTIONS.pop(target, None)
        if connection is not None:
            connection.close()
        for candidate in (target, target.with_suffix(target.suffix + "-wal"), target.with_suffix(target.suffix + "-shm")):
            if candidate.exists():
                candidate.unlink()
    # Drop path-keyed PersistenceService primaries so the next open rebuilds.
    try:
        from harness.fora.backend.services.persistence_service import (
            clear_sqlite_primary_registry,
        )

        clear_sqlite_primary_registry()
    except Exception:
        pass


class SQLitePersistenceStore(StoreBase):
    """Persistence method implementation backed by the Phase 1 SQLite schema."""

    def __init__(self, client: Any | None = None) -> None:
        super().__init__(client)
        self.db_path = sqlite_default_db_path()
        self._conn = _connect_sqlite(self.db_path)
        self._apply_migrations()
        self.ensure_local_owner()

    def __getattr__(self, name: str) -> Any:
        if name in _DESKTOP_DISABLED_METHODS and _is_desktop_env():
            return lambda *args, **kwargs: self._raise_desktop_disabled(name)
        raise AttributeError(name)

    def _raise_desktop_disabled(self, name: str) -> None:
        self._record_disabled_feature(name)
        raise DesktopFeatureDisabled(name)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with _SQLITE_LOCK:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
            except Exception:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with _SQLITE_LOCK:
            cursor = self._conn.execute(sql, params)
            self._conn.commit()
            return cursor

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with _SQLITE_LOCK:
            return _row_to_dict(self._conn.execute(sql, params).fetchone())

    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with _SQLITE_LOCK:
            return [dict(row) for row in self._conn.execute(sql, params).fetchall()]

    def _apply_migrations(self) -> None:
        migration_paths = sorted(_migration_dir().glob("*.sql"))
        if not migration_paths:
            raise RuntimeError("No SQLite migrations were found.")
        with _SQLITE_LOCK:
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                  version INTEGER PRIMARY KEY,
                  name TEXT NOT NULL,
                  checksum TEXT NOT NULL,
                  applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            for path in migration_paths:
                version, name = _migration_version(path)
                sql = path.read_text(encoding="utf-8")
                digest = _checksum(sql)
                row = self._conn.execute(
                    "SELECT checksum FROM schema_migrations WHERE version = ?",
                    (version,),
                ).fetchone()
                if row is not None:
                    if str(row["checksum"]) != digest:
                        raise RuntimeError(
                            f"SQLite migration {path.name} checksum mismatch."
                        )
                    continue
                self._conn.execute("BEGIN")
                try:
                    buffer = ""
                    for line in sql.splitlines(keepends=True):
                        buffer += line
                        if sqlite3.complete_statement(buffer):
                            if buffer.strip():
                                self._conn.execute(buffer)
                            buffer = ""
                    if buffer.strip():
                        self._conn.execute(buffer)
                    self._conn.execute(
                        """
                        INSERT INTO schema_migrations(version, name, checksum)
                        VALUES (?, ?, ?)
                        """,
                        (version, name, digest),
                    )
                    self._conn.execute(f"PRAGMA user_version={version}")
                except Exception:
                    self._conn.rollback()
                    raise
                else:
                    self._conn.commit()

    def _record_disabled_feature(self, feature: str) -> None:
        with self._transaction() as conn:
            conn.execute(
                """
                INSERT INTO desktop_disabled_feature_events(id, feature, route_or_method, metadata_json)
                VALUES (?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), feature, feature, _json_dumps({})),
            )

    def _ensure_user(
        self,
        user_id: str,
        *,
        email: str = "",
        name: str = "",
        roles: list[str] | None = None,
        is_admin: bool = False,
        is_seller: bool = False,
        is_local_owner: bool = False,
    ) -> None:
        token = str(user_id or "").strip()
        if not token:
            raise ValueError("user_id is required.")
        email_given = bool(str(email or "").strip())
        name_given = bool(str(name or "").strip())
        roles_given = roles is not None
        email_token = str(email or f"{token}@forge.local").strip().lower()
        name_token = str(name or token).strip() or "Forge User"
        role_list = _normalize_roles(list(roles or []))
        now = _utc_now()
        self._execute(
            """
            INSERT INTO users(
              id, email, name, roles_json, is_admin, is_seller, is_local_owner,
              metadata_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              email = CASE WHEN ? THEN excluded.email ELSE users.email END,
              name = CASE WHEN ? THEN excluded.name ELSE users.name END,
              roles_json = CASE WHEN ? THEN excluded.roles_json ELSE users.roles_json END,
              is_admin = MAX(users.is_admin, excluded.is_admin),
              is_seller = MAX(users.is_seller, excluded.is_seller),
              is_local_owner = MAX(users.is_local_owner, excluded.is_local_owner),
              updated_at = excluded.updated_at
            """,
            (
                token,
                email_token,
                name_token,
                _json_dumps(role_list),
                _bool_int(is_admin),
                _bool_int(is_seller),
                _bool_int(is_local_owner),
                _json_dumps({}),
                now,
                now,
                email_given,
                name_given,
                roles_given,
            ),
        )

    def ensure_local_owner(self) -> dict[str, Any]:
        self._ensure_user(
            LOCAL_OWNER_ID,
            email=LOCAL_OWNER_EMAIL,
            name=LOCAL_OWNER_NAME,
            roles=["admin", "buyer"],
            is_admin=True,
            is_local_owner=True,
        )
        identity = self.ensure_account_identity(
            LOCAL_OWNER_ID,
            email=LOCAL_OWNER_EMAIL,
            display_name=LOCAL_OWNER_NAME,
            requested_username="forge-user",
            roles=["admin", "buyer"],
        )
        self.get_account_plan(LOCAL_OWNER_ID)
        self.get_plan_billing_state(LOCAL_OWNER_ID)
        self.get_quota_snapshot(LOCAL_OWNER_ID)
        self.get_abuse_enforcement_state(LOCAL_OWNER_ID)
        return identity

    # Projects and conversations

    def _project_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        settings = _json_loads(row.get("settings_json"), {})
        state_payload = _json_loads(row.get("state_json"), {})
        archived_token = str(row.get("archived_at") or "").strip()
        if not archived_token:
            state_archived = state_payload.get("archived_at")
            archived_token = str(state_archived).strip() if state_archived else ""
        return {
            "id": str(row.get("id", "")),
            "user_id": str(row.get("owner_user_id", "")),
            "name": str(row.get("title", "")).strip() or "Untitled Project",
            "model_type": str(settings.get("model_type", "")).strip() or "chair",
            "parameters": _json_loads(row.get("parameters_json"), {}),
            "state": state_payload,
            "archived_at": archived_token or None,
            "created_at": str(row.get("created_at", "")),
            "updated_at": str(row.get("updated_at", "")),
        }

    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> list[dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        rows = self._all(
            """
            SELECT * FROM projects
            WHERE owner_user_id = ?
            ORDER BY updated_at DESC
            """,
            (token,),
        )
        projects = [self._project_from_row(row) for row in rows]
        if include_archived:
            return projects
        return [row for row in projects if not row.get("archived_at")]

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str,
        parameters: dict[str, Any],
        state: dict[str, Any],
    ) -> dict[str, Any]:
        user_token = str(user_id).strip()
        self._ensure_user(user_token)
        project_id = str(uuid.uuid4())
        now = _utc_now()
        title = str(name).strip() or "Untitled Project"
        model = str(model_type).strip().lower() or "chair"
        self._execute(
            """
            INSERT INTO projects(
              id, owner_user_id, title, parameters_json, state_json, settings_json,
              created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                user_token,
                title,
                _json_dumps(_json_object(parameters)),
                _json_dumps(_json_object(state)),
                _json_dumps({"model_type": model}),
                now,
                now,
            ),
        )
        return self.get_project(user_token, project_id)

    def get_project(self, user_id: str, project_id: str) -> dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")
        row = self._one(
            "SELECT * FROM projects WHERE id = ? AND owner_user_id = ? LIMIT 1",
            (token, str(user_id).strip()),
        )
        if row is None:
            raise KeyError(f"Unknown project '{token}'")
        return self._project_from_row(row)

    def find_project_owner(self, project_id: str) -> str | None:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")
        row = self._one("SELECT owner_user_id FROM projects WHERE id = ? LIMIT 1", (token,))
        return str(row.get("owner_user_id", "")).strip() if row else None

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")
        existing = self.get_project(user_id, token)
        if not isinstance(changes, dict) or not changes:
            return existing
        row = self._one("SELECT * FROM projects WHERE id = ? LIMIT 1", (token,))
        assert row is not None
        title = existing["name"]
        model_type = existing["model_type"]
        parameters = existing["parameters"]
        state = existing["state"]
        archived_at = existing.get("archived_at")
        if "name" in changes:
            title = str(changes.get("name", "")).strip() or "Untitled Project"
        if "model_type" in changes:
            model_type = str(changes.get("model_type", "")).strip().lower() or "chair"
        if "parameters" in changes:
            parameters = _json_object(changes.get("parameters"))
        if "state" in changes:
            state = _json_object(changes.get("state"))
        if "archived_at" in changes:
            archived_value = changes.get("archived_at")
            archived_at = (
                str(archived_value).strip() if isinstance(archived_value, str) else None
            )
            if archived_at:
                state["archived_at"] = archived_at
            else:
                state.pop("archived_at", None)
        settings = _json_loads(row.get("settings_json"), {})
        settings["model_type"] = model_type
        self._execute(
            """
            UPDATE projects
            SET title = ?, parameters_json = ?, state_json = ?, settings_json = ?,
                archived_at = ?, updated_at = ?
            WHERE id = ? AND owner_user_id = ?
            """,
            (
                title,
                _json_dumps(parameters),
                _json_dumps(state),
                _json_dumps(settings),
                archived_at,
                _utc_now(),
                token,
                str(user_id).strip(),
            ),
        )
        return self.get_project(user_id, token)

    def delete_project(self, user_id: str, project_id: str) -> dict[str, Any]:
        existing = self.get_project(user_id, project_id)
        self._execute(
            "DELETE FROM projects WHERE id = ? AND owner_user_id = ?",
            (existing["id"], str(user_id).strip()),
        )
        return {"project_id": existing["id"], "deleted": True}

    # ------------------------------------------------------------------
    # Focus CRUD
    # ------------------------------------------------------------------

    def _normalize_focus(
        self,
        row: dict[str, Any],
        *,
        session_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        return {
            "id": str(row.get("id", "")),
            "project_id": str(row.get("project_id", "")),
            "owner_user_id": str(row.get("owner_user_id", "")),
            "name": str(row.get("name", "")),
            "instructions": str(row.get("instructions", "")),
            "auto_update_instructions": bool(row.get("auto_update_instructions", 1)),
            "is_active": bool(row.get("is_active", 0)),
            "session_ids": list(session_ids or []),
            "metadata": _json_loads(row.get("metadata_json"), {}),
            "created_at": str(row.get("created_at", "")),
            "updated_at": str(row.get("updated_at", "")),
        }

    def list_session_ids_for_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> list[str]:
        rows = self._all(
            """
            SELECT id FROM sessions
            WHERE focus_id = ? AND project_id = ? AND user_id = ?
            ORDER BY updated_at DESC
            """,
            (
                str(focus_id).strip(),
                str(project_id).strip(),
                str(user_id).strip(),
            ),
        )
        return [str(row.get("id") or "").strip() for row in rows if str(row.get("id") or "").strip()]

    def list_focuses(self, user_id: str, project_id: str) -> list[dict[str, Any]]:
        self.get_project(user_id, project_id)
        rows = self._all(
            """
            SELECT * FROM focuses
            WHERE project_id = ? AND owner_user_id = ?
            ORDER BY updated_at DESC
            """,
            (str(project_id).strip(), str(user_id).strip()),
        )
        return [
            self._normalize_focus(
                dict(row),
                session_ids=self.list_session_ids_for_focus(
                    user_id, project_id, str(row.get("id") or "")
                ),
            )
            for row in rows
        ]

    def get_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> dict[str, Any]:
        token = str(focus_id).strip()
        if not token:
            raise ValueError("focus_id is required.")
        row = self._one(
            """
            SELECT * FROM focuses
            WHERE id = ? AND project_id = ? AND owner_user_id = ?
            LIMIT 1
            """,
            (token, str(project_id).strip(), str(user_id).strip()),
        )
        if row is None:
            raise KeyError(f"Unknown focus '{token}'")
        payload = dict(row)
        return self._normalize_focus(
            payload,
            session_ids=self.list_session_ids_for_focus(
                user_id, project_id, str(payload.get("id") or token)
            ),
        )

    def create_focus(
        self,
        user_id: str,
        project_id: str,
        name: str,
        instructions: str = "",
        auto_update_instructions: bool = True,
    ) -> dict[str, Any]:
        self.get_project(user_id, project_id)
        import uuid as _uuid

        focus_id = str(_uuid.uuid4())
        now = _utc_now()
        self._execute(
            """
            INSERT INTO focuses(
              id, project_id, owner_user_id, name, instructions,
              auto_update_instructions, is_active, metadata_json,
              created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, '{}', ?, ?)
            """,
            (
                focus_id,
                str(project_id).strip(),
                str(user_id).strip(),
                str(name).strip() or "Untitled Focus",
                str(instructions),
                _bool_int(auto_update_instructions),
                now,
                now,
            ),
        )
        return self.get_focus(user_id, project_id, focus_id)

    def update_focus(
        self,
        user_id: str,
        project_id: str,
        focus_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any]:
        existing = self.get_focus(user_id, project_id, focus_id)
        if not isinstance(changes, dict) or not changes:
            return existing
        name = existing["name"]
        instructions = existing["instructions"]
        auto_update = existing["auto_update_instructions"]
        is_active = existing["is_active"]
        metadata = existing["metadata"]
        if "name" in changes:
            name = str(changes["name"]).strip() or name
        if "instructions" in changes:
            instructions = str(changes["instructions"])
        if "auto_update_instructions" in changes:
            auto_update = bool(changes["auto_update_instructions"])
        if "is_active" in changes:
            is_active = bool(changes["is_active"])
        if "metadata" in changes:
            metadata = _json_object(changes["metadata"])
        self._execute(
            """
            UPDATE focuses
            SET name = ?, instructions = ?, auto_update_instructions = ?,
                is_active = ?, metadata_json = ?, updated_at = ?
            WHERE id = ? AND project_id = ? AND owner_user_id = ?
            """,
            (
                name,
                instructions,
                _bool_int(auto_update),
                _bool_int(is_active),
                _json_dumps(metadata),
                _utc_now(),
                str(focus_id).strip(),
                str(project_id).strip(),
                str(user_id).strip(),
            ),
        )
        return self.get_focus(user_id, project_id, focus_id)

    def delete_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> dict[str, Any]:
        existing = self.get_focus(user_id, project_id, focus_id)
        self._execute(
            "DELETE FROM focuses WHERE id = ? AND project_id = ? AND owner_user_id = ?",
            (existing["id"], str(project_id).strip(), str(user_id).strip()),
        )
        return {"focus_id": existing["id"], "deleted": True}

    def activate_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> dict[str, Any]:
        self.get_focus(user_id, project_id, focus_id)
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        # Deactivate all focuses in this project first.
        self._execute(
            """
            UPDATE focuses SET is_active = 0, updated_at = ?
            WHERE project_id = ? AND owner_user_id = ? AND is_active = 1
            """,
            (_utc_now(), project_token, user_token),
        )
        # Activate the requested one.
        self._execute(
            """
            UPDATE focuses SET is_active = 1, updated_at = ?
            WHERE id = ? AND project_id = ? AND owner_user_id = ?
            """,
            (_utc_now(), str(focus_id).strip(), project_token, user_token),
        )
        return self.get_focus(user_id, project_id, focus_id)

    def deactivate_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> dict[str, Any]:
        self.get_focus(user_id, project_id, focus_id)
        self._execute(
            """
            UPDATE focuses SET is_active = 0, updated_at = ?
            WHERE id = ? AND project_id = ? AND owner_user_id = ?
            """,
            (
                _utc_now(),
                str(focus_id).strip(),
                str(project_id).strip(),
                str(user_id).strip(),
            ),
        )
        return self.get_focus(user_id, project_id, focus_id)

    def get_active_focus(
        self, user_id: str, project_id: str
    ) -> dict[str, Any] | None:
        row = self._one(
            """
            SELECT * FROM focuses
            WHERE project_id = ? AND owner_user_id = ? AND is_active = 1
            LIMIT 1
            """,
            (str(project_id).strip(), str(user_id).strip()),
        )
        if row is None:
            return None
        payload = dict(row)
        return self._normalize_focus(
            payload,
            session_ids=self.list_session_ids_for_focus(
                user_id, project_id, str(payload.get("id") or "")
            ),
        )

    def get_focus_for_session(
        self, user_id: str, project_id: str, session_id: str
    ) -> dict[str, Any] | None:
        token = str(session_id).strip()
        if not token:
            return None
        self.get_project(user_id, project_id)
        row = self._one(
            """
            SELECT focus_id FROM sessions
            WHERE id = ? AND project_id = ? AND user_id = ?
            LIMIT 1
            """,
            (token, str(project_id).strip(), str(user_id).strip()),
        )
        if row is None:
            return None
        focus_token = str(row.get("focus_id") or "").strip()
        if not focus_token:
            return None
        try:
            return self.get_focus(user_id, project_id, focus_token)
        except KeyError:
            return None

    def set_session_focus(
        self,
        user_id: str,
        project_id: str,
        session_id: str,
        focus_id: str | None,
    ) -> dict[str, Any]:
        project = self.get_project(user_id, project_id)
        session_token = str(session_id).strip()
        if not session_token:
            raise ValueError("session_id is required.")
        focus_token = str(focus_id or "").strip() or None
        if focus_token:
            self.get_focus(user_id, project_id, focus_token)
        try:
            conversation = self.get_conversation(user_id, session_token)
        except KeyError:
            conversation = self.ensure_conversation(
                user_id,
                str(project.get("id") or project_id),
                session_token,
                messages=[],
            )
        if str(conversation.get("project_id") or "") != str(project.get("id") or ""):
            raise ValueError("session_id does not belong to the requested project.")
        self._execute(
            """
            UPDATE sessions
            SET focus_id = ?, updated_at = ?
            WHERE id = ? AND project_id = ? AND user_id = ?
            """,
            (
                focus_token,
                _utc_now(),
                session_token,
                str(project.get("id") or project_id).strip(),
                str(user_id).strip(),
            ),
        )
        return {
            "session_id": session_token,
            "project_id": str(project.get("id") or project_id),
            "focus_id": focus_token,
            "focus": (
                self.get_focus(user_id, project_id, focus_token) if focus_token else None
            ),
        }

    def get_project_auto_update_instructions(
        self, user_id: str, project_id: str
    ) -> bool:
        project = self.get_project(user_id, project_id)
        state = project.get("state") or {}
        return bool(state.get("auto_update_instructions", True))

    def _message_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        metadata = _json_loads(row.get("metadata_json"), {})
        payload = metadata.get("_payload")
        parts = _json_loads(row.get("parts_json"), [])
        tool_calls = _json_loads(row.get("tool_calls_json"), [])
        action_truth = _json_loads(row.get("action_truth_json"), {})
        irb = _json_loads(row.get("irb_json"), {})
        if isinstance(payload, dict):
            message = deepcopy(payload)
            # Column values fill gaps for older rows that only stored plain content.
            message.setdefault("id", str(row.get("id", "")))
            message.setdefault("role", str(row.get("role", "")))
            content = str(message.get("content") or row.get("content") or "")
            message["content"] = content
            if not str(message.get("text") or "").strip():
                message["text"] = content
            if parts and not message.get("parts"):
                message["parts"] = parts
            if tool_calls and not message.get("tool_calls"):
                message["tool_calls"] = tool_calls
            if action_truth and not message.get("action_truth"):
                message["action_truth"] = action_truth
            if irb and not message.get("irb"):
                message["irb"] = irb
            if not message.get("created_at"):
                message["created_at"] = str(row.get("created_at", ""))
            annotations = message.get("annotations")
            if not isinstance(annotations, list):
                annotations = []
            # Promote first-class hierarchy / IRB fields into annotations for UI reload.
            for key in (
                "hierarchy_run",
                "multi_agent_run_graph",
                "super_multi_agent_run_graph",
                "irb",
                "response_interaction",
            ):
                value = message.get(key)
                if isinstance(value, dict) and value and value not in annotations:
                    annotations.append(value)
            if annotations:
                message["annotations"] = annotations
            return message
        content = str(row.get("content", ""))
        return {
            "id": str(row.get("id", "")),
            "role": str(row.get("role", "")),
            "content": content,
            "text": content,
            "parts": parts,
            "tool_calls": tool_calls,
            "action_truth": action_truth,
            "irb": irb,
            "metadata": metadata,
            "created_at": str(row.get("created_at", "")),
        }

    def _conversation_from_session_row(self, row: dict[str, Any]) -> dict[str, Any]:
        message_rows = self._all(
            """
            SELECT * FROM messages
            WHERE session_id = ?
            ORDER BY sequence_no ASC
            """,
            (str(row.get("id", "")),),
        )
        metadata = _json_loads(row.get("metadata_json"), {})
        focus_token = str(row.get("focus_id") or "").strip()
        return {
            "id": str(row.get("id", "")),
            "user_id": str(row.get("user_id", "")),
            "project_id": str(row.get("project_id", "")),
            "focus_id": focus_token or None,
            "messages": [self._message_from_row(message) for message in message_rows],
            "summary": str(metadata.get("summary", "")),
            "created_at": str(row.get("created_at", "")),
        }

    def list_conversations(
        self,
        user_id: str,
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        token = str(project_id).strip() if isinstance(project_id, str) else ""
        if token:
            rows = self._all(
                """
                SELECT * FROM sessions
                WHERE user_id = ? AND project_id = ?
                ORDER BY created_at DESC
                """,
                (str(user_id).strip(), token),
            )
        else:
            rows = self._all(
                """
                SELECT * FROM sessions
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (str(user_id).strip(),),
            )
        return [self._conversation_from_session_row(row) for row in rows]

    def create_conversation(
        self,
        user_id: str,
        project_id: str,
        messages: list[dict[str, Any]] | None = None,
        summary: str = "",
    ) -> dict[str, Any]:
        project = self.get_project(user_id, project_id)
        conversation_id = str(uuid.uuid4())
        return self.ensure_conversation(
            user_id,
            project["id"],
            conversation_id,
            messages=messages,
            summary=summary,
        )

    def ensure_conversation(
        self,
        user_id: str,
        project_id: str,
        conversation_id: str,
        messages: list[dict[str, Any]] | None = None,
        summary: str = "",
    ) -> dict[str, Any]:
        token = str(conversation_id).strip()
        if not token:
            raise ValueError("conversation_id is required.")
        project = self.get_project(user_id, project_id)
        row = self._one(
            "SELECT * FROM sessions WHERE id = ? AND user_id = ? LIMIT 1",
            (token, str(user_id).strip()),
        )
        if row is not None:
            if str(row.get("project_id", "")) != str(project["id"]):
                raise ValueError("Conversation does not belong to the requested project.")
            return self._conversation_from_session_row(row)
        now = _utc_now()
        with self._transaction() as conn:
            conn.execute(
                """
                INSERT INTO sessions(id, project_id, user_id, title, metadata_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    token,
                    project["id"],
                    str(user_id).strip(),
                    str(summary or "Conversation").strip() or "Conversation",
                    _json_dumps({"summary": str(summary)}),
                    now,
                    now,
                ),
            )
            self._append_messages_in_transaction(conn, token, user_id, messages or [])
        return self.get_conversation(user_id, token)

    def get_conversation(self, user_id: str, conversation_id: str) -> dict[str, Any]:
        token = str(conversation_id).strip()
        if not token:
            raise ValueError("conversation_id is required.")
        row = self._one(
            "SELECT * FROM sessions WHERE id = ? AND user_id = ? LIMIT 1",
            (token, str(user_id).strip()),
        )
        if row is None:
            raise KeyError(f"Unknown conversation '{token}'")
        return self._conversation_from_session_row(row)

    def _append_messages_in_transaction(
        self,
        conn: sqlite3.Connection,
        conversation_id: str,
        user_id: str,
        messages: list[dict[str, Any]],
    ) -> None:
        start_row = conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) AS max_sequence FROM messages WHERE session_id = ?",
            (conversation_id,),
        ).fetchone()
        sequence = int(start_row["max_sequence"] or 0)
        for raw_message in _messages(messages):
            sequence += 1
            payload = deepcopy(raw_message)
            message_id = str(payload.get("id") or uuid.uuid4())
            payload.setdefault("id", message_id)
            payload.setdefault("created_at", _utc_now())
            # Keep frontend/backend text fields aligned for history reload.
            content = str(payload.get("content") or payload.get("text") or "")
            payload["content"] = content
            if not str(payload.get("text") or "").strip():
                payload["text"] = content
            irb_payload = payload.get("irb") or payload.get("response_interaction") or {}
            if isinstance(irb_payload, dict) and irb_payload and not payload.get("irb"):
                payload["irb"] = irb_payload
            annotations = payload.get("annotations")
            if not isinstance(annotations, list):
                annotations = []
            for key in (
                "hierarchy_run",
                "multi_agent_run_graph",
                "super_multi_agent_run_graph",
                "irb",
                "response_interaction",
            ):
                value = payload.get(key)
                if isinstance(value, dict) and value and value not in annotations:
                    annotations.append(value)
            if annotations:
                payload["annotations"] = annotations
            metadata = _json_object(payload.get("metadata"))
            metadata["_payload"] = payload
            conn.execute(
                """
                INSERT INTO messages(
                  id, session_id, user_id, sequence_no, role, content, parts_json,
                  tool_calls_json, action_truth_json, irb_json, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    conversation_id,
                    str(user_id).strip(),
                    sequence,
                    str(payload.get("role", "")),
                    content,
                    _json_dumps(payload.get("parts", [])),
                    _json_dumps(payload.get("tool_calls", [])),
                    _json_dumps(payload.get("action_truth", {})),
                    _json_dumps(irb_payload if isinstance(irb_payload, dict) else {}),
                    _json_dumps(metadata),
                    str(payload.get("created_at") or _utc_now()),
                ),
            )

    def append_conversation_messages(
        self,
        user_id: str,
        conversation_id: str,
        messages: list[dict[str, Any]],
        summary: str | None = None,
    ) -> dict[str, Any]:
        current = self.get_conversation(user_id, conversation_id)
        with self._transaction() as conn:
            # Re-read the summary inside the transaction so a concurrent summary
            # update is not overwritten with the value read before the lock.
            latest = self.get_conversation(user_id, current["id"])
            metadata = {"summary": latest.get("summary", "")}
            if summary is not None:
                metadata["summary"] = str(summary)
            self._append_messages_in_transaction(conn, current["id"], user_id, messages)
            conn.execute(
                "UPDATE sessions SET metadata_json = ?, updated_at = ? WHERE id = ?",
                (_json_dumps(metadata), _utc_now(), current["id"]),
            )
        return self.get_conversation(user_id, current["id"])

    # Settings and personalization

    def get_user_settings(self, user_id: str) -> dict[str, Any] | None:
        row = self._one(
            "SELECT payload_json FROM settings WHERE user_id = ? AND namespace = 'user' LIMIT 1",
            (str(user_id).strip(),),
        )
        return _json_loads(row.get("payload_json"), {}) if row else None

    def set_user_settings(self, user_id: str, settings: dict[str, Any]) -> dict[str, Any]:
        token = str(user_id).strip()
        self._ensure_user(token)
        payload = _json_object(settings)
        self._execute(
            """
            INSERT INTO settings(id, user_id, namespace, payload_json, updated_at)
            VALUES (?, ?, 'user', ?, ?)
            ON CONFLICT(user_id, namespace) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (f"{token}:user", token, _json_dumps(payload), _utc_now()),
        )
        return deepcopy(payload)

    def get_user_profile(self, user_id: str) -> dict[str, Any] | None:
        row = self._one(
            "SELECT profile_json FROM user_profiles WHERE user_id = ? LIMIT 1",
            (str(user_id).strip(),),
        )
        return _json_loads(row.get("profile_json"), {}) if row else None

    def set_user_profile(self, user_id: str, profile: dict[str, Any]) -> dict[str, Any]:
        token = str(user_id).strip()
        self._ensure_user(token)
        payload = _json_object(profile)
        self._execute(
            """
            INSERT INTO user_profiles(user_id, profile_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              profile_json = excluded.profile_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), _utc_now()),
        )
        return deepcopy(payload)

    def delete_user_profile(self, user_id: str) -> dict[str, Any]:
        token = str(user_id).strip()
        self._execute("DELETE FROM user_profiles WHERE user_id = ?", (token,))
        return {"user_id": token, "deleted": True}

    def get_project_profile(
        self, user_id: str, project_id: str
    ) -> dict[str, Any] | None:
        row = self._one(
            """
            SELECT profile_json FROM project_profiles
            WHERE user_id = ? AND project_id = ?
            LIMIT 1
            """,
            (str(user_id).strip(), str(project_id).strip()),
        )
        return _json_loads(row.get("profile_json"), {}) if row else None

    def set_project_profile(
        self,
        user_id: str,
        project_id: str,
        profile: dict[str, Any],
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        project_token = str(project_id).strip()
        self._ensure_user(token)
        payload = _json_object(profile)
        self._execute(
            """
            INSERT INTO project_profiles(user_id, project_id, profile_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, project_id) DO UPDATE SET
              profile_json = excluded.profile_json,
              updated_at = excluded.updated_at
            """,
            (token, project_token, _json_dumps(payload), _utc_now()),
        )
        return deepcopy(payload)

    def delete_project_profile(self, user_id: str, project_id: str) -> dict[str, Any]:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        self._execute(
            "DELETE FROM project_profiles WHERE user_id = ? AND project_id = ?",
            (user_token, project_token),
        )
        return {"user_id": user_token, "project_id": project_token, "deleted": True}

    def _payload_rows(
        self,
        table: str,
        user_id: str,
        *,
        limit: int = 50,
        order_column: str = "created_at",
    ) -> list[dict[str, Any]]:
        count = max(1, min(int(limit or 50), 200))
        rows = self._all(
            f"SELECT payload_json FROM {table} WHERE user_id = ? ORDER BY {order_column} DESC LIMIT ?",
            (str(user_id).strip(), count),
        )
        return [_json_loads(row.get("payload_json"), {}) for row in rows]

    def list_personalization_proposals(self, user_id: str) -> list[dict[str, Any]]:
        return self._payload_rows(user_id=user_id, table="personalization_proposals")

    def save_personalization_proposal(
        self, user_id: str, proposal: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(proposal)
        proposal_id = str(payload.get("proposal_id", "")).strip()
        if not proposal_id:
            raise ValueError("proposal_id is required.")
        payload["user_id"] = token
        now = _utc_now()
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO personalization_proposals(id, user_id, payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (proposal_id, token, _json_dumps(payload), str(payload.get("created_at") or now), now),
        )
        return deepcopy(payload)

    def delete_personalization_proposal(
        self, user_id: str, proposal_id: str
    ) -> dict[str, Any]:
        token = str(proposal_id).strip()
        self._execute(
            "DELETE FROM personalization_proposals WHERE user_id = ? AND id = ?",
            (str(user_id).strip(), token),
        )
        return {"proposal_id": token, "deleted": True}

    def list_personalization_corrections(self, user_id: str) -> list[dict[str, Any]]:
        return self._payload_rows(user_id=user_id, table="personalization_corrections")

    def save_personalization_correction(
        self, user_id: str, correction: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(correction)
        correction_id = str(payload.get("correction_id", "")).strip()
        if not correction_id:
            raise ValueError("correction_id is required.")
        payload["user_id"] = token
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO personalization_corrections(id, user_id, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json
            """,
            (
                correction_id,
                token,
                _json_dumps(payload),
                str(payload.get("created_at") or payload.get("timestamp") or _utc_now()),
            ),
        )
        return deepcopy(payload)

    def list_personalization_events(
        self, user_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        return self._payload_rows(
            user_id=user_id,
            table="personalization_events",
            limit=limit,
        )

    def save_personalization_event(
        self, user_id: str, event: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(event)
        event_id = str(payload.get("event_id", "")).strip()
        if not event_id:
            raise ValueError("event_id is required.")
        payload["user_id"] = token
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO personalization_events(id, user_id, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json
            """,
            (event_id, token, _json_dumps(payload), str(payload.get("created_at") or _utc_now())),
        )
        return deepcopy(payload)

    # Identity, account defaults, quota, and usage

    def _identity_payload_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = _json_loads(row.get("payload_json"), {})
        payload.setdefault("user_id", str(row.get("user_id", "")))
        payload.setdefault("username", str(row.get("username", "")))
        payload.setdefault("username_normalized", str(row.get("username", "")))
        payload.setdefault("forge_name", str(row.get("forge_name", "")))
        payload.setdefault("member_number", row.get("member_number"))
        return _identity_payload(payload)

    def _identity_record(self, user_id: str) -> dict[str, Any] | None:
        row = self._one(
            "SELECT * FROM account_identities WHERE user_id = ? LIMIT 1",
            (str(user_id).strip(),),
        )
        return self._identity_payload_from_row(row) if row else None

    def _all_identity_records(self) -> list[dict[str, Any]]:
        return [self._identity_payload_from_row(row) for row in self._all("SELECT * FROM account_identities")]

    def _identity_by_username(self, username: str) -> dict[str, Any] | None:
        token = _normalize_username(username)
        row = self._one(
            "SELECT * FROM account_identities WHERE username = ? LIMIT 1",
            (token,),
        )
        return self._identity_payload_from_row(row) if row else None

    def _identity_by_forge_name(self, forge_name: str) -> dict[str, Any] | None:
        token = _normalize_forge_name_key(forge_name)
        rows = self._all("SELECT * FROM account_identities")
        for row in rows:
            payload = self._identity_payload_from_row(row)
            if str(payload.get("forge_name_normalized", "")) == token:
                return payload
        return None

    def _next_available_member_number(self) -> int:
        rows = self._all("SELECT member_number FROM account_identities")
        taken = {
            int(row.get("member_number"))
            for row in rows
            if str(row.get("member_number", "")).strip()
        }
        candidate = 0
        while candidate in taken:
            candidate += 1
        return candidate

    def _persist_identity_record(self, payload: dict[str, Any]) -> dict[str, Any]:
        token = str(payload.get("user_id", "")).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _identity_storage_payload(payload)
        payload["user_id"] = token
        payload["username"] = _normalize_username(payload.get("username"))
        payload["username_normalized"] = payload["username"]
        payload["roles"] = _normalize_roles(payload.get("roles"))
        payload["updated_at"] = _utc_now()
        payload.setdefault("created_at", _utc_now())
        member_number = payload.get("member_number")
        self._ensure_user(
            token,
            email=str(payload.get("email", "") or f"{token}@forge.local"),
            name=str(payload.get("display_name", "") or token),
            roles=payload["roles"],
            is_admin="admin" in payload["roles"],
            is_local_owner=token == LOCAL_OWNER_ID,
        )
        self._execute(
            """
            INSERT INTO account_identities(user_id, username, forge_name, member_number, payload_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              username = excluded.username,
              forge_name = excluded.forge_name,
              member_number = excluded.member_number,
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (
                token,
                payload["username"],
                str(payload.get("forge_name", "") or ""),
                member_number,
                _json_dumps(payload),
                payload["updated_at"],
            ),
        )
        return deepcopy(payload)

    def _serialize_identity(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = _identity_payload(row)
        username = str(payload.get("username", "")).strip()
        forge_name = str(payload.get("forge_name", "")).strip()
        member_number = int(payload.get("member_number", 0) or 0)
        payload["product_name"] = FORGE_PRODUCT_NAME
        payload["card_title"] = (
            format_card_title(forge_name or username)
            if forge_name or username
            else FORGE_PRODUCT_NAME
        )
        payload["member_number"] = member_number
        payload["member_label"] = str(member_number)
        payload.setdefault("username_change_cooldown_days", 30)
        payload.setdefault("username_can_change_at", None)
        payload["forge_name"] = forge_name
        payload["forge_name_set_at"] = payload.get("forge_name_set_at") or None
        payload["needs_forge_name"] = not bool(forge_name)
        return payload

    def _allocate_username(
        self,
        user_id: str,
        email: str,
        display_name: str,
        requested: str | None = None,
    ) -> str:
        candidates = (
            [_normalize_username(requested)]
            if isinstance(requested, str) and requested.strip()
            else _suggest_username_candidates(email, display_name)
        )
        for base in candidates:
            for suffix in range(0, 1000):
                candidate = base if suffix == 0 else f"{base}-{suffix + 1}"
                candidate = candidate[:32].rstrip("-")
                existing = self._identity_by_username(candidate)
                if existing is None or str(existing.get("user_id", "")) == str(user_id):
                    return candidate
        raise RuntimeError("Unable to allocate a unique username.")

    def assert_signup_username_available(self, username: str, *, email: str = "") -> str:
        desired = _normalize_username(username)
        existing = self._identity_by_username(desired)
        if existing is not None:
            raise ValueError("Username is already taken.")
        return desired

    def ensure_account_identity(
        self,
        user_id: str,
        *,
        email: str = "",
        display_name: str = "",
        requested_username: str | None = None,
        auth_provider: str | None = None,
        roles: list[str] | None = None,
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        requested_email = str(email or "").strip().lower()
        email_token = requested_email or f"{token}@forge.local"
        display_token = str(display_name or token).strip()
        role_list = _normalize_roles(list(roles or []))
        existing = self._identity_record(token)
        now = _utc_now()
        if existing is None:
            username = self._allocate_username(
                token,
                email_token,
                display_token,
                requested=requested_username,
            )
            payload = {
                "user_id": token,
                "email": email_token,
                "username": username,
                "username_normalized": username,
                "display_name": display_token,
                "member_number": self._next_available_member_number(),
                "forge_name": "",
                "forge_name_normalized": "",
                "forge_name_set_at": None,
                "roles": role_list,
                "auth_provider_hints": _string_list(
                    [auth_provider] if auth_provider else []
                ),
                "username_last_changed_at": None,
                "created_at": now,
                "updated_at": now,
            }
        else:
            payload = dict(existing)
            if requested_email:
                payload["email"] = requested_email
            if display_token and not str(payload.get("display_name", "")).strip():
                payload["display_name"] = display_token
            provider_hints = _string_list(payload.get("auth_provider_hints"))
            if auth_provider and auth_provider not in provider_hints:
                provider_hints.append(auth_provider)
            payload["auth_provider_hints"] = provider_hints
        merged_roles = set(_normalize_roles(payload.get("roles")))
        merged_roles.update(role_list)
        if token == LOCAL_OWNER_ID:
            merged_roles.add("admin")
        payload["roles"] = _normalize_roles(list(merged_roles))
        return self._serialize_identity(self._persist_identity_record(payload))

    def get_account_identity(
        self, user_id: str, *, email: str = "", display_name: str = ""
    ) -> dict[str, Any]:
        return self.ensure_account_identity(
            user_id,
            email=email,
            display_name=display_name,
        )

    def update_account_identity(
        self, user_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        current = self.ensure_account_identity(user_id)
        payload = dict(current)
        if "display_name" in changes:
            payload["display_name"] = str(changes.get("display_name", "")).strip()
        if "roles" in changes:
            payload["roles"] = _normalize_roles(changes.get("roles"))
        if "auth_provider_hints" in changes:
            payload["auth_provider_hints"] = _string_list(
                changes.get("auth_provider_hints")
            )
        if "username" in changes:
            desired = _normalize_username(changes.get("username"))
            if desired != str(current.get("username", "")).strip():
                existing = self._identity_by_username(desired)
                if existing is not None and str(existing.get("user_id")) != str(user_id):
                    raise ValueError("Username is already taken.")
                payload["username"] = desired
                payload["username_normalized"] = desired
                payload["username_last_changed_at"] = _utc_now()
        return self._serialize_identity(self._persist_identity_record(payload))

    def set_forge_name(self, user_id: str, forge_name: str) -> dict[str, Any]:
        current = self.ensure_account_identity(user_id)
        existing_name = str(current.get("forge_name", "")).strip()
        display = _normalize_forge_name_display(forge_name)
        normalized = _normalize_forge_name_key(display)
        if existing_name:
            if existing_name.lower() == display.lower():
                return current
            raise PermissionError("Forge name cannot be changed once it is set.")
        existing = self._identity_by_forge_name(normalized)
        if existing is not None and str(existing.get("user_id")) != str(user_id):
            raise ValueError("Forge name is already taken.")
        payload = dict(current)
        payload["forge_name"] = display
        payload["forge_name_normalized"] = normalized
        payload["forge_name_set_at"] = _utc_now()
        return self._serialize_identity(self._persist_identity_record(payload))

    def _default_account_plan(self, user_id: str) -> dict[str, Any]:
        tier = "desktop" if user_id == LOCAL_OWNER_ID or _is_desktop_env() else "free"
        return {
            "user_id": user_id,
            "plan_tier": tier,
            "billing_cycle": "none" if tier == "desktop" else "monthly",
            "quota_overrides": {},
            "upload_policy_overrides": {},
            "started_at": _utc_now(),
            "trial_ends_at": None,
            "stripe_customer_id": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

    def get_account_plan(self, user_id: str) -> dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        row = self._one(
            "SELECT * FROM account_plans WHERE user_id = ? LIMIT 1",
            (token,),
        )
        if row is None:
            return self.upsert_account_plan(token, self._default_account_plan(token))
        payload = _json_loads(row.get("payload_json"), {})
        payload.setdefault("user_id", token)
        payload.setdefault("plan_tier", str(row.get("plan_tier", "free")))
        payload.setdefault("quota_overrides", {})
        payload.setdefault("upload_policy_overrides", {})
        return payload

    def upsert_account_plan(
        self, user_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        current = self._default_account_plan(token)
        row = self._one("SELECT payload_json FROM account_plans WHERE user_id = ?", (token,))
        if row is not None:
            current.update(_json_loads(row.get("payload_json"), {}))
        payload = {**current, **_json_object(changes)}
        payload["user_id"] = token
        payload["plan_tier"] = str(payload.get("plan_tier", "free")).strip().lower() or "free"
        payload["updated_at"] = _utc_now()
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO account_plans(user_id, plan_tier, payload_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              plan_tier = excluded.plan_tier,
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, payload["plan_tier"], _json_dumps(payload), payload["updated_at"]),
        )
        return deepcopy(payload)

    def get_plan_billing_state(self, user_id: str) -> dict[str, Any]:
        token = str(user_id).strip()
        default_payload = {
            "user_id": token,
            "stripe_customer_id": "",
            "stripe_subscription_id": "",
            "payment_method_last4": "",
            "payment_method_brand": "",
            "last_charge_at": None,
            "next_renewal_at": None,
            "status": "inactive",
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM plan_billing_states WHERE user_id = ? LIMIT 1",
            (token,),
        )
        if row is None:
            return self.upsert_plan_billing_state(token, default_payload)
        return {**default_payload, **_json_loads(row.get("payload_json"), {})}

    def upsert_plan_billing_state(
        self, user_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        current = {
            "user_id": token,
            "stripe_customer_id": "",
            "stripe_subscription_id": "",
            "payment_method_last4": "",
            "payment_method_brand": "",
            "last_charge_at": None,
            "next_renewal_at": None,
            "status": "inactive",
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM plan_billing_states WHERE user_id = ? LIMIT 1",
            (token,),
        )
        if row is not None:
            current.update(_json_loads(row.get("payload_json"), {}))
        payload = {**current, **_json_object(changes)}
        payload["user_id"] = token
        payload["updated_at"] = _utc_now()
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO plan_billing_states(user_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), payload["updated_at"]),
        )
        return deepcopy(payload)

    def get_quota_policy(self, plan_tier: str) -> dict[str, Any]:
        token = str(plan_tier).strip().lower() or "free"
        if token == "desktop":
            return {
                "plan_tier": "desktop",
                "max_active_projects": 10_000,
                "max_storage_bytes": 500 * 1024 * 1024 * 1024,
                "max_upload_bandwidth_day_bytes": 50 * 1024 * 1024 * 1024,
                "max_file_size_bytes": 5 * 1024 * 1024 * 1024,
                "allowed_media_types": ["*/*"],
                "upload_rate_limit_count": 10_000,
                "upload_rate_limit_window_seconds": 300,
            }
        defaults = _default_quota_policies()
        return deepcopy(defaults.get(token, defaults["free"]))

    def get_upload_policy(self, plan_tier: str) -> dict[str, Any]:
        token = str(plan_tier).strip().lower() or "free"
        if token == "desktop":
            return {
                "plan_tier": "desktop",
                "max_file_size_bytes": 5 * 1024 * 1024 * 1024,
                "allowed_mime_types": ["*/*"],
                "rate_limit_count": 10_000,
                "rate_limit_window_seconds": 300,
                "abuse_escalation_threshold": 20,
            }
        defaults = _default_upload_policies()
        return deepcopy(defaults.get(token, defaults["free"]))

    def get_quota_snapshot(self, user_id: str) -> dict[str, Any]:
        token = str(user_id).strip()
        default_payload = {
            "user_id": token,
            "storage_used_bytes": 0,
            "active_project_count": 0,
            "daily_upload_bytes": 0,
            "daily_upload_reset_at": _utc_now(),
            "computed_at": _utc_now(),
        }
        row = self._one("SELECT payload_json FROM quota_snapshots WHERE user_id = ?", (token,))
        if row is None:
            return self.upsert_quota_snapshot(token, default_payload)
        return {**default_payload, **_json_loads(row.get("payload_json"), {})}

    def upsert_quota_snapshot(
        self, user_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        current = {
            "user_id": token,
            "storage_used_bytes": 0,
            "active_project_count": 0,
            "daily_upload_bytes": 0,
            "daily_upload_reset_at": _utc_now(),
            "computed_at": _utc_now(),
        }
        row = self._one("SELECT payload_json FROM quota_snapshots WHERE user_id = ?", (token,))
        if row is not None:
            current.update(_json_loads(row.get("payload_json"), {}))
        payload = {**current, **_json_object(changes)}
        payload["user_id"] = token
        payload["computed_at"] = _utc_now()
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO quota_snapshots(user_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), payload["computed_at"]),
        )
        return deepcopy(payload)

    def list_usage_metering_events(
        self, user_id: str, *, limit: int = 50, resource_type: str | None = None
    ) -> list[dict[str, Any]]:
        rows = self._payload_rows(
            "usage_metering_events",
            user_id,
            limit=limit,
        )
        resource_token = str(resource_type or "").strip().lower()
        if resource_token:
            rows = [
                row
                for row in rows
                if str(row.get("resource_type", "")).strip().lower() == resource_token
            ]
        return rows[: max(1, int(limit or 50))]

    def append_usage_metering_event(
        self, user_id: str, event: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(event)
        payload["id"] = str(payload.get("id") or uuid.uuid4())
        payload["user_id"] = token
        payload["created_at"] = str(payload.get("created_at") or _utc_now())
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO usage_metering_events(id, user_id, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (payload["id"], token, _json_dumps(payload), payload["created_at"]),
        )
        return deepcopy(payload)

    def get_abuse_enforcement_state(self, user_id: str) -> dict[str, Any]:
        token = str(user_id).strip()
        default_payload = {
            "user_id": token,
            "state": "normal",
            "reason": "",
            "enforced_at": None,
            "review_by": "",
            "escalation_history": [],
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM abuse_enforcement_states WHERE user_id = ?",
            (token,),
        )
        if row is None:
            return self.upsert_abuse_enforcement_state(token, default_payload)
        return {**default_payload, **_json_loads(row.get("payload_json"), {})}

    def upsert_abuse_enforcement_state(
        self, user_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        current = {
            "user_id": token,
            "state": "normal",
            "reason": "",
            "enforced_at": None,
            "review_by": "",
            "escalation_history": [],
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM abuse_enforcement_states WHERE user_id = ?",
            (token,),
        )
        if row is not None:
            current.update(_json_loads(row.get("payload_json"), {}))
        payload = {**current, **_json_object(changes)}
        payload["user_id"] = token
        payload["updated_at"] = _utc_now()
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO abuse_enforcement_states(user_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), payload["updated_at"]),
        )
        return deepcopy(payload)

    def list_abuse_enforcement_states(
        self, *, state: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        rows = [
            _json_loads(row.get("payload_json"), {})
            for row in self._all(
                "SELECT payload_json FROM abuse_enforcement_states ORDER BY updated_at DESC LIMIT ?",
                (max(1, int(limit or 50)),),
            )
        ]
        expected_state = str(state or "").strip().lower()
        if expected_state:
            rows = [
                row
                for row in rows
                if str(row.get("state", "")).strip().lower() == expected_state
            ]
        return rows

    # Project package settings and budgets

    def get_marketplace_project_settings(
        self, user_id: str, project_id: str
    ) -> dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "default_model": "",
            "default_agent": "",
            "package_activation": [],
            "archive_state": "active",
            "theme": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM project_marketplace_settings WHERE project_id = ?",
            (token,),
        )
        if row is None:
            default_payload["updated_at"] = _utc_now()
            self._execute(
                """
                INSERT INTO project_marketplace_settings(project_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO NOTHING
                """,
                (token, _json_dumps(default_payload), default_payload["updated_at"]),
            )
            return deepcopy(default_payload)
        payload = {**default_payload, **_json_loads(row.get("payload_json"), {})}
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        return payload

    def upsert_marketplace_project_settings(
        self, user_id: str, project_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(project_id).strip()
        payload = {
            **self.get_marketplace_project_settings(user_id, token),
            **_json_object(changes),
        }
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        payload["updated_at"] = _utc_now()
        self._execute(
            """
            INSERT INTO project_marketplace_settings(project_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), payload["updated_at"]),
        )
        return deepcopy(payload)

    def get_project_budget_policy(self, user_id: str, project_id: str) -> dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "spend_warning_cents": 0,
            "hard_cap_cents": 0,
            "notification_email": True,
            "notification_in_app": True,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        row = self._one(
            "SELECT payload_json FROM project_budget_policies WHERE project_id = ?",
            (token,),
        )
        if row is None:
            default_payload["updated_at"] = _utc_now()
            self._execute(
                """
                INSERT INTO project_budget_policies(project_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO NOTHING
                """,
                (token, _json_dumps(default_payload), default_payload["updated_at"]),
            )
            return deepcopy(default_payload)
        return {**default_payload, **_json_loads(row.get("payload_json"), {})}

    def upsert_project_budget_policy(
        self, user_id: str, project_id: str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(project_id).strip()
        payload = {**self.get_project_budget_policy(user_id, token), **_json_object(changes)}
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["updated_at"] = _utc_now()
        self._execute(
            """
            INSERT INTO project_budget_policies(project_id, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (token, _json_dumps(payload), payload["updated_at"]),
        )
        return deepcopy(payload)

    # Scoped memory and provider usage

    def list_scoped_memory_records(
        self,
        user_id: str,
        *,
        scope: str = "conversation",
        project_id: str | None = None,
        session_id: str | None = None,
        include_inherited: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        rows = self._all(
            """
            SELECT * FROM memories
            WHERE user_id = ? AND record_kind = 'scoped_memory' AND deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_token, max(1, min(int(limit or 50) * 3, 600))),
        )
        records = [self._scoped_memory_from_row(row) for row in rows]
        scope_token = _normalize_memory_scope(scope)
        project_token = str(project_id or "").strip() or None
        session_token = str(session_id or "").strip() or None

        def matches(row: dict[str, Any]) -> bool:
            row_scope = _normalize_memory_scope(row.get("scope"))
            row_project_id = str(row.get("project_id") or "").strip() or None
            row_session_id = str(row.get("session_id") or "").strip() or None
            if include_inherited:
                if scope_token == "conversation":
                    if row_scope == "conversation":
                        return session_token is not None and row_session_id == session_token
                    if row_scope == "project":
                        return project_token is not None and row_project_id == project_token
                    return row_scope == "workspace"
                if scope_token == "project":
                    if row_scope == "project":
                        return project_token is not None and row_project_id == project_token
                    return row_scope == "workspace"
                return row_scope == "workspace"
            if row_scope != scope_token:
                return False
            if row_scope == "conversation":
                return session_token is not None and row_session_id == session_token
            if row_scope == "project":
                return project_token is not None and row_project_id == project_token
            return True

        filtered = [row for row in records if matches(row)]
        filtered.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        filtered.sort(key=lambda row: _scope_rank(row.get("scope")))
        return filtered[: max(1, min(int(limit or 50), 200))]

    def _scoped_memory_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = _json_loads(row.get("content_json"), {})
        metadata = _json_loads(row.get("metadata_json"), {})
        return _normalize_scoped_memory_record(
            {
                "id": row.get("id"),
                "user_id": row.get("user_id"),
                "scope": row.get("scope"),
                "project_id": row.get("project_id"),
                "session_id": row.get("session_id"),
                "text": payload.get("text") or row.get("content"),
                "source": payload.get("source", "pinned"),
                "anchor_message_id": payload.get("anchor_message_id"),
                "metadata": metadata,
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
            }
        )

    def create_scoped_memory_record(
        self, user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        raw_payload = _json_object(payload)
        scope_token = _normalize_memory_scope(raw_payload.get("scope"))
        project_token = str(raw_payload.get("project_id") or "").strip() or None
        session_token = str(raw_payload.get("session_id") or "").strip() or None
        text = str(raw_payload.get("text") or "").strip()
        if not text:
            raise ValueError("text is required.")
        if scope_token == "conversation" and session_token is None:
            raise ValueError("session_id is required for conversation memory.")
        if scope_token == "project" and project_token is None:
            raise ValueError("project_id is required for project memory.")
        record = _normalize_scoped_memory_record(
            {
                **raw_payload,
                "id": str(raw_payload.get("id") or uuid.uuid4().hex).strip(),
                "user_id": user_token,
                "scope": scope_token,
                "project_id": project_token,
                "session_id": session_token,
                "text": text,
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
            }
        )
        self._ensure_user(user_token)
        self._execute(
            """
            INSERT INTO memories(
              id, user_id, record_kind, scope, project_id, session_id, content,
              content_json, tags_json, source_json, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, 'scoped_memory', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              content = excluded.content,
              content_json = excluded.content_json,
              tags_json = excluded.tags_json,
              metadata_json = excluded.metadata_json,
              updated_at = excluded.updated_at,
              deleted_at = NULL
            WHERE memories.user_id = excluded.user_id AND memories.record_kind = 'scoped_memory'
            """,
            (
                record["id"],
                user_token,
                record["scope"],
                record.get("project_id"),
                record.get("session_id"),
                record["text"],
                _json_dumps(
                    {
                        "text": record["text"],
                        "source": record.get("source", "pinned"),
                        "anchor_message_id": record.get("anchor_message_id"),
                    }
                ),
                _json_dumps(raw_payload.get("tags", [])),
                _json_dumps(raw_payload.get("source", {})),
                _json_dumps(record.get("metadata", {})),
                record["created_at"],
                record["updated_at"],
            ),
        )
        return deepcopy(record)

    def delete_scoped_memory_record(
        self, user_id: str, memory_id: str
    ) -> dict[str, Any]:
        user_token = str(user_id or "").strip()
        memory_token = str(memory_id or "").strip()
        row = self._one(
            """
            SELECT id FROM memories
            WHERE id = ? AND user_id = ? AND record_kind = 'scoped_memory' AND deleted_at IS NULL
            """,
            (memory_token, user_token),
        )
        if row is None:
            raise KeyError(f"Unknown scoped memory record '{memory_token}'")
        self._execute(
            "UPDATE memories SET deleted_at = ?, updated_at = ? WHERE id = ?",
            (_utc_now(), _utc_now(), memory_token),
        )
        return {"memory_id": memory_token, "deleted": True}

    def list_provider_usage_estimates(
        self, user_id: str, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        return self._payload_rows(
            "provider_usage_estimates",
            user_id,
            limit=limit,
        )

    def append_provider_usage_estimate(
        self, user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        token = str(user_id).strip()
        record = _json_object(payload)
        record["id"] = str(record.get("id") or uuid.uuid4())
        record["user_id"] = token
        record["created_at"] = str(record.get("created_at") or _utc_now())
        self._ensure_user(token)
        self._execute(
            """
            INSERT INTO provider_usage_estimates(id, user_id, provider_id, model_id, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                token,
                str(record.get("provider_id", "")),
                str(record.get("model_id", "")),
                _json_dumps(record),
                record["created_at"],
            ),
        )
        return deepcopy(record)

    # Run stores

    def _upsert_run(
        self, table: str, user_id: str, payload: dict[str, Any], schema: str
    ) -> dict[str, Any]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        record = _json_object(payload)
        run_id = str(record.get("run_id") or record.get("id") or uuid.uuid4().hex).strip()
        record["run_id"] = run_id
        record["user_id"] = user_token
        record["project_id"] = str(record.get("project_id") or "").strip()
        record["session_id"] = str(record.get("session_id") or "").strip()
        if not record["project_id"]:
            raise ValueError("project_id is required.")
        if not record["session_id"]:
            raise ValueError("session_id is required.")
        record["schema"] = str(record.get("schema") or schema)
        record["status"] = str(record.get("status") or "created")
        record["created_at"] = str(record.get("created_at") or record.get("started_at") or _utc_now())
        record["updated_at"] = _utc_now()
        self._ensure_user(user_token)
        self._execute(
            f"""
            INSERT INTO {table}(id, user_id, project_id, status, payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              status = excluded.status,
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            WHERE {table}.user_id = excluded.user_id
            """,
            (
                run_id,
                user_token,
                record["project_id"],
                record["status"],
                _json_dumps(record),
                record["created_at"],
                record["updated_at"],
            ),
        )
        return deepcopy(record)

    def _list_runs(
        self,
        table: str,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        rows = self._all(
            f"SELECT payload_json FROM {table} WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
            (str(user_id).strip(), max(1, min(int(limit or 50), 200)) * 3),
        )
        records = [_json_loads(row.get("payload_json"), {}) for row in rows]
        project_token = str(project_id or "").strip()
        session_token = str(session_id or "").strip()
        status_token = str(status or "").strip().lower()
        filtered: list[dict[str, Any]] = []
        for record in records:
            if project_token and str(record.get("project_id") or "") != project_token:
                continue
            if session_token and str(record.get("session_id") or "") != session_token:
                continue
            if status_token and str(record.get("status") or "") != status_token:
                continue
            filtered.append(record)
        return filtered[: max(1, min(int(limit or 50), 200))]

    def _get_run(self, table: str, user_id: str, run_id: str, label: str) -> dict[str, Any]:
        row = self._one(
            f"SELECT payload_json FROM {table} WHERE id = ? AND user_id = ? LIMIT 1",
            (str(run_id).strip(), str(user_id).strip()),
        )
        if row is None:
            raise KeyError(f"Unknown {label} run '{run_id}'")
        return _json_loads(row.get("payload_json"), {})

    def list_multi_agent_runs(self, user_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        return self._list_runs("multi_agent_runs", user_id, **kwargs)

    def get_multi_agent_run(self, user_id: str, run_id: str) -> dict[str, Any]:
        return self._get_run("multi_agent_runs", user_id, run_id, "multi-agent")

    def upsert_multi_agent_run(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._upsert_run("multi_agent_runs", user_id, payload, "multi_agent_run_graph_v1")

    def list_super_multi_agent_runs(self, user_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        return self._list_runs("super_multi_agent_runs", user_id, **kwargs)

    def get_super_multi_agent_run(self, user_id: str, run_id: str) -> dict[str, Any]:
        return self._get_run("super_multi_agent_runs", user_id, run_id, "Super Multi Agent")

    def upsert_super_multi_agent_run(
        self, user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._upsert_run(
            "super_multi_agent_runs",
            user_id,
            payload,
            "super_multi_agent_run_graph_v1",
        )

    def list_nonstop_runs(self, user_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        return self._list_runs("nonstop_runs", user_id, **kwargs)

    def get_nonstop_run(self, user_id: str, run_id: str) -> dict[str, Any]:
        return self._get_run("nonstop_runs", user_id, run_id, "nonstop")

    def upsert_nonstop_run(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._upsert_run("nonstop_runs", user_id, payload, "nonstop_run_state_v1")

    # Runtime records not previously delegated by PersistenceService.

    def _project_exists(self, project_id: str) -> bool:
        return (
            self._one("SELECT id FROM projects WHERE id = ? LIMIT 1", (str(project_id).strip(),))
            is not None
        )

    def _session_exists(self, session_id: str) -> bool:
        return (
            self._one("SELECT id FROM sessions WHERE id = ? LIMIT 1", (str(session_id).strip(),))
            is not None
        )

    def _require_project(self, project_id: str) -> str:
        token = str(project_id or "").strip()
        if not token:
            raise ValueError("project_id is required.")
        if not self._project_exists(token):
            raise KeyError(f"Unknown project '{token}'")
        return token

    def _content_sha256(self, text: str | None, blob: bytes | None) -> str:
        if blob is not None:
            return hashlib.sha256(blob).hexdigest()
        return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()

    def _managed_content_path(self, project_id: str, file_id: str, raw: Any) -> str:
        token = str(raw or "").strip()
        if not token:
            return ""
        candidate = Path(token).expanduser()
        data_root = self.db_path.parent.resolve()
        resolved = candidate.resolve() if candidate.is_absolute() else (data_root / candidate).resolve()
        try:
            resolved.relative_to(data_root)
        except ValueError as exc:
            raise ValueError("content_path must stay under the Forge SQLite data root.") from exc
        blob_root = (data_root / "blobs" / project_id / file_id).resolve()
        if candidate.is_absolute() and not str(resolved).startswith(str(blob_root.parent)):
            return str(resolved)
        return str(resolved)

    def upsert_file(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        project_token = self._require_project(project_id)
        data = _json_object(payload)
        file_id = str(data.get("file_id") or data.get("id") or uuid.uuid4()).strip()
        name = str(data.get("name") or data.get("title") or data.get("location") or file_id).strip()
        content_text = data.get("content_text")
        if content_text is None and "content" in data:
            content_text = str(data.get("content"))
        raw_blob = data.get("content_blob")
        content_blob = raw_blob if isinstance(raw_blob, bytes) else None
        content_path = self._managed_content_path(project_token, file_id, data.get("content_path"))
        if content_path and content_text is None and content_blob is None:
            resolved = Path(content_path).resolve()
            data_root = self.db_path.parent.resolve()
            try:
                resolved.relative_to(data_root)
            except ValueError as exc:
                raise ValueError("File content path must be managed by Forge.") from exc
        size_bytes = int(data.get("size_bytes") or (len(content_blob) if content_blob else len(str(content_text or "").encode("utf-8"))))
        sha256 = str(data.get("sha256") or self._content_sha256(str(content_text or ""), content_blob)).strip()
        now = _utc_now()
        created_at = str(data.get("created_at") or now)
        updated_at = str(data.get("updated_at") or now)
        self._execute(
            """
            INSERT INTO files(
              id, project_id, name, title, location, source, role, description, notes,
              preview, media_type, size_bytes, encoding, content_blob, content_text,
              content_path, sha256, tags_json, related_vision_ids_json,
              source_tool_name, storage_mode, storage_ref, favorite, archived,
              metadata_json, provenance_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              name = excluded.name,
              title = excluded.title,
              location = excluded.location,
              source = excluded.source,
              role = excluded.role,
              description = excluded.description,
              notes = excluded.notes,
              preview = excluded.preview,
              media_type = excluded.media_type,
              size_bytes = excluded.size_bytes,
              encoding = excluded.encoding,
              content_blob = excluded.content_blob,
              content_text = excluded.content_text,
              content_path = excluded.content_path,
              sha256 = excluded.sha256,
              tags_json = excluded.tags_json,
              related_vision_ids_json = excluded.related_vision_ids_json,
              source_tool_name = excluded.source_tool_name,
              storage_mode = excluded.storage_mode,
              storage_ref = excluded.storage_ref,
              favorite = excluded.favorite,
              archived = excluded.archived,
              metadata_json = excluded.metadata_json,
              provenance_json = excluded.provenance_json,
              updated_at = excluded.updated_at
            """,
            (
                file_id,
                project_token,
                name,
                str(data.get("title") or name),
                str(data.get("location") or name),
                str(data.get("source") or "local"),
                str(data.get("role") or "file"),
                str(data.get("description") or ""),
                str(data.get("notes") or ""),
                str(data.get("preview") or ""),
                str(data.get("media_type") or ""),
                size_bytes,
                str(data.get("encoding") or "utf-8"),
                sqlite3.Binary(content_blob) if content_blob is not None else None,
                str(content_text) if content_text is not None else None,
                content_path,
                sha256,
                _json_dumps(data.get("tags", [])),
                _json_dumps(data.get("related_vision_ids", [])),
                str(data.get("source_tool_name") or ""),
                str(data.get("storage_mode") or ("managed-file" if content_path else "managed")),
                str(data.get("storage_ref") or ""),
                _bool_int(data.get("favorite", False)),
                _bool_int(data.get("archived", False)),
                _json_dumps(data.get("metadata", {})),
                _json_dumps(data.get("provenance", {})),
                created_at,
                updated_at,
            ),
        )
        return self.get_file(project_token, file_id)

    def _file_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = {
            **row,
            "file_id": str(row.get("id", "")),
            "tags": _json_loads(row.get("tags_json"), []),
            "related_vision_ids": _json_loads(row.get("related_vision_ids_json"), []),
            "metadata": _json_loads(row.get("metadata_json"), {}),
            "provenance": _json_loads(row.get("provenance_json"), {}),
            "favorite": bool(row.get("favorite")),
            "archived": bool(row.get("archived")),
        }
        payload.pop("tags_json", None)
        payload.pop("related_vision_ids_json", None)
        payload.pop("metadata_json", None)
        payload.pop("provenance_json", None)
        return payload

    def list_files(self, project_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        project_token = self._require_project(project_id)
        rows = self._all(
            "SELECT * FROM files WHERE project_id = ? ORDER BY updated_at DESC LIMIT ?",
            (project_token, max(1, min(int(limit or 50), 200))),
        )
        return [self._file_from_row(row) for row in rows]

    def get_file(self, project_id: str, file_id: str) -> dict[str, Any]:
        project_token = self._require_project(project_id)
        token = str(file_id).strip()
        row = self._one(
            "SELECT * FROM files WHERE project_id = ? AND id = ? LIMIT 1",
            (project_token, token),
        )
        if row is None:
            raise KeyError(f"Unknown file '{token}'")
        return self._file_from_row(row)

    def delete_file(self, project_id: str, file_id: str) -> dict[str, Any]:
        self.get_file(project_id, file_id)
        self._execute("DELETE FROM files WHERE id = ?", (str(file_id).strip(),))
        return {"file_id": str(file_id).strip(), "deleted": True}

    def upsert_tool(self, project_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        project_token = str(project_id or "").strip() or None
        if project_token is not None:
            self._require_project(project_token)
        data = _json_object(payload)
        tool_id = str(data.get("tool_id") or data.get("id") or data.get("name") or uuid.uuid4()).strip()
        name = str(data.get("name") or tool_id).strip()
        now = _utc_now()
        self._execute(
            """
            INSERT INTO tools(
              id, project_id, name, description, schema_json, handler_code,
              metadata_json, test_status, test_result_json, enabled, source,
              created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              project_id = excluded.project_id,
              name = excluded.name,
              description = excluded.description,
              schema_json = excluded.schema_json,
              handler_code = excluded.handler_code,
              metadata_json = excluded.metadata_json,
              test_status = excluded.test_status,
              test_result_json = excluded.test_result_json,
              enabled = excluded.enabled,
              source = excluded.source,
              updated_at = excluded.updated_at
            """,
            (
                tool_id,
                project_token,
                name,
                str(data.get("description") or ""),
                _json_dumps(data.get("schema") or data.get("schema_json") or {}),
                str(data.get("handler_code") or ""),
                _json_dumps(data.get("metadata") or {}),
                str(data.get("test_status") or "untested"),
                _json_dumps(data.get("test_result") or {}),
                _bool_int(data.get("enabled", True)),
                str(data.get("source") or "dynamic"),
                str(data.get("created_at") or now),
                now,
            ),
        )
        return self.get_tool(project_token, tool_id)

    def _tool_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(row.get("id", "")),
            "tool_id": str(row.get("id", "")),
            "project_id": row.get("project_id"),
            "name": str(row.get("name", "")),
            "description": str(row.get("description", "")),
            "schema": _json_loads(row.get("schema_json"), {}),
            "handler_code": str(row.get("handler_code", "")),
            "metadata": _json_loads(row.get("metadata_json"), {}),
            "test_status": str(row.get("test_status", "")),
            "test_result": _json_loads(row.get("test_result_json"), {}),
            "enabled": bool(row.get("enabled")),
            "source": str(row.get("source", "")),
            "created_at": str(row.get("created_at", "")),
            "updated_at": str(row.get("updated_at", "")),
        }

    def list_tools(self, project_id: str | None = None, *, limit: int = 200) -> list[dict[str, Any]]:
        project_token = str(project_id or "").strip()
        if project_token:
            rows = self._all(
                "SELECT * FROM tools WHERE project_id = ? ORDER BY updated_at DESC LIMIT ?",
                (project_token, max(1, min(int(limit or 200), 500))),
            )
        else:
            rows = self._all(
                "SELECT * FROM tools ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(int(limit or 200), 500)),),
            )
        return [self._tool_from_row(row) for row in rows]

    def get_tool(self, project_id: str | None, tool_id: str) -> dict[str, Any]:
        token = str(tool_id).strip()
        project_token = str(project_id or "").strip()
        if project_token:
            row = self._one(
                "SELECT * FROM tools WHERE id = ? AND project_id = ? LIMIT 1",
                (token, project_token),
            )
        else:
            row = self._one("SELECT * FROM tools WHERE id = ? LIMIT 1", (token,))
        if row is None:
            raise KeyError(f"Unknown tool '{token}'")
        return self._tool_from_row(row)

    def delete_tool_record(self, project_id: str | None, tool_id: str) -> dict[str, Any]:
        self.get_tool(project_id, tool_id)
        self._execute("DELETE FROM tools WHERE id = ?", (str(tool_id).strip(),))
        return {"tool_id": str(tool_id).strip(), "deleted": True}

    def delete_tool(self, project_id: str | None, tool_id: str) -> dict[str, Any]:
        return self.delete_tool_record(project_id, tool_id)

    def append_execution_record(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = _json_object(payload)
        record_id = str(data.get("id") or uuid.uuid4()).strip()
        data["id"] = record_id
        data["created_at"] = str(data.get("created_at") or _utc_now())
        project_token = str(data.get("project_id") or "").strip()
        session_token = str(data.get("session_id") or "").strip()
        if project_token and not self._project_exists(project_token):
            project_token = ""
        if session_token and not self._session_exists(session_token):
            session_token = ""
        self._execute(
            """
            INSERT INTO execution_records(
              id, project_id, session_id, tool_id, tool_name, input_json,
              output_json, status, duration_ms, error, metadata_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                project_token or None,
                session_token or None,
                str(data.get("tool_id") or ""),
                str(data.get("tool_name") or ""),
                _json_dumps(data.get("input") or data.get("input_json") or {}),
                _json_dumps(data.get("output") or data.get("output_json") or {}),
                str(data.get("status") or "succeeded"),
                int(data.get("duration_ms") or 0),
                str(data.get("error") or ""),
                _json_dumps(data.get("metadata") or {}),
                data["created_at"],
            ),
        )
        return self.get_execution_record(record_id)

    def _execution_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(row.get("id", "")),
            "project_id": row.get("project_id"),
            "session_id": row.get("session_id"),
            "tool_id": str(row.get("tool_id", "")),
            "tool_name": str(row.get("tool_name", "")),
            "input": _json_loads(row.get("input_json"), {}),
            "output": _json_loads(row.get("output_json"), {}),
            "status": str(row.get("status", "")),
            "duration_ms": int(row.get("duration_ms", 0) or 0),
            "error": str(row.get("error", "")),
            "metadata": _json_loads(row.get("metadata_json"), {}),
            "created_at": str(row.get("created_at", "")),
        }

    def get_execution_record(self, record_id: str) -> dict[str, Any]:
        token = str(record_id).strip()
        row = self._one("SELECT * FROM execution_records WHERE id = ? LIMIT 1", (token,))
        if row is None:
            raise KeyError(f"Unknown execution record '{token}'")
        return self._execution_from_row(row)

    def delete_execution_record(self, record_id: str) -> dict[str, Any]:
        self.get_execution_record(record_id)
        self._execute("DELETE FROM execution_records WHERE id = ?", (str(record_id).strip(),))
        return {"execution_record_id": str(record_id).strip(), "deleted": True}

    def list_execution_records(
        self,
        *,
        project_id: str | None = None,
        tool_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        rows = self._all(
            "SELECT * FROM execution_records ORDER BY created_at DESC LIMIT ?",
            (max(1, min(int(limit or 50), 200)) * 3,),
        )
        project_token = str(project_id or "").strip()
        tool_token = str(tool_id or "").strip()
        status_token = str(status or "").strip()
        records = [self._execution_from_row(row) for row in rows]
        if project_token:
            records = [row for row in records if str(row.get("project_id") or "") == project_token]
        if tool_token:
            records = [row for row in records if str(row.get("tool_id") or "") == tool_token]
        if status_token:
            records = [row for row in records if str(row.get("status") or "") == status_token]
        return records[: max(1, min(int(limit or 50), 200))]

    def upsert_work_item(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        project_token = self._require_project(project_id)
        data = _json_object(payload)
        work_item_id = str(data.get("work_item_id") or data.get("id") or uuid.uuid4()).strip()
        now = _utc_now()
        self._execute(
            """
            INSERT INTO work_items(
              id, project_id, type, kind, status, title, query_text, content,
              payload_json, tags_json, related_file_ids_json, related_tool_ids_json,
              related_action_ids_json, task_json, response_interaction_json,
              storage_ref, provenance_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              type = excluded.type,
              kind = excluded.kind,
              status = excluded.status,
              title = excluded.title,
              query_text = excluded.query_text,
              content = excluded.content,
              payload_json = excluded.payload_json,
              tags_json = excluded.tags_json,
              related_file_ids_json = excluded.related_file_ids_json,
              related_tool_ids_json = excluded.related_tool_ids_json,
              related_action_ids_json = excluded.related_action_ids_json,
              task_json = excluded.task_json,
              response_interaction_json = excluded.response_interaction_json,
              storage_ref = excluded.storage_ref,
              provenance_json = excluded.provenance_json,
              updated_at = excluded.updated_at
            """,
            (
                work_item_id,
                project_token,
                str(data.get("type") or data.get("kind") or "note"),
                str(data.get("kind") or ""),
                str(data.get("status") or "completed"),
                str(data.get("title") or "Untitled work item"),
                str(data.get("query_text") or ""),
                str(data.get("content") or ""),
                _json_dumps(data),
                _json_dumps(data.get("tags") or []),
                _json_dumps(data.get("related_file_ids") or []),
                _json_dumps(data.get("related_tool_ids") or []),
                _json_dumps(data.get("related_action_ids") or []),
                _json_dumps(data.get("task") or {}),
                _json_dumps(data.get("response_interaction") or {}),
                str(data.get("storage_ref") or ""),
                _json_dumps(data.get("provenance") or {}),
                str(data.get("created_at") or now),
                now,
            ),
        )
        return self.get_work_item(project_token, work_item_id)

    def _work_item_from_row(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = _json_loads(row.get("payload_json"), {})
        payload.update(
            {
                "id": str(row.get("id", "")),
                "work_item_id": str(row.get("id", "")),
                "project_id": str(row.get("project_id", "")),
                "type": str(row.get("type", "")),
                "kind": str(row.get("kind", "")),
                "status": str(row.get("status", "")),
                "title": str(row.get("title", "")),
                "query_text": str(row.get("query_text", "")),
                "content": str(row.get("content", "")),
                "tags": _json_loads(row.get("tags_json"), []),
                "related_file_ids": _json_loads(row.get("related_file_ids_json"), []),
                "related_tool_ids": _json_loads(row.get("related_tool_ids_json"), []),
                "related_action_ids": _json_loads(row.get("related_action_ids_json"), []),
                "task": _json_loads(row.get("task_json"), {}),
                "response_interaction": _json_loads(row.get("response_interaction_json"), {}),
                "storage_ref": str(row.get("storage_ref", "")),
                "provenance": _json_loads(row.get("provenance_json"), {}),
                "created_at": str(row.get("created_at", "")),
                "updated_at": str(row.get("updated_at", "")),
            }
        )
        return payload

    def list_work_items(
        self,
        project_id: str,
        *,
        limit: int = 50,
        status: str | None = None,
        kind: str | None = None,
    ) -> list[dict[str, Any]]:
        project_token = self._require_project(project_id)
        rows = self._all(
            "SELECT * FROM work_items WHERE project_id = ? ORDER BY updated_at DESC LIMIT ?",
            (project_token, max(1, min(int(limit or 50), 200)) * 3),
        )
        records = [self._work_item_from_row(row) for row in rows]
        status_token = str(status or "").strip()
        kind_token = str(kind or "").strip()
        if status_token:
            records = [row for row in records if str(row.get("status")) == status_token]
        if kind_token:
            records = [row for row in records if str(row.get("kind")) == kind_token]
        return records[: max(1, min(int(limit or 50), 200))]

    def get_work_item(self, project_id: str, work_item_id: str) -> dict[str, Any]:
        project_token = self._require_project(project_id)
        token = str(work_item_id).strip()
        row = self._one(
            "SELECT * FROM work_items WHERE project_id = ? AND id = ? LIMIT 1",
            (project_token, token),
        )
        if row is None:
            raise KeyError(f"Unknown work item '{token}'")
        return self._work_item_from_row(row)

    def delete_work_item_record(self, project_id: str, work_item_id: str) -> dict[str, Any]:
        self.get_work_item(project_id, work_item_id)
        self._execute("DELETE FROM work_items WHERE id = ?", (str(work_item_id).strip(),))
        return {"work_item_id": str(work_item_id).strip(), "deleted": True}

    def delete_work_item(self, project_id: str, work_item_id: str) -> dict[str, Any]:
        return self.delete_work_item_record(project_id, work_item_id)


__all__ = [
    "DesktopFeatureDisabled",
    "SQLITE_DEV_DB_NAME",
    "SQLITE_PUBLISH_DB_NAME",
    "SQLitePersistenceStore",
    "clear_sqlite_persistence_state",
    "close_sqlite_connections",
    "sqlite_data_dir",
    "sqlite_db_name_for_env",
    "sqlite_default_db_path",
]
