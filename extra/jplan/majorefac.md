# Major Refactor Plan (System / Views / Tools / Agents / Dev)

## Goal

Refactor JuLia into 5 clear blocks with strict ownership:

1. `system` (kernel + store + visions + policy + storage)
2. `views` (base view + user views + reset)
3. `tools` (definitions + runtime execution)
4. `agents` (definitions + runtimes + registration)
5. `dev` (frontend/backend/engine/deploy)

## Timebox Rule

- Each phase is split into ~30 minute slices.
- Do not start a phase unless previous dependency checkboxes are done.

## Execution Order (Current Run)

Because Phase 1 is already in progress, use this order for this refactor run:

1. Phase 1 (contracts freeze)
2. Phases 2, 3, 4, 5 in parallel
3. Phase 6 integration
4. Phase 7 naming cleanup
5. Phase 8 verification
6. Phase 0 deferred cleanup/archive pass (final root cleanup)

## Target Folder Shape (End State)

```text
JuLia/
  system/
  views/
  tools/
  agents/
  dev/
  extra/
```

`extra/` is the non-runtime archive bucket and should contain:

- `extra/docs/`
- `extra/plans/`
- `extra/demos/`
- optional legacy/reference folders

## Phase 0 (Deferred) - Final Root Cleanup + Archive

This phase is intentionally deferred for this run.
Do not block Phase 1-8 work on Phase 0 tasks.

### 0.1 Consolidate `extra/` after migration stabilizes

- [x] Ensure `extra/` root folder exists.
- [x] Create standardized archive folders:
  - `extra/docs/`
  - `extra/plans/`
  - `extra/demos/`
- [x] Move non-runtime materials into `extra/` only after Phase 8 verify passes.
  - `Demos/` -> `extra/demos/`
  - `docs/` -> `extra/docs/` (or keep docs in root if team decides docs are active runtime docs)
  - planning artifacts -> `extra/plans/`
- [x] Keep one active execution plan file discoverable:
  - `plans/majorefac.md` during migration
  - then move to `extra/plans/majorefac.md` after Phase 8

### 0.2 Safety checkpoint

- [x] Run import smoke checks after deferred moves.
- [x] Confirm no runtime references to archived files before deleting old paths.

### 0.3 Final root cleanliness policy

- [x] Final target root focuses on architecture blocks: `system`, `views`, `tools`, `agents`, `dev`, `extra`.
- [x] Move QA/test assets under `dev/` (for example `dev/tests` and `dev/reports`) unless explicitly required at root.
- [x] Remove generated cache folders from repo roots (`.pytest_cache`, `__pycache__`, build caches).
- [x] Keep only minimal root bootstrap files if still required during migration (`README`, entrypoint stubs, env metadata).

---

## Phase 1 - Contracts Freeze (must finish before deep moves)

### 1.1 System contracts

- [x] Define `SystemDefinition` (capabilities, policy, storage ownership).
- [x] Define `CapabilityEnvelope` and inheritance constraints.
- [x] Define provenance metadata (`created_by`, `parent_id`, `source`, `version`).

### 1.2 Tool contracts

- [x] Freeze `ToolDefinition` as canonical contract.
- [x] Confirm schema + execution metadata shape is stable.

### 1.3 Agent contracts

- [x] Add `AgentDefinition` contract.
- [x] Add `AgentInstance` runtime shape.
- [x] Specify rule: child agent cannot exceed creator permissions.

### 1.4 View contracts

- [x] Add `ViewDefinition` contract.
- [x] Add `BaseViewTemplate` contract.
- [x] Define reset guarantees (`reset_view`, `reset_to_base`).

---

## Phase 2 - Hard Move: System Block

### 2.1 Move core kernel/system modules

- [x] Move plugin manager/manifest/loader into `system/packages/`.
- [x] Move registries into `system/registries/`.
- [x] Move settings into `system/settings/`.
- [x] Move storage modules (`context_store`, project/test stores) into `system/storage/`.
- [x] Move sandbox/cost/event infrastructure into `system/kernel/`.

### 2.2 Store and visions are first-class in system

- [x] Place store client/catalog/install logic under `system/store/`.
- [x] Keep visions persistence under `system/storage/visions` ownership.
- [x] Confirm vision metadata + files still persist correctly.

---

## Phase 3 - Hard Move: Tools Block

### 3.1 Move tool runtime

- [x] Move tool manager/persistence/schema logic to `tools/runtime/`.
- [x] Move tool contracts to `tools/contracts/`.
- [x] Move vision tool helpers to `tools/vision/`.

### 3.2 Wire tool registration through system

- [x] Ensure all tool registration routes through `system` registries.
- [x] Keep dynamic tool persistence behavior unchanged.

---

## Phase 4 - Hard Move: Agents Block

### 4.1 Move agent runtimes

- [x] Move React agent implementation into `agents/implementations/react/`.
- [x] Add OpenCode default adapter in `agents/implementations/opencode/`.
- [x] Add `agents/runtime/agent_manager.py`.

### 4.2 Add agent lifecycle APIs

- [x] Add `register_agent` path/tool.
- [x] Add `enable/disable/switch` agent lifecycle operations.
- [x] Enforce capability inheritance.

### 4.3 Default agent policy

- [x] Default = OpenCode.
- [x] Fallback = React agent.

---

## Phase 5 - Hard Move: Views Block

### 5.1 Move and formalize view runtime

- [x] Move view manager into `views/runtime/`.
- [x] Add `views/runtime/view_registry.py`.
- [x] Add `views/templates/base/` as protected base view.

### 5.2 View APIs

- [x] Add `register_view`, `set_active_view`, `reset_view`, `reset_to_base`.
- [x] Ensure users and agents can customize views within permissions.

---

## Phase 6 - Hard Move: Dev Block

### 6.1 Deploy surface re-org

- [x] Move `apps/web` -> `dev/frontend`.
- [x] Move `apps/api` -> `dev/backend`.
- [x] Move `apps/opencode` -> `dev/engine`.
- [x] Move deploy scripts to `dev/deploy/`.

### 6.2 Compatibility pass

- [x] Update imports, path aliases, scripts, and docs.
- [x] Regenerate API contracts.

---

## Phase 7 - Naming Cleanup (`plugin` -> `package`)

- [x] Keep temporary backward-compatible aliases for one transition cycle.
- [x] Update UI labels to `Packages`.
- [x] Keep API compatibility where needed, mark as deprecated.

---

## Phase 8 - Verification + Exit Criteria

### 8.1 Runtime verification

- [x] API starts and health checks pass.
- [x] Web app starts and connects.
- [x] OpenCode engine integration healthy.

### 8.2 Behavior verification

- [x] Tool execution works (builtin + dynamic + installed).
- [x] Agent switch works (OpenCode default, React fallback).
- [x] Agent can create agent only within inherited capability envelope.
- [x] View reset invariants hold.
- [x] Visions persistence intact.
- [x] Store installation path intact.

### 8.3 Cleanup

- [x] Remove dead compatibility shims not needed after migration.
- [x] Update README and architecture docs to new structure.

---

## Parallel Execution Matrix (for Codex xhigh)

Use 5 parallel lanes after Phase 1 completes.

### Lane A (System)

- [x] Execute Phase 2
- [x] Prep package naming bridge for Phase 7

### Lane B (Tools)

- [x] Execute Phase 3
- [x] Join Phase 8 tool verification

### Lane C (Agents)

- [x] Execute Phase 4
- [x] Join Phase 8 agent verification

### Lane D (Views)

- [x] Execute Phase 5
- [x] Join Phase 8 view verification

### Lane E (Dev Surfaces)

- [x] Execute Phase 6
- [x] Own scripts/contracts/docs updates

---

## Dependency Gates (must enforce)

- [x] Gate G1: Phase 1 complete before Lanes A-D deep edits.
- [x] Gate G2: System move (Phase 2) merged before final integration in Phases 3-5.
- [x] Gate G3: Dev move (Phase 6) only after runtime import map stabilized.
- [x] Gate G4: Full verify (Phase 8) before deleting compatibility shims.
- [x] Gate G0: Execute deferred Phase 0 cleanup only after Gate G4 is complete.
