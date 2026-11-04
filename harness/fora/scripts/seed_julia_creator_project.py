#!/usr/bin/env python3
"""Seed / refresh the JuLia project as a real-directory project.

Usage (from JuLia repo root):

    python harness/fora/scripts/seed_julia_creator_project.py
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FORA_ROOT = ROOT / "harness" / "fora"
for p in (str(FORA_ROOT), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from system.kernel.creator_home import (  # noqa: E402
    CREATOR_HOME_MARKER,
    load_project_instructions_template,
)
from system.kernel.project_workspace import ensure_workspace_path_in_state  # noqa: E402


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _default_db() -> Path:
    # The one locked JuLia lives only in Fora-for-Fora. Regular Fora (dev) and
    # publish must not receive this seed.
    return Path.home() / ".forge" / "data" / "forge-foraoffora.db"


def _ensure_schema(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    migration = (
        FORA_ROOT
        / "backend"
        / "services"
        / "stores"
        / "sqlite_migrations"
        / "001_initial_desktop_schema.sql"
    )
    con = sqlite3.connect(str(db_path))
    try:
        tables = {
            str(row[0])
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "projects" not in tables or "users" not in tables:
            if not migration.is_file():
                raise SystemExit(f"SQLite schema missing: {migration}")
            con.executescript(migration.read_text(encoding="utf-8"))
            con.commit()
    finally:
        con.close()


def _ensure_owner_user(con: sqlite3.Connection, user_id: str) -> None:
    row = con.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if row:
        return
    now = _utc_now()
    con.execute(
        """
        INSERT INTO users(
            id, email, name, is_local_owner, created_at, updated_at
        ) VALUES (?, ?, ?, 1, ?, ?)
        """,
        (user_id, f"{user_id}@local", user_id, now, now),
    )


def _load_instructions() -> str:
    text = load_project_instructions_template().strip()
    if CREATOR_HOME_MARKER not in text:
        text = f"{CREATOR_HOME_MARKER}\n\n{text}"
    return text


def _default_state() -> dict:
    state = {
        "locked_home": True,
        "locked": True,
        "creator_home": True,  # legacy flag still recognized for lock
        "project_role": "creator_home",
        "creator_name": "Jashu",
        "repo_name": "JuLia",
        "active_model_id": "chair",
        "parameters": {},
        "project_state": {},
    }
    return ensure_workspace_path_in_state(state, default_path=ROOT)


def seed(
    db_path: Path,
    user_ids: list[str],
    title: str = "JuLia",
    workspace: Path | None = None,
) -> list[str]:
    _ensure_schema(db_path)
    bound = Path(workspace).expanduser().resolve() if workspace else ROOT.resolve()

    instructions = _load_instructions()
    profile = {
        "project_conventions": {
            "directory_layout": "This project directory IS the JuLia repo. creator/ holds continuity markdown.",
            "file_naming": "Keep repo conventions; creator/*.md human-readable",
            "description": instructions,
            "lint_rules": {},
        },
        "verification_flow": {
            "primary_method": "focused local tests + typecheck when touching code",
            "ci_command": None,
            "local_test_command": "python -m pytest -q",
            "require_green_before_merge": False,
        },
        "planning_style": {
            "mode": "plan",
            "propose_plan_threshold": 3,
            "include_rollback_note": True,
        },
        "tool_defaults": {},
        "model_defaults": {},
    }

    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    now = _utc_now()
    created: list[str] = []
    workspace = str(bound)

    try:
        for user_id in user_ids:
            _ensure_owner_user(con, user_id)
            row = con.execute(
                """
                SELECT id, state_json FROM projects
                WHERE owner_user_id = ? AND lower(title) = lower(?)
                LIMIT 1
                """,
                (user_id, title),
            ).fetchone()

            state = ensure_workspace_path_in_state(_default_state(), default_path=bound)
            if row:
                project_id = str(row["id"])
                try:
                    existing = json.loads(row["state_json"] or "{}")
                    if isinstance(existing, dict):
                        keep = {k: existing[k] for k in ("parameters", "project_state") if k in existing}
                        existing.update(state)
                        existing.update(keep)
                        state = existing
                except Exception:
                    pass
                state["workspace_path"] = workspace
                con.execute(
                    """
                    UPDATE projects
                    SET description = ?,
                        state_json = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        f"Real directory project → {workspace}",
                        json.dumps(state, ensure_ascii=False),
                        now,
                        project_id,
                    ),
                )
                action = "updated"
            else:
                project_id = str(uuid.uuid4())
                state["workspace_path"] = workspace
                con.execute(
                    """
                    INSERT INTO projects(
                        id, owner_user_id, title, description, color,
                        parameters_json, state_json, settings_json, package_stack_json,
                        archived_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        project_id,
                        user_id,
                        title,
                        f"Real directory project → {workspace}",
                        "#a7d8bd",
                        json.dumps({}, ensure_ascii=False),
                        json.dumps(state, ensure_ascii=False),
                        json.dumps({"model_type": "chair"}, ensure_ascii=False),
                        json.dumps([], ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                action = "created"

            con.execute(
                """
                INSERT INTO project_profiles(user_id, project_id, profile_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, project_id) DO UPDATE SET
                  profile_json = excluded.profile_json,
                  updated_at = excluded.updated_at
                """,
                (
                    user_id,
                    project_id,
                    json.dumps(profile, ensure_ascii=False),
                    now,
                ),
            )
            created.append(
                f"{action}: user={user_id} project_id={project_id} "
                f"title={title} workspace_path={workspace}"
            )

        con.commit()
    finally:
        con.close()

    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed JuLia real-directory project")
    parser.add_argument("--db", type=Path, default=_default_db())
    parser.add_argument("--user-id", action="append", dest="user_ids")
    parser.add_argument("--title", default="JuLia")
    parser.add_argument(
        "--workspace",
        type=Path,
        default=ROOT,
        help="Live JuLia directory the locked project points at (not julia_copy).",
    )
    args = parser.parse_args()
    # Default: seed Fora-for-Fora user only. Never seed publish or regular Fora
    # (forge-dev.db) — that Fora has no locked JuLia.
    user_ids = args.user_ids or ["dev-local-user"]
    lines = seed(
        args.db,
        user_ids=user_ids,
        title=args.title,
        workspace=args.workspace,
    )
    print("JuLia project seed complete (Fora-for-Fora DB only; project = live directory):")
    for line in lines:
        print(" ", line)
    print("Instructions:", ROOT / "creator" / "PROJECT_INSTRUCTIONS.md")
    print(
        "Note: forge-dev.db and forge-publish.db are intentionally not seeded."
    )


if __name__ == "__main__":
    main()
