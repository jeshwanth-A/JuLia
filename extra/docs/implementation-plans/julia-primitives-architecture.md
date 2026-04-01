# JuLia Primitives Architecture — Implementation Plan

> **Goal**: Complete JuLia's core ontology — Agent, Tool, Vision, Item, File — with per-project scoping, full CRUD surfaces, attachable pattern, and Item→Vision promotion.

---

## Background

JuLia has five primitives:

| Primitive | Role | Storage |
|-----------|------|---------|
| **File** | Raw disk-backed object | Disk path + `FileRecord` metadata |
| **Vision** | Meaningful, durable data artifact (PDF, 3D model, image, dataset) | Per-project vision store |
| **Tool** | Executable capability (single file or package) | Per-project tool registry |
| **Item** | Ephemeral runtime object (response, plan draft, sub-result) | Session memory only; promotable to Vision |
| **Agent** | Autonomous actor that CRUDs the above | Agent registry + instances |

### Core Rules
1. An Agent can CRUD any of: Agent, Tool, Vision
2. Item is a temporary Vision (not shown in Visions panel, promotable)
3. Agent/Tool/Vision are attachable during task execution
4. JuLia provides architecture; user controls agent scope via `CapabilityEnvelope`
5. Every project maintains its own Visions and Tools

---

## Phase 1 — Contracts & Item Model (Foundation)
**Scope**: System-level contracts only, no API/UI changes. Zero external dependencies.

### Files Changed

#### [MODIFY] `system/contracts.py`
- Add `ItemRecord` dataclass — slim ephemeral vision contract:
  ```python
  @dataclass
  class ItemRecord:
      item_id: str
      kind: str           # "response", "plan_draft", "sub_result", "clarification"
      content: str
      title: str = ""
      media_type: str = ""
      data_ref: str = ""
      tags: List[str] = field(default_factory=list)
      related_vision_ids: List[str] = field(default_factory=list)
      related_tool_ids: List[str] = field(default_factory=list)
      session_id: str = ""
      promoted_to_vision_id: Optional[str] = None
      created_at: str = field(default_factory=_utc_now)
      provenance: ProvenanceMetadata = ...
  ```
- Add `"item_record"` to `RUNTIME_SCHEMA_NAMES_V1`
- Add `"item"` to `RUNTIME_CONTRACT_VOCABULARY_V1`
- Add `project_id: Optional[str] = None` field to `VisionRecord`
- Add `project_id: Optional[str] = None` field to `FileRecord`

#### [MODIFY] `system/storage/context_store.py`
- Add `create_item()`, `get_item()`, `list_items()`, `update_item()`, `delete_item()` methods
- Add `promote_item_to_vision()` — creates `VisionRecord` from `ItemRecord`, sets `promoted_to_vision_id`
- Items stored in session-scoped directory, not vision store

#### [NEW] `dev/tests/test_item_contracts.py`
- Test `ItemRecord` serialization, schema name, vocabulary entry
- Test `create_item` / `promote_item_to_vision` roundtrip
- Test `ItemRecord` does not appear in `list_visions()`

### Verification
```bash
python -m pytest dev/tests/test_item_contracts.py -v
python -m pytest dev/tests/test_phase1_contracts.py -v  # regression
```

---

## Phase 2 — Per-Project Scoping
**Scope**: Storage isolation for Visions and Tools per project.

### Files Changed

#### [MODIFY] `system/contracts.py`
- Update `DEFAULT_STORAGE_OWNERSHIP` to support `{project_id}` template paths

#### [MODIFY] `system/storage/context_store.py`
- Accept `project_id` in constructor or per-method filter
- Vision CRUD scoped to project directory
- `project_id=None` uses global profile store (backward compat)

#### [MODIFY] `tools/runtime/tool_persistence.py`
- Add `project_id` scope to persisted dynamic tool directories

#### [MODIFY] `tools/runtime/tool_manager.py`
- Accept `project_id` context for dynamic tool load/save
- `list_tools()` filtered by project scope when project_id is set

#### [NEW] `dev/tests/test_project_scoping.py`
- Two projects with isolated vision stores
- Two projects with isolated dynamic tool registries
- Global builtin tools visible in all projects
- Backward compat when project_id is None

### Verification
```bash
python -m pytest dev/tests/test_project_scoping.py -v
python -m pytest dev/tests/test_dynamic_tools.py -v  # regression
```

---

## Phase 3 — Agent CRUD Tools + Tool CRUD Completion
**Scope**: Agent-callable tools for managing agents, tools, visions, and items.

### Files Changed

#### [MODIFY] `tools/runtime/tool_manager.py`
Register new builtin tools in `register_builtin_tools()`:

| Tool Name | Action | Capability Gate |
|-----------|--------|-----------------|
| `spawn_agent` | Register a child agent | `can_register_tools` |
| `list_agents` | List registered agents | none |
| `disable_agent` | Disable an agent | `can_register_tools` |
| `delete_agent` | Unregister an agent | `can_register_tools` |
| `delete_tool` | Remove a dynamic tool | `can_register_tools` |
| `update_tool` | Update dynamic tool params | `can_register_tools` |
| `list_visions` | List project visions | none |
| `get_vision` | Get vision metadata | none |
| `update_vision` | Update vision metadata | `can_manage_visions` |
| `delete_vision` | Delete a vision | `can_manage_visions` |
| `promote_item` | Promote Item to Vision | `can_manage_visions` |

#### [MODIFY] `agents/runtime/agent_manager.py`
- Add `delete_agent()` method

#### [NEW] `dev/tests/test_agent_crud_tools.py`
- `spawn_agent` respects capability inheritance
- `delete_agent` cannot delete last enabled agent
- `delete_tool` cannot delete builtins
- `promote_item` creates correct `VisionRecord`

### Verification
```bash
python -m pytest dev/tests/test_agent_crud_tools.py -v
python -m pytest dev/tests/test_agents_runtime_phase4.py -v  # regression
python -m pytest dev/tests/test_builtin_tools_regression.py -v  # regression
```

---

## Phase 4 — API Layer (Vision CRUD + Item Endpoints)
**Scope**: REST endpoints for Visions and Items.

### Files Changed

#### [NEW] `dev/backend/routers/visions.py`
- `GET /api/visions?project_id=...`
- `GET /api/visions/{vision_id}`
- `PATCH /api/visions/{vision_id}`
- `DELETE /api/visions/{vision_id}`
- `POST /api/visions/promote`

#### [NEW] `dev/backend/routers/items.py`
- `GET /api/items?session_id=...`
- `POST /api/items`
- `DELETE /api/items/{item_id}`

#### [MODIFY] `dev/backend/routers/tools.py`
- Add `DELETE /api/tools/{tool_id}`
- Add `project_id` query param to `GET`

#### [MODIFY] `dev/backend/routers/agent.py`
- Add `DELETE /api/agent/{agent_id}`

#### Service contracts + container DI wiring

#### [NEW] `dev/tests/test_api_visions_items.py`

### Verification
```bash
python -m pytest dev/tests/test_api_visions_items.py -v
python -m pytest dev/tests/test_api_smoke.py -v  # regression
```

---

## Phase 5 — Frontend: Agent & Scope Management UI
**Scope**: UI panels for agent management and capability toggles.

### Files Changed

#### [NEW] `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- Agent list with enable/disable/switch/delete
- "Spawn Agent" modal
- Capability scope toggles per agent

#### [MODIFY] `dev/frontend/src/components/workspace/Sidebar.tsx`
- Add Agents section

#### [MODIFY] `dev/frontend/src/components/workspace/QueryBar.tsx`
- `@agent`, `@tool`, `@vision` reference attachments

#### [NEW] `dev/frontend/src/hooks/useAgents.ts`
#### [NEW] `dev/frontend/src/hooks/useVisions.ts`

### Verification (Manual)
1. `npm run dev` from `dev/frontend/`
2. Sidebar → Agents section visible
3. "Spawn Agent" → new agent in list
4. Toggle capability → persists on refresh
5. QueryBar `@agent` → autocomplete works
6. QueryBar `@vision` → autocomplete works
7. Existing Visions panel still works

---


