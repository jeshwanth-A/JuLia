# JuLia architecture contract (prod1 + Phase 6/7)

This document defines the production filesystem/runtime contract for JuLia after
the generic agent attachment cutover and the adapter/connector convergence pass.

## Canonical runtime roots

- `system/`: policy and execution authority (kernel, registries, storage, settings, packages).
- `tools/`, `agents/`, `views/`: runtime extensions managed by `system`.
- `dev/`: executable surfaces (`backend`, `frontend`, `engine`, `scripts`, `tests`, `deploy`).
- `user/`: mutable profile data (`settings`, `sessions`, `visions`, `state`, `logs`, `cache`).
- `extra/`: documentation, plans, demos, archives, and references.

## Canonical package roots

- Installed: `system/packages/installed/`
- Marketplace available: `system/packages/available/`
- Package manifests index: `system/packages/manifests/`

## Canonical user profile roots

- Active profile pointer: `user/active_profile.json`
- Local profile root: `user/profiles/local/`
- Settings: `user/profiles/local/settings/`
- Sessions/context: `user/profiles/local/sessions/`
- Files/durable outputs: `user/profiles/local/files/`
- Visions/media library: `user/profiles/local/visions/`
- Saved views: `user/profiles/local/state/views/`
- Work items: `user/profiles/local/state/artifacts/`
- Runtime state: `user/profiles/local/state/`
- Action logs/cache: `user/profiles/local/logs/actions/`, `user/profiles/local/cache/`

## Runtime vocabulary

- Vision: primary JuLia content/data object.
- Work item: agent-written workspace/chat object that can contain or reference visions, files, tools, actions, clarifications, or results.
- View: workspace presentation/state layer, including layout, camera, panels, overlays, selection, and related frontend state.
- File: path-backed object on disk.
- Tool: executable capability or action surface.
- Response / message: transport/envelope for delivery; the product object is usually a work item.
- Preview: temporary display surface inside a view.
- Legacy `asset` / `artifact` names are compatibility aliases only and are not the preferred JuLia nouns.

## Frozen runtime schema names

- `capability_matrix_v1`
- `confirmation_policy_v1`
- `file_record_v1`
- `work_item_record_v1`
- `vision_record_v1`
- `action_log_v1`
- `saved_view_v1`

Compatibility aliases should stay shallow and temporary when unavoidable.

## Runtime object boundaries

| Object | Durable contract | Canonical storage root | Boundary |
| --- | --- | --- | --- |
| File | `file_record_v1` | `user/profiles/local/files/` | Path-backed disk object with metadata and optional related vision IDs. |
| Vision | `vision_record_v1` | `user/profiles/local/visions/` | Durable media/content object; may reference a source file, but is not itself the file record. |
| Work item | `work_item_record_v1` | `user/profiles/local/state/artifacts/` | Workspace/chat deliverable that references files, visions, tools, and actions by ID. |
| Saved view | `saved_view_v1` | `user/profiles/local/state/views/` | Persistent workspace presentation template; only persistent view state is stored. |
| Action log | `action_log_v1` | `user/profiles/local/logs/actions/` | Inspectable execution record for tool activity, confirmation context, and truth metadata. |
| Tool exposure | `capability_matrix_v1` | API/runtime contract | Capability and UI exposure surface, not a user content object. |

## Migration guarantees

- Runtime defaults resolve only through canonical roots.
- Legacy `workspace_data/` is migrated into `user/profiles/local/` through `migrate_workspace_data_once()`.
- The sentinel file is `user/profiles/local/state/workspace-data-migration-v1.json`.
- Startup may call the migration repeatedly; the sentinel must make this safe and idempotent.
- Unknown legacy entries are preserved under `user/profiles/local/state/legacy/` instead of being silently dropped.
- Invalid or incompatible sentinel payloads are treated as runtime errors rather than being ignored.

## State sync and saved-view rules

- View state is split into persistent state and transient state.
- Persistent state includes camera, visible parts, layout, panels, sidebar, viewport, and render settings.
- Transient state includes selection and temporary interaction flags; it must not be written into saved views.
- Saved views persist the normalized persistent state together with the current settings snapshot and persistence scope.
- Applying a saved view may restore layout/panels/sidebar state, but must not restore stale transient interaction state.

## Output truth contract

Every tool execution that claims success should provide or imply:

1. a durable write or metadata commit,
2. a machine-readable record,
3. a storage reference,
4. an explicit output type,
5. an action-log entry.

The capability matrix exposes this as `output_truth_contract`, and successful tool executions attach `_truth` and `_action_log` metadata for inspection.

## Confirmation boundaries

- Routine local actions can follow the configured tiered cost policy.
- Destructive, external, plugin, network, or policy-gated actions stay behind explicit confirmation boundaries.
- The runtime confirmation contract is exposed as `confirmation_policy_v1`.
- Action logs should capture the confirmation policy schema, policy ID, and approval reason for each recorded tool execution.

## Attachment contract

- Files and visions support both `@` references and drag/drop into the workspace query/context surfaces.
- Tools support `@` references and query-bar attachment references, but remain reference-only for drag/drop.
- Frontend drag/drop flows should preserve section moves, queue uploads, sanitize oversized persisted files, and keep vision wording stable.

## Agent attachment contract

- Adapter registration is data-driven through `agents/runtime/adapter_registry.py`.
- Canonical attached-agent fields live in `agents/contracts.py` and include:
  - `adapter`
  - `adapter_reference`
  - `adapter_ref`
  - `profile`
  - `settings_ref`
  - `status`
  - `health`
- Backend lifecycle and manifest routes live under `/api/agent/*`.
- External runtimes attach through `/api/connectors/external/manifest`,
  `/api/connectors/external/invoke`, and `/ws/connectors/external`.
- Built-in adapter ids are `react` (embedded), `fallback` (honest wrapper over
  `react`), `reference_external` (connector-driven external runtime), and
  `codex` (native external Codex orchestration brain).
- JuLia uses the embedded workspace engine under `dev/engine/` for
  chat/model execution.
- That engine is derived from OpenCode, while internal directory names and
  compatibility wiring remain unchanged in this pass.
- Connector-driven CRUD for agents, tools, views, and visions must remain
  JuLia-controlled, capability-gated, and audit logged; external runtimes do
  not bypass platform ownership.
- External brains discover shared JuLia tool contracts through
  `/api/agent/tools`; that bridge includes file and item CRUD alongside the
  agent, tool, view, and vision surfaces.
- Canonical adapter connection states exposed to the UI/backend are:
  - `connected`
  - `degraded`
  - `disconnected`
  - `misconfigured`
  - `unauthorized`
- Secret-bearing adapter settings stay referenced by `settings_ref` and are not
  returned to the browser as raw values.

## Agent capability flags

`CapabilityEnvelope` currently defines these 11 built-in flags:

- `can_toggle_tools`
- `can_change_settings`
- `can_manage_plugins`
- `can_manage_visions`
- `can_manage_store`
- `can_self_configure`
- `can_register_tools`
- `can_manage_agents`
- `can_manage_files`
- `can_manage_items`
- `can_manage_views`

## Verification

Run the focused attachment and connector convergence coverage:

```bash
cd JuLia
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q dev/tests/test_phase7_convergence.py dev/tests/test_phase6_external_connector.py
python dev/scripts/export_openapi.py
```

Run the full repository gate:

```bash
cd JuLia
python dev/scripts/verify.py
```
