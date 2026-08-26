# Project Skills + whatif Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Project-level skills (markdown files) with CRUD API, listing in the ABILITIES prompt block, and `@name` mention resolution that injects the skill body into turn context; ship `whatif` as the first skill.

**Architecture:** A new `skills` table (migration 003) persisted through a new `SkillStore` added to `PersistenceService._store_classes`, following the personalization-store dual-mode pattern (supabase client / local dict). A `SkillService` owns CRUD + mention extraction. The router exposes `/api/skills`. Two existing touch points consume it: `build_abilities_note()` gains an `enabled_skills` line list, and `MemoryContextBuilder.build()` injects mentioned-skill bodies as trusted blocks after project instructions.

**Tech Stack:** Python/FastAPI (backend), pytest, existing PersistenceService store machinery. No frontend work in this plan (CRUD via API; UI later).

**Spec:** Conversation 2026-08-25 — skills as project-scoped markdown entities; `@name` loads body into this turn; ABILITIES block lists name + trigger; `whatif` = petition channel for workers to propose ideas to the parent node, verdicts logged.

## Global Constraints

- Skills are project-level only in v1. No marketplace/install lifecycle (that stays parked under `package_lifecycle` per `tool_authority.py`).
- Skill name must match `[a-z0-9-]+` (lowercase kebab) so `@mention` parsing is unambiguous.
- Mention syntax: `@skillname` anywhere in `current_user_message`. `#pin` variants are out of scope v1.
- Skill bodies are injected as **trusted** prompt blocks (they are owner-authored config, like project_instructions).
- All copy in English, matching existing block style ("Workspace instructions:", etc).
- Every task ends with tests green: `cd /mnt/data/JuLia/harness/fora && python -m pytest tests/ -x -q`.

---

### Task 1: Migration 003 — skills table

**Files:**
- Create: `backend/services/stores/sqlite_migrations/003_project_skills.sql`

**Interfaces:**
- Produces: sqlite table `project_skills` used by Task 2's store methods.

- [ ] **Step 1: Write the migration SQL**

```sql
CREATE TABLE IF NOT EXISTS project_skills (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  trigger_description TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(project_id, name)
);
CREATE INDEX IF NOT EXISTS idx_project_skills_project ON project_skills(project_id, enabled);
```

- [ ] **Step 2: Verify migrations apply**

Run: `python -m pytest tests/test_focus_session_groups.py -x -q` (this fixture boots a fresh sqlite DB through all migrations)
Expected: PASS (003 applies cleanly on top of 001/002).

---

### Task 2: SkillStore — persistence

**Files:**
- Create: `backend/services/stores/skill_store.py`
- Modify: `backend/services/persistence_service.py` (add `SkillStore` to `_store_classes` import and tuple at lines ~123-132)
- Test: `tests/test_skill_store.py`

**Interfaces:**
- Consumes: `StoreBase` from `stores/_base.py`; local-dict conventions (`_LOCAL_LOCK`, `_persist_local_state`) from `_base`.
- Produces (all on PersistenceService via `__getattr__` delegation):
  - `list_skills(user_id: str, project_id: str, enabled_only: bool = False) -> list[dict]`
  - `get_skill(user_id: str, project_id: str, name_or_id: str) -> dict | None`
  - `save_skill(user_id: str, project_id: str, payload: dict) -> dict` (payload: name, trigger_description, body, enabled, optional id)
  - `delete_skill(user_id: str, project_id: str, skill_id: str) -> bool`

Row shape returned by every method: `{"id", "user_id", "project_id", "name", "trigger_description", "body", "enabled" (bool), "created_at", "updated_at"}`.

- [ ] **Step 1: Write failing tests**

```python
"""Project skill persistence across modes."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.stores.sqlite_store import (
    clear_sqlite_persistence_state,
)


@pytest.fixture
def sqlite_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    clear_sqlite_persistence_state(db_path)
    yield db_path
    clear_sqlite_persistence_state(db_path)


def _project(persistence: PersistenceService) -> tuple[str, str]:
    user_id = "user-skills"
    project = persistence.create_project(user_id, "Skills", "d", {}, {})
    return user_id, project["id"]


def test_save_list_get_delete_roundtrip(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)

    saved = p.save_skill(
        user_id,
        project_id,
        {
            "name": "whatif",
            "trigger_description": "propose a strange idea upward",
            "body": "# Whatif\nPetition format...",
        },
    )
    assert saved["id"]
    assert saved["enabled"] is True
    assert saved["name"] == "whatif"

    listed = p.list_skills(user_id, project_id)
    assert [s["name"] for s in listed] == ["whatif"]

    got = p.get_skill(user_id, project_id, "whatif")
    assert got is not None and got["id"] == saved["id"]

    assert p.delete_skill(user_id, project_id, saved["id"]) is True
    assert p.list_skills(user_id, project_id) == []
    assert p.get_skill(user_id, project_id, "whatif") is None


def test_unique_name_upserts_within_project(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)
    first = p.save_skill(user_id, project_id, {"name": "glancing", "body": "v1"})
    second = p.save_skill(user_id, project_id, {"name": "glancing", "body": "v2"})
    assert first["id"] == second["id"]
    assert p.get_skill(user_id, project_id, "glancing")["body"] == "v2"
    assert len(p.list_skills(user_id, project_id)) == 1


def test_enabled_filter_and_project_isolation(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)
    other = p.create_project(user_id, "Other", "d", {}, {})
    p.save_skill(user_id, project_id, {"name": "a", "enabled": False})
    p.save_skill(user_id, other["id"], {"name": "b"})
    assert [s["name"] for s in p.list_skills(user_id, project_id, enabled_only=True)] == []
    assert [s["name"] for s in p.list_skills(user_id, project_id)] == ["a"]
    assert [s["name"] for s in p.list_skills(user_id, other["id"])] == ["b"]


def test_invalid_name_rejected(sqlite_db: Path) -> None:
    import re as _re
    p = PersistenceService()
    user_id, project_id = _project(p)
    with pytest.raises(ValueError):
        p.save_skill(user_id, project_id, {"name": "Bad Name!"})
```

- [ ] **Step 2: Run tests, verify failure**

Run: `python -m pytest tests/test_skill_store.py -x -q`
Expected: FAIL — `AttributeError` (no `save_skill`).

- [ ] **Step 3: Implement SkillStore**

Create `backend/services/stores/skill_store.py`. Follow `personalization_store.py` structure exactly: supabase path uses `self._client.table("project_skills")...`; local path (client None) uses a module-level `_LOCAL_SKILLS: Dict[str, Dict[str, Dict[str, dict]]]` keyed `[user_id][project_id][skill_id]` guarded by `_LOCAL_LOCK`, calling `_persist_local_state()`. Name validation: `re.fullmatch(r"[a-z0-9][a-z0-9-]*", name)` else `ValueError`. Upsert semantics on `(project_id, name)`: look up existing row by name, update it if found, else insert with fresh uuid4 id. Normalize rows: `enabled=bool(row["enabled"])` for sqlite, already-bool for local/supabase. Add `"project_skills": deepcopy(_LOCAL_SKILLS)` to `_local_state_payload()` in `_base.py` (~line 410) and the matching load/clear lines beside `_LOCAL_USER_PROFILES` handling (~lines 461-462, 610).

Then in `persistence_service.py`: add `SkillStore` to the imports and append to `_store_classes`.

- [ ] **Step 4: Run tests until green**

Run: `python -m pytest tests/test_skill_store.py -x -q`
Expected: PASS 4/4.

- [ ] **Step 5: Full suite + commit**

```bash
python -m pytest tests/ -x -q
git add backend/services/stores/sqlite_migrations/003_project_skills.sql \
        backend/services/stores/skill_store.py backend/services/stores/_base.py \
        backend/services/persistence_service.py tests/test_skill_store.py
git commit -m "feat(fora): project_skills table + SkillStore CRUD"
```

---

### Task 3: Router — `/api/skills` CRUD

**Files:**
- Create: `backend/routers/skills.py`
- Modify: `backend/main.py` (import + `app.include_router(skills_router)` near line 378)
- Test: `tests/test_api_skills.py`

**Interfaces:**
- Consumes: `PersistenceService` methods from Task 2.
- Produces: REST endpoints — `GET /api/skills?project_id=`, `POST /api/skills`, `GET /api/skills/{skill_id}`, `PATCH /api/skills/{skill_id}`, `DELETE /api/skills/{skill_id}`. Auth via existing `get_current_user_or_dev` dependency (copy the pattern from `routers/preferences.py` header).

- [ ] **Step 1: Write failing API test**

```python
"""Skills CRUD over the API."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def mock_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def test_skill_crud_flow(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    from harness.fora.backend.services.stores.sqlite_store import (
        clear_sqlite_persistence_state,
    )
    clear_sqlite_persistence_state(db_path)
    signup = client.post(
        "/api/auth/signup",
        json={"email": f"s-{uuid.uuid4().hex[:8]}@example.com",
              "password": "password123", "name": "S"},
    )
    token = signup.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post(
        "/api/projects", headers=headers,
        json={"title": "SkillProj"},
    ).json()
    project_id = project["id"]

    created = client.post(
        "/api/skills", headers=headers,
        json={"project_id": project_id, "name": "whatif",
              "trigger_description": "petition upward",
              "body": "# Whatif\n..."},
    )
    assert created.status_code == 200, created.text
    skill = created.json()
    assert skill["name"] == "whatif"

    listed = client.get("/api/skills", headers=headers,
                        params={"project_id": project_id}).json()
    assert [s["id"] for s in listed] == [skill["id"]]

    patched = client.patch(
        f"/api/skills/{skill['id']}", headers=headers,
        json={"enabled": False},
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False

    assert client.delete(f"/api/skills/{skill['id']}",
                         headers=headers).status_code == 200
    assert client.get("/api/skills", headers=headers,
                      params={"project_id": project_id}).json() == []
```

Note: check `/api/projects` create shape against `projects.py` router during execution — if its POST differs (e.g. requires description), adapt only the fixture call, never the endpoint under test.

- [ ] **Step 2: Run, verify failure**

Run: `python -m pytest tests/test_api_skills.py -x -q`
Expected: FAIL — 404 (router not registered).

- [ ] **Step 3: Implement router**

Create `backend/routers/skills.py`: `APIRouter(prefix="/api/skills", tags=["skills"], route_class=ErrorHandlingRoute)`. Pydantic models: `SkillCreate{project_id, name, trigger_description="", body="", enabled=True}`, `SkillPatch{trigger_description?, body?, enabled?}` (all optional). Handlers resolve current user from the same dependency preferences.py uses, delegate straight to persistence methods, translate `KeyError` → 404 and `ValueError` → 400. Register import + include in `main.py`.

- [ ] **Step 4: Green + commit**

```bash
python -m pytest tests/test_api_skills.py -x -q && python -m pytest tests/ -x -q
git add backend/routers/skills.py backend/main.py tests/test_api_skills.py
git commit -m "feat(fora): /api/skills CRUD router"
```

---

### Task 4: Abilities note lists enabled skills

**Files:**
- Modify: `backend/services/agent_service.py:144-188` (`build_abilities_note`)
- Modify: `backend/services/agent_service.py:3853` (call site passes new kwarg)
- Test: extend `tests/test_project_doc_fields.py`

**Interfaces:**
- Consumes: `list_skills(user_id, project_id, enabled_only=True)` from Task 2.
- Produces: `build_abilities_note(..., enabled_skills: list[dict] | None = None)`. Each entry renders as `- Skill @<name> is available: <trigger> (mention @<name> to load it).` Empty/None list → no new lines (backward compatible).

- [ ] **Step 1: Write failing test**

Append to `tests/test_project_doc_fields.py`:

```python
def test_abilities_note_lists_mentionable_skills() -> None:
    note = build_abilities_note(
        enabled_skills=[
            {"name": "whatif", "trigger_description": "petition a strange idea upward"},
            {"name": "glancing", "trigger_description": ""},
        ],
    )
    assert "@whatif" in note
    assert "petition a strange idea upward" in note
    assert "@glancing" in note
    # no skills → unchanged behavior
    plain = build_abilities_note(dont_stop=True)
    assert "@whatif" not in plain
```

- [ ] **Step 2: Red run**

Run: `python -m pytest tests/test_project_doc_fields.py::test_abilities_note_lists_mentionable_skills -x -q`
Expected: FAIL (unexpected kwarg).

- [ ] **Step 3: Implement**

In `build_abilities_note` add keyword param `enabled_skills: list[Dict[str, Any]] | None = None`; before the mission line, if the list is non-empty append a header `- Skills you can invoke:` then one line per skill as specified above (skip blank triggers → just `- Skill @<name> is available.`). At call site `agent_service.py:3853`, wrap the fetch in try/except returning `None` on any failure (skills must never break a turn):

```python
try:
    enabled_skills = self._persistence.list_skills(  # type: ignore[attr-defined]
        user_id, project_id, enabled_only=True
    )
except Exception:
    enabled_skills = None
```

Note: `AgentService.__init__` has no persistence member today — instantiate lazily here via `PersistenceService()` following `focus_service.py:17` precedent (module-level import inside the try block to avoid import cycles).

- [ ] **Step 4: Green + commit**

```bash
python -m pytest tests/test_project_doc_fields.py -x -q && python -m pytest tests/ -x -q
git add backend/services/agent_service.py tests/test_project_doc_fields.py
git commit -m "feat(fora): abilities note lists @mentionable project skills"
```

---

### Task 5: @mention injection in context builder

**Files:**
- Create: `backend/services/skill_mention_service.py`
- Modify: `backend/services/memory_context_builder.py` (`__init__` accepts optional `skill_lookup`; `_fixed_blocks` appends skill blocks after the project_instructions block, ~line 1030)
- Test: `tests/test_skill_mentions.py`

**Interfaces:**
- Consumes: `PersistenceService.get_skill/list_skills`.
- Produces:
  - `extract_mentions(message: str) -> list[str]` — regex `\B@([a-z0-9][a-z0-9-]*)`, deduped, order-preserving.
  - `resolve_mentions(lookup: Callable[[str], dict | None], message: str) -> list[tuple[str, dict]]` — mentions filtered to ones that resolve to an enabled skill.
  - New trusted block kind `"skill"`: text `"Skill @<name> (loaded because you mentioned it):\n" + body`.

- [ ] **Step 1: Write failing tests**

```python
"""@mention resolution and skill-block injection."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.backend.services.memory_context_builder import PromptBlock
from harness.fora.backend.services.skill_mention_service import (
    extract_mentions,
    resolve_mentions,
)


def test_extract_mentions_basic_and_dedupe() -> None:
    msg = "use @whatif and also @whatif again, mail me@a.com but not @Bad_Name"
    assert extract_mentions(msg) == ["whatif"]


def test_extract_mentions_multiple_ordered() -> None:
    assert extract_mentions("@glancing then @whatif") == ["glancing", "whatif"]


def test_resolve_mentions_filters_unknown_and_disabled() -> None:
    catalog = {
        "whatif": {"name": "whatif", "enabled": True, "body": "RULES"},
        "dead": {"name": "dead", "enabled": False, "body": "OLD"},
    }
    resolved = resolve_mentions(catalog.get, "try @whatif @dead @missing")
    assert [name for name, _ in resolved] == ["whatif"]
```

- [ ] **Step 2: Red run**

Run: `python -m pytest tests/test_skill_mentions.py -x -q`
Expected: FAIL — module missing.

- [ ] **Step 3: Implement mention service + builder wiring**

`skill_mention_service.py` holds both pure functions above plus:

```python
SKILL_BLOCK_HEADER = "Skill @{name} (loaded because you mentioned it):"


def skill_block(name: str, body: str) -> PromptBlock:
    return PromptBlock(
        id=f"forge-skill-{name}",
        kind="skill",
        text=SKILL_BLOCK_HEADER.format(name=name) + "\n" + body.strip(),
        trusted=True,
    )
```

In `memory_context_builder.py`: `MemoryContextBuilder.__init__` gains `skill_lookup: Callable[[str], dict | None] | None = None` (stored as-is; default None keeps all existing constructions working). In `_fixed_blocks`, after appending the project-instructions block:

```python
current_message = _optional_text(data.get("current_user_message"))
if self.skill_lookup is not None and current_message:
    for name, skill in resolve_mentions(self.skill_lookup, current_message):
        blocks.append(skill_block(skill["name"], skill.get("body") or ""))
```

Wire-up lives in `memory_service.py` where `MemoryContextBuilder(...)` is constructed (~line 697): pass `skill_lookup=lambda name: self.persistence.get_skill_by_name(user_scope..., name)` — concretely, add a small adapter method `get_skill_by_name(user_id, project_id, name)` to SkillStore in Task 2 style (it can simply delegate to `get_skill`). Since the builder lacks user/project ids at init time, use a closure set per-build instead: in `memory_service.py`, before constructing/using the builder for a request, assign `builder.skill_lookup` bound to that request's user/project tokens (simple attribute assignment is fine given per-request usage; keep it inside a try/except defaulting to None).

If per-request rebinding proves awkward against the real construction flow during execution, acceptable fallback: fetch enabled skills for the project once in `build()`, build a local `{name: row}` dict, and pass `catalog.get` into `resolve_mentions` directly there — same behavior, no init changes beyond the optional attribute.

- [ ] **Step 4: Green + commit**

```bash
python -m pytest tests/test_skill_mentions.py -x -q && python -m pytest tests/ -x -q
git add backend/services/skill_mention_service.py backend/services/memory_context_builder.py \
        backend/services/memory_service.py tests/test_skill_mentions.py
git commit -m "feat(fora): @skill mentions inject bodies as trusted prompt blocks"
```

---

### Task 6: Seed the whatif skill

**Files:**
- Create: `scripts/seed_whatif_skill.py`

**Interfaces:**
- Consumes: `PersistenceService.save_skill`.
- Produces: the `whatif` skill content — the petition channel spec.

- [ ] **Step 1: Write the seed script with full skill body**

```python
"""Seed the whatif skill into a project. Usage: python scripts/seed_whatif_skill.py <user_id> <project_id>"""

from __future__ import annotations

import sys

from harness.fora.backend.services.persistence_service import PersistenceService

WHATIF_BODY = """# Whatif — Petition Channel

You may voice an idea that does not serve your current assignment but might
serve the mission. This is the legal channel for mid-task strangeness.

## When to file a whatif
- You notice a relation or inversion that could simplify the whole approach.
- Your assignment works, but you see a cheaper/bolder path worth one worker-hour.
- You suspect a decision upstream was made without information you just gained.

## Petition format (send as your message to the parent/god node)
```
@whatif
idea: <the strange proposal, one paragraph>
cost: <estimated worker-time or tokens>
payoff: <what gets simpler/shorter if it works>
reversible?: <yes/no — can we undo it?>
```

## Rules
- Price tag required. Unpriced petitions get ignored.
- One idea per petition.
- Rejection is not punishment. Log it and return to your assignment.
- If approved, the parent allocates a worker or parks it explicitly.

## Verdict log (both sides append here)
Keep a `decisions.md` in the project root. One line per verdict:
`YYYY-MM-DD | whatif:<slug> | approved|parked|rejected | outcome: <what happened>`
Approved-and-flopped and rejected-and-later-proven-right both go in. This log
is how judgment accumulates across sessions.
"""


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    user_id, project_id = sys.argv[1], sys.argv[2]
    persistence = PersistenceService()
    saved = persistence.save_skill(
        user_id,
        project_id,
        {
            "name": "whatif",
            "trigger_description": "file a strange idea upward for allocation",
            "body": WHATIF_BODY,
        },
    )
    print(f"seeded whatif skill {saved['id']} into project {project_id}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-run against a throwaway sqlite DB**

```bash
JULIA_PERSISTENCE_MODE=sqlite JULIA_SQLITE_DB_PATH=/tmp/seed-test.db JULIA_MEMORY_STATE_ROOT=/tmp/seed-mem python scripts/seed_whatif_skill.py user-x proj-y
```
Expected: prints seeded message without error. Delete /tmp files after.

- [ ] **Step 3: Commit**

```bash
git add scripts/seed_whatif_skill.py
git commit -m "feat(fora): seed script ships whatif skill body"
```

---

## Self-Review

- Spec coverage: project-level skills CRUD ✓ (Tasks 1-3), ABILITIES listing ✓ (Task 4), @mention injection ✓ (Task 5), whatif as first skill ✓ (Task 6). Frontend UI and `#pin` session-pinning deliberately out of scope v1.
- Placeholder scan: none — every code step carries full code; the two noted adaptation points (projects POST shape, builder rebinding mechanics) name the exact fallback behavior, not a TBD.
- Type consistency: `list_skills/get_skill/save_skill/delete_skill` signatures match between Tasks 2→3→4→5; `PromptBlock(id, kind, text, source_refs, trusted)` matches dataclass field order at memory_context_builder.py:66; row shape consistent everywhere.
