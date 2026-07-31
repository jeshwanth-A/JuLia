#!/usr/bin/env python3
"""Seed / refresh the JuLia project as a real-directory project.

Usage (from JuLia repo root):

    python dev/scripts/seed_julia_creator_project.py
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from system.kernel.creator_home import (  # noqa: E402
    CREATOR_HOME_MARKER,
    load_project_instructions_template,
)
from system.kernel.project_workspace import ensure_workspace_path_in_state  # noqa: E402


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _default_db() -> Path:
    return Path.home() / ".forge" / "data" / "forge.db"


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


def seed(db_path: Path, user_ids: list[str], title: str = "JuLia") -> list[str]:
    if not db_path.is_file():
        raise SystemExit(
            f"SQLite DB not found: {db_path}\nStart Forge once so ~/.forge/data/forge.db exists."
        )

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
    workspace = str(ROOT.resolve())

    try:
        for user_id in user_ids:
            row = con.execute(
                """
                SELECT id, state_json FROM projects
                WHERE owner_user_id = ? AND lower(title) = lower(?)
                LIMIT 1
                """,
                (user_id, title),
            ).fetchone()

            state = _default_state()
            if row:
                project_id = str(row["id"])
                try:
                    existing = json.loads(row["state_json"] or "{}")
                    if isinstance(existing, dict):
                        existing.update(state)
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
    args = parser.parse_args()
    user_ids = args.user_ids or ["local-owner", "dev-local-user"]
    lines = seed(args.db, user_ids=user_ids, title=args.title)
    print("JuLia project seed complete (project = real directory):")
    for line in lines:
        print(" ", line)
    print("Instructions:", ROOT / "creator" / "PROJECT_INSTRUCTIONS.md")


if __name__ == "__main__":
    main()
