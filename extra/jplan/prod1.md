# JuLia Production Cutover Plan (prod1)

Status: Executed (all phases completed)
Owner: JuLia core team
Mode: Production hard cut (no soft/legacy long-tail)

---

## 0) Mission

Take JuLia from refactor-complete on paper to production-complete in code and filesystem.

This plan enforces a single canonical architecture and removes legacy ambiguity.

Canonical top-level runtime structure:

```text
JuLia/
  system/
  views/
  tools/
  agents/
  dev/
  user/
  extra/
  README.md
  .dockerignore
```

---

## 1) Decision Lock (already chosen)

- [x] Hard cut now (no multi-release legacy mode).
- [x] Canonical package root is `system/packages/`.
- [x] Canonical user data root is `user/`.
- [x] Canonical docs/plans/demos live under `extra/`.
- [x] Tool hierarchy is explicit by type (system vs vision).
- [x] Default agent is OpenCode.
- [x] Default view is one protected base view.

If any item above changes, pause and revise this file before execution.

---

## 2) Non-Negotiable Production Invariants

- [x] `system` is the only policy/execution authority.
- [x] `tools`, `agents`, `views` are add-ons, never authority owners.
- [x] No runtime imports from legacy roots (`core`, `apps`, `plugins`, `scripts`, `workspace_data`) after cutover.
- [x] Child-created agent/view/tool never exceeds creator capability envelope.
- [x] Base view reset always works.
- [x] User data migration is idempotent and reversible.
- [x] Startup, health checks, and smoke tests pass from canonical roots only.

---

## 3) Target Deep File Structure (Common Sense Layout)

```text
system/
  kernel/
  registries/
  storage/
  store/
  packages/
    installed/
    available/
    manifests/
  settings/
  contracts/

tools/
  contracts/
  runtime/
  system/
    default/
    installed/
  vision/
    default/
    installed/

agents/
  contracts/
  runtime/
  default/
    opencode/
  installed/

views/
  contracts/
  runtime/
  default/
    base/
  installed/

dev/
  backend/
  frontend/
  engine/
  scripts/
  deploy/
  tests/
  reports/

user/
  active_profile.json
  profiles/
    local/
      settings/
      sessions/
      visions/
      state/
      logs/
      cache/

extra/
  docs/
  plans/
  demos/
  legacy/
  reference/
    opencode-upstream/
```

---

## 4) Execution Strategy

Use one orchestrator lane plus five implementation lanes.

Orchestrator:
- Owns gates, import audit, merge order, final sign-off.

Implementation lanes:
- Lane A: `system`
- Lane B: `tools`
- Lane C: `agents`
- Lane D: `views`
- Lane E: `dev` + final archive moves

No lane marks completion without objective verification output.

---

## 5) Phase P0 - Baseline Snapshot (Required Before Any Delete)

- [x] Capture full tree snapshot (for rollback diff).
- [x] Capture runtime boot commands and expected health endpoints.
- [x] Capture import reference counts for legacy roots:
  - [x] `core`
  - [x] `apps`
  - [x] `plugins`
  - [x] `scripts`
  - [x] `workspace_data`
- [x] Backup user/runtime data (`workspace_data`) before migration.

Exit criteria:
- [x] Baseline artifacts stored in `extra/reports/prod1-baseline/`.

---

## 6) Phase P1 - Canonical Root Contracts

- [x] Add architecture contract doc to `extra/docs/julia.md` (if missing/update if stale).
- [x] Add root policy section in README defining allowed roots.
- [x] Define canonical path constants in backend/runtime bootstrap.

Exit criteria:
- [x] One source of truth for runtime roots exists and is referenced by startup code.

---

## 7) Phase P2 - Hard Runtime Cutover (Code Paths)

### P2.1 System and package roots

- [x] Ensure package manager resolves from `system/packages/` only.
- [x] Move or mirror plugin manifests into `system/packages/installed/`.
- [x] Remove direct runtime dependency on top-level `plugins/`.

### P2.2 Dev surfaces

- [x] Ensure startup entrypoints resolve from `dev/backend`, `dev/frontend`, `dev/engine`.
- [x] Move root `requirements.txt` -> `dev/backend/requirements.txt`.
- [x] Move root `opencode.json` -> `dev/engine/opencode.json`.
- [x] Update all docs/scripts/launchers to new paths.

### P2.3 Legacy import eradication

- [x] Replace all `core.*` imports with `system/tools/agents/views` canonical imports.
- [x] Replace all `apps.*` runtime imports with `dev.*` imports.
- [x] Remove compatibility aliases once tests pass.

Exit criteria:
- [x] Legacy import reference count = 0 in runtime code.

---

## 8) Phase P3 - User Data Root Migration

### P3.1 Create user profile model

- [x] Create `user/active_profile.json`.
- [x] Create default profile root: `user/profiles/local/`.

### P3.2 Migrate data from workspace_data

- [x] Settings -> `user/profiles/local/settings/`.
- [x] Session/context artifacts -> `user/profiles/local/sessions/`.
- [x] Vision files/index -> `user/profiles/local/visions/`.
- [x] Runtime state -> `user/profiles/local/state/`.
- [x] Logs/cache -> `user/profiles/local/logs/`, `user/profiles/local/cache/`.

### P3.3 Path cutover and safety

- [x] Runtime reads canonical `user/` paths only.
- [x] Add one-time migration guard to avoid duplicate migrations.
- [x] Validate idempotency (rerun migration with no corruption).

Exit criteria:
- [x] `workspace_data/` no longer required for runtime.

---

## 9) Phase P4 - Tool Taxonomy Enforcement

- [x] Canonical tool families exist: `tools/system/*` and `tools/vision/*`.
- [x] `default` and `installed` subtrees exist under each family.
- [x] Tool registry includes explicit `tool_family` and `tool_source` fields.
- [x] Marketplace/store install lands tools in correct subtree by type.
- [x] Unknown tool types fail closed.

Exit criteria:
- [x] Every registered tool maps to one valid family and source.

---

## 10) Phase P5 - Agent/View Defaults and Guards

### Agents

- [x] `agents/default/opencode` is canonical default.
- [x] Runtime fallback to safe alternative when OpenCode unavailable.
- [x] Agent registration enforces capability inheritance.

### Views

- [x] `views/default/base` exists and is protected.
- [x] `reset_to_base` tested and guaranteed.
- [x] Custom views only under `views/installed/`.

Exit criteria:
- [x] User can switch agent/view and always recover to safe defaults.

---

## 11) Phase P6 - Root Cleanup and Archive (Hard Delete Window)

Only execute after P2-P5 pass.

- [x] Move `opencode-upstream/` -> `extra/reference/opencode-upstream/` (or delete if explicitly not needed).
- [x] Move remaining docs/plans/demos under `extra/`.
- [x] Move legacy scripts into `dev/scripts/`.
- [x] Remove runtime dependency roots that are no longer canonical:
  - [x] `core/`
  - [x] `apps/`
  - [x] `plugins/`
  - [x] `scripts/` (root)
  - [x] `workspace_data/`
  - [x] `models/` (if replaced by system storage/model packs)
- [x] Keep root only with allowed folders + minimal files.

Exit criteria:
- [x] Root matches canonical contract exactly.

---

## 12) Phase P7 - Production Hardening

- [x] Enforce strict capability checks at all privileged endpoints.
- [x] Verify package signature/trust checks in install path.
- [x] Confirm sandbox limits for script/package execution.
- [x] Add deny-by-default for unknown permissions.
- [x] Validate no secrets in archived `extra/` content.

Exit criteria:
- [x] Security checklist signed in `extra/reports/prod1-security.md`.

---

## 13) Phase P8 - Verification Matrix

### Build/runtime

- [x] Backend boots from `dev/backend`.
- [x] Frontend boots from `dev/frontend`.
- [x] Engine boots from `dev/engine`.

### Behavior

- [x] Tool execute/register works by family and source.
- [x] Agent create/switch/inheritance rules pass.
- [x] View create/switch/reset rules pass.
- [x] Store install/update/remove path works from `system/packages`.
- [x] User profile read/write works from `user/profiles/local`.

### Regression

- [x] Import audit: zero runtime references to legacy roots.
- [x] No broken links in docs/runbooks.
- [x] Startup commands documented and valid.

Exit criteria:
- [x] Publish `extra/reports/prod1-verification.md`.

---

## 14) Phase P9 - Release Readiness and Freeze

- [x] Update README to canonical run commands and paths.
- [x] Update architecture doc in `extra/docs/julia.md` with final tree.
- [x] Tag release candidate.
- [x] Freeze structure changes for one stabilization cycle.

Exit criteria:
- [x] `prod1` marked complete and archived under `extra/plans/`.

---

## 15) Hard Gates

- [x] Gate A: No deletes before baseline snapshot.
- [x] Gate B: No root cleanup before legacy import count is zero.
- [x] Gate C: No `workspace_data` delete before user migration idempotency pass.
- [x] Gate D: No release before verification and security reports exist.

---

## 16) Rollback Plan

- [x] Keep migration backup artifacts under `extra/reports/prod1-baseline/backup/`.
- [x] Keep path-mapping ledger for every moved/deleted root.
- [x] If startup fails after hard cut, restore last known good tree snapshot and replay in smaller batches.

---

## 17) Completion Definition

`prod1` is complete only when all are true:

- [x] Filesystem root equals canonical structure.
- [x] Runtime uses canonical paths only.
- [x] User data served from `user/` profiles.
- [x] Default agent/view behavior is deterministic and recoverable.
- [x] Production verification and security reports are published.

