# Forge IRB v2 And Resource Contract

> Status: Phase 1 frozen on 2026-04-27.
> Scope: Backend/frontend contract for the new Interactive Response Bar, file resources, tool resources, and runnable-file Programs behavior.
> Non-goal: This is not backend implementation, frontend implementation, visual design, or a first-class `ProgramRecord` migration.
> Inputs: `extra/plans/irb-programs-crud-plan.md`, `GLANCE.md`, current `response_interaction_v1` backend/frontend paths, current `/api/runtime/files` routes, `FilesPanel`, `ToolsTab`, `ProgramsPanel`, and `extra/demos/interactive-response-bar-concepts.html`.
> Phase 30 note: the internal `forge_irb_v2` contract remains, but current user-facing language is response controls. The visible `IRB`/simple-mode toggle and old `ResponseInteractionView.tsx` path are stale historical references, not current UI truth.

---

## 1. Contract Purpose

This document freezes Phase 1 of the IRB/programs CRUD plan.

Later backend and frontend phases must implement the new IRB and resource surfaces against this contract instead of inventing schema names, action meanings, continuation metadata, or resource payload shapes during implementation.

The contract has four jobs:

- replace the visible `response_interaction_v1` surface with a smaller single-agent IRB contract
- define how Forge represents files, tools, and runnable files inside IRB chips/cards
- define the backend API surface the full file manager and runnable-file Programs panel need
- state exactly which old `response_interaction_v1` paths are replaced, temporarily tolerated, or ignored

If a later phase discovers a true blocker, update this contract first and call out the migration impact.

---

## 2. Non-Negotiable Rules

```text
No old taskation language in the new IRB.
No agent type selector inside IRB.
No model picker inside IRB.
No multi-agent controls inside IRB.
No first-class ProgramRecord in this plan.
No user-facing dynamic tool create/edit/delete UI in this plan.
No direct unscoped /api/agent/tool execution from the Programs UI.
No cross-user or wrong-project resource reads.
No compatibility requirement for old persisted response_interaction_v1 canvases.
```

- The active public schema is `forge_irb_v2`.
- The public API field for new payloads is `irb`, not `response_interaction`.
- Backend storage may temporarily reuse an existing persistence field if that avoids a storage migration, but any new object stored there must have `schema: "forge_irb_v2"`.
- New frontend code must render `forge_irb_v2` only. It must not include fallback UI for old `response_interaction_v1` canvases.
- Model selection remains a composer/runtime concern. IRB may preserve `selected_model_token` in continuity metadata, but it must not render model selection controls.
- Programs are runnable files. The Programs panel discovers supported runtime files, opens source through the file manager, and runs through governed project-scoped execution.

---

## 3. Canonical Vocabulary

```ts
type ForgeIrbSchema = "forge_irb_v2";

type ForgeIrbMode =
  | "forge_choose"
  | "user_choose";

type ForgeIrbStatus =
  | "waiting"
  | "filled"
  | "submitted"
  | "continued"
  | "blocked";

type ForgeIrbBlockType =
  | "text"
  | "resource"
  | "choose"
  | "toggle"
  | "configuration"
  | "tool_approval";

type ForgeIrbActionType =
  | "apply_state"
  | "fill_with_recommendations"
  | "submit_and_continue"
  | "continue"
  | "open_resource"
  | "approve_tools"
  | "deny_tools";

type ForgeIrbResourceKind =
  | "file"
  | "tool"
  | "runnable_file";
```

User-facing mode labels:

| Canonical value | UI label | Meaning |
| --- | --- | --- |
| `forge_choose` | `Forge Chooses` | Forge preselects safe recommendations and may continue automatically when policy allows. |
| `user_choose` | `I Choose` | Forge waits for the user to fill, edit, or submit the IRB state. |

Canonical status meanings:

| Status | Meaning |
| --- | --- |
| `waiting` | The IRB needs user input before continuation. This is the normal `user_choose` initial state. |
| `filled` | State has been filled by Forge recommendations or user edits but has not requested continuation yet. |
| `submitted` | State was accepted and a continuation attempt was requested. This may be transient. |
| `continued` | Continuation has started or completed under the submitted state. |
| `blocked` | Continuation is paused by confirmation policy, invalid state, missing resources, or denied scope. |

---

## 4. Top-Level IRB Payload

The canonical object is `ForgeIrbCanvas`.

```ts
interface ForgeIrbCanvas {
  schema: "forge_irb_v2";
  irb_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  work_item_ref?: string | null;

  mode: ForgeIrbMode;
  status: ForgeIrbStatus;
  title: string;
  summary?: string;

  blocks: ForgeIrbBlock[];
  actions: ForgeIrbAction[];
  state: ForgeIrbState;
  recommended_state: ForgeIrbState;
  resources: ForgeIrbResource[];
  continuity: ForgeIrbContinuity;
  governance?: ForgeIrbGovernance | null;
  source: ForgeIrbSource;

  created_at: string;
  updated_at: string;
  metadata?: Record<string, unknown>;
}

interface ForgeIrbEnvelope {
  schema: "forge_irb_envelope_v1";
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  action_id?: string | null;
  irb: ForgeIrbCanvas | null;
  continuation?: ForgeIrbContinuationResult | null;
  error?: ForgeIrbError | null;
}
```

Envelope rules:

- Query and WebSocket response payloads that carry the new IRB must use an `irb` field.
- WebSocket annotations for the new IRB must use `schema: "forge_irb_v2"`.
- `response_interaction` may exist on old records during migration, but new frontend code must not depend on it.
- `irb_id` replaces `canvas_id`.
- `summary` is short operational copy, not model reasoning.
- All timestamps are ISO-8601 UTC strings.

---

## 5. IRB State And Continuity

```ts
interface ForgeIrbState {
  selected_file_refs: string[];
  selected_tool_ids: string[];
  selected_runnable_file_refs: string[];
  selected_program_refs?: string[]; // Deprecated alias accepted only during migration.
  selected_resource_ids: string[];
  selected_model_token?: string | null;
  choices: Record<string, string | string[]>;
  toggles: Record<string, boolean>;
  configuration: Record<string, unknown>;
  tool_approvals: Record<string, "approved" | "denied" | "pending">;
  user_note?: string;
}

interface ForgeIrbContinuity {
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  selected_model_token?: string | null;
  selected_file_refs: string[];
  selected_tool_ids: string[];
  selected_runnable_file_refs: string[];
  action_id?: string | null;
  source_irb_id?: string | null;
  source_turn_id?: string | null;
  source_message_id?: string | null;
  canvas_source?: "turn" | "work_item" | "tool_confirmation" | "resource_panel";
}
```

State rules:

- `state` is what the user/backend has currently selected.
- `recommended_state` is Forge's suggested state and must never silently overwrite user edits except through `fill_with_recommendations`.
- `selected_model_token` is preserved only for continuity. It is not shown as an IRB picker.
- `selected_program_refs` is a migration-only alias. New payloads must use `selected_runnable_file_refs`.
- Every state-changing action must return a full normalized `ForgeIrbCanvas`, not a patch-only response.
- Backend must derive `user_id` from authentication and must validate `project_id` ownership/access before reading or writing continuity state.

---

## 6. Blocks

All blocks share these base fields:

```ts
interface ForgeIrbBlockBase {
  block_id: string;
  block_type: ForgeIrbBlockType;
  label?: string;
  description?: string;
  state_key?: string | null;
  required?: boolean;
  disabled?: boolean;
  metadata?: Record<string, unknown>;
}
```

### 6.1 Text Block

```ts
interface ForgeIrbTextBlock extends ForgeIrbBlockBase {
  block_type: "text";
  text: string;
  tone?: "neutral" | "success" | "warning" | "error";
}
```

Use text blocks for concise operational notes. Do not put long answer content or hidden reasoning inside IRB.

### 6.2 Resource Block

```ts
interface ForgeIrbResourceBlock extends ForgeIrbBlockBase {
  block_type: "resource";
  resource_ids: string[];
  display: "chips" | "cards" | "list";
  allowed_kinds?: ForgeIrbResourceKind[];
  empty_text?: string;
}
```

Resource blocks only reference entries from the top-level `resources` array.

### 6.3 Choose Block

```ts
interface ForgeIrbChooseBlock extends ForgeIrbBlockBase {
  block_type: "choose";
  selection: "single" | "multiple";
  options: Array<{
    option_id: string;
    label: string;
    value: string;
    description?: string;
    disabled?: boolean;
    resource_ids?: string[];
    metadata?: Record<string, unknown>;
  }>;
}
```

### 6.4 Toggle Block

```ts
interface ForgeIrbToggleBlock extends ForgeIrbBlockBase {
  block_type: "toggle";
  default_value: boolean;
  recommendation?: boolean;
}
```

### 6.5 Configuration Block

```ts
interface ForgeIrbConfigurationBlock extends ForgeIrbBlockBase {
  block_type: "configuration";
  fields: ForgeIrbField[];
}

interface ForgeIrbField {
  field_id: string;
  label: string;
  field_type:
    | "string"
    | "multiline"
    | "number"
    | "boolean"
    | "choice"
    | "multi_choice"
    | "path"
    | "file_ref"
    | "tool_ref"
    | "runnable_file_ref";
  value?: unknown;
  recommendation?: unknown;
  required?: boolean;
  placeholder?: string;
  options?: Array<{ option_id: string; label: string; value: unknown }>;
  validation?: Record<string, unknown>;
}
```

### 6.6 Tool Approval Block

```ts
interface ForgeIrbToolApprovalBlock extends ForgeIrbBlockBase {
  block_type: "tool_approval";
  approval_id: string;
  tools: ForgeIrbToolApprovalItem[];
  policy: {
    policy_id: string;
    mode: string;
    reason: string;
  };
  allow_partial_approval: boolean;
}

interface ForgeIrbToolApprovalItem {
  tool_id: string;
  label: string;
  risk: "low" | "medium" | "high" | "destructive";
  reason: string;
  args_preview?: Record<string, unknown>;
  required: boolean;
  status: "pending" | "approved" | "denied";
}
```

Tool approval blocks are the only approval surface for governed IRB continuation in this plan.

---

## 7. Actions

```ts
interface ForgeIrbAction {
  action_id: string;
  action_type: ForgeIrbActionType;
  label: string;
  disabled?: boolean;
  primary?: boolean;
  state_patch?: Partial<ForgeIrbState>;
  resource_id?: string;
  metadata?: Record<string, unknown>;
}

interface ForgeIrbActionRequest {
  irb_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  action_id: string;
  action_type: ForgeIrbActionType;
  state?: Partial<ForgeIrbState>;
  state_patch?: Partial<ForgeIrbState>;
  values?: Record<string, unknown>;
  selection?: Record<string, unknown>;
  resource_id?: string | null;
  approval?: {
    approval_id?: string;
    approved_tool_ids?: string[];
    denied_tool_ids?: string[];
  };
  client_context?: Record<string, unknown>;
}
```

Action semantics:

| Action | Required behavior |
| --- | --- |
| `apply_state` | Merge `state_patch`, `values`, and `selection` into the current IRB state, persist it, return updated IRB, and do not continue the agent turn. |
| `fill_with_recommendations` | Copy recommended values into empty or recommendation-owned fields, mark status `filled`, return updated IRB, and do not continue. User edits win unless explicitly overwritten in the request. |
| `submit_and_continue` | Apply submitted state, mark status `submitted`, attempt continuation for the same project/session/work item, then return status `continued` or `blocked`. |
| `continue` | Continue using existing state. In `forge_choose`, backend may call this automatically when policy allows. In `user_choose`, only explicit user action may call it. |
| `open_resource` | Open a resource in the correct workspace panel. This is normally client-side and non-mutating; if posted to backend, backend may audit and must return the same IRB plus navigation metadata. |
| `approve_tools` | Apply approved tool IDs to the pending approval, resume governed execution if scope is sufficient, and return `continued` or `blocked`. |
| `deny_tools` | Apply denied tool IDs, resume only if the agent has a safe path without them, otherwise return `blocked` with a text explanation. |

Canonical routes:

| Route | Method | Purpose |
| --- | --- | --- |
| `/api/agent/irb/current` | `GET` | Fetch current IRB by `session_id`, optional `turn_id`, `work_item_id`, and `project_id`. |
| `/api/agent/irb/actions` | `POST` | Handle every `ForgeIrbActionRequest` action type and return `ForgeIrbEnvelope`. |

Frontend helper functions may expose `applyIrbState`, `fillIrbRecommendations`, `submitAndContinueIrb`, `continueIrb`, `approveIrbTools`, and `denyIrbTools`, but those helpers must call the canonical action route unless this contract is updated first.

---

## 8. Mode And Status Transitions

| Mode | Initial status | Auto-fill | Auto-continue | User expectations |
| --- | --- | --- | --- | --- |
| `forge_choose` | `filled` or `continued` | Yes | Yes, when confirmation policy allows | The user sees what Forge chose and what continued. If blocked, approval is shown inside IRB. |
| `user_choose` | `waiting` | No, unless user clicks Fill with Forge recommendations | No | The user can fill fields manually, fill recommendations, apply state, or submit and continue. |

Allowed transitions:

| From | Allowed next statuses |
| --- | --- |
| `waiting` | `filled`, `submitted`, `blocked` |
| `filled` | `filled`, `submitted`, `continued`, `blocked` |
| `submitted` | `continued`, `blocked` |
| `continued` | `continued`, `blocked` |
| `blocked` | `filled`, `submitted`, `continued`, `blocked` |

Blocked-state rules:

- Tool permission/cost/destructive confirmation blocks must include a `tool_approval` block.
- Missing resource blocks must include a `text` block and any available `resource` block with status `missing`.
- Project/user scope failures must return an API error and must not reveal the forbidden resource.

---

## 9. Resource Payloads

All IRB resources use this base shape:

```ts
interface ForgeIrbResourceBase {
  resource_id: string;
  kind: ForgeIrbResourceKind;
  project_id: string;
  label: string;
  subtitle?: string;
  description?: string;
  status:
    | "available"
    | "planned"
    | "missing"
    | "blocked"
    | "running"
    | "completed"
    | "failed";
  preview?: string;
  tags?: string[];
  open: ForgeIrbResourceOpenTarget;
  metadata?: Record<string, unknown>;
}

interface ForgeIrbResourceOpenTarget {
  target: "panel" | "route" | "external";
  panel?: "files" | "tools" | "programs";
  route?: string;
  file_id?: string;
  tool_id?: string;
  runnable_file_id?: string;
}
```

### 9.1 File Resource

```ts
interface ForgeIrbFileResource extends ForgeIrbResourceBase {
  kind: "file";
  file: {
    file_id: string;
    title: string;
    location: string;
    media_type: string;
    size_bytes?: number;
    role?: string;
    favorite?: boolean;
    archived?: boolean;
    preview_kind: "text" | "code" | "pdf" | "image" | "binary" | "unknown";
    editable: boolean;
    content_available: boolean;
  };
}
```

File resources open the Files panel and select the file. Text/code content loads through the file content endpoint defined below. PDF/image previews load through the preview endpoint.

### 9.2 Tool Resource

```ts
interface ForgeIrbToolResource extends ForgeIrbResourceBase {
  kind: "tool";
  tool: {
    tool_id: string;
    name: string;
    category?: string;
    enabled: boolean;
    configurable: boolean;
    confirmation_rule?: string;
    risk?: "low" | "medium" | "high" | "destructive";
    user_manageable: "toggle" | "configure" | "details_only";
  };
}
```

Tool resources open the Tools panel details/config surface where supported. Dynamic tool create/edit/delete remains backend/agent-only and is not exposed as IRB UI.

### 9.3 Runnable File Resource

```ts
interface ForgeIrbRunnableFileResource extends ForgeIrbResourceBase {
  kind: "runnable_file";
  runnable_file: {
    runnable_file_id: string;
    file_id: string;
    title: string;
    location: string;
    extension: ".py" | ".js" | ".mjs" | ".cjs" | ".sh" | ".bat" | ".cmd" | ".html" | ".htm";
    runner: "python" | "node" | "shell" | "cmd" | "html";
    governed: true;
    source_editable: boolean;
    run_route: string;
  };
}
```

Runnable-file resources open the Programs panel by default. They must also expose an "open source" affordance that routes to the Files panel for the same `file_id`.

---

## 10. File Manager API Contract

Existing metadata routes stay in scope:

| Route | Required behavior |
| --- | --- |
| `GET /api/runtime/files?project_id=...` | List scoped file records. |
| `POST /api/runtime/files` | Create/upload a runtime file record and file content where provided. |
| `GET /api/runtime/files/{file_id}?project_id=...` | Fetch scoped metadata for one file. |
| `PATCH /api/runtime/files/{file_id}` | Update metadata: path/title/description/notes/tags/role/favorite/archived. |
| `DELETE /api/runtime/files/{file_id}?project_id=...&delete_file=true` | Delete the record and optionally backing content. |
| `POST /api/runtime/files/{file_id}/transfer` | Copy or move a file to another accessible project. |

Phase 2 must add these content and preview routes:

| Route | Method | Required behavior |
| --- | --- | --- |
| `/api/runtime/files/{file_id}/content` | `GET` | Return scoped file metadata plus decoded text/code content when supported. Reject or omit raw binary content. |
| `/api/runtime/files/{file_id}/content` | `PUT` | Replace text/code content only. Reject binary/PDF/image edits with a typed unsupported-media error. |
| `/api/runtime/files/{file_id}/preview` | `GET` | Return safe preview metadata for text/code/PDF/image/binary files without leaking arbitrary filesystem paths. |

Content response:

```ts
interface RuntimeFileContentResponse {
  schema: "runtime_file_content_v1";
  file: RuntimeFileRecord;
  content: string | null;
  encoding: "utf-8" | "base64" | "none";
  editable: boolean;
  truncated: boolean;
  size_bytes: number;
  line_count?: number | null;
  error?: RuntimeResourceError | null;
}
```

Preview response:

```ts
interface RuntimeFilePreviewResponse {
  schema: "runtime_file_preview_v1";
  file: RuntimeFileRecord;
  preview_kind: "text" | "code" | "pdf" | "image" | "binary" | "unknown";
  media_type: string;
  editable: boolean;
  text_excerpt?: string | null;
  image_url?: string | null;
  pdf_page_count?: number | null;
  size_bytes: number;
  warnings: string[];
}
```

File manager rules:

- All file routes must derive `user_id` from auth and validate `project_id`.
- Content edit must preserve metadata unless explicitly patched.
- Text/code edit must update file size, preview, and `updated_at`.
- Unsupported binary edits must return `415` or `400` with a stable error code.
- Preview URLs must be backend-owned routes or safe data handles, not raw local filesystem paths.

---

## 11. Runnable-File Programs Contract

Programs remain runnable files for this plan.

HTML files are included as preview-style runnable files: the run route returns a governed completed response and routes the user back through the Files overview instead of executing terminal code.

Supported extensions:

```ts
type RunnableFileExtension =
  | ".py"
  | ".js"
  | ".mjs"
  | ".cjs"
  | ".sh"
  | ".bat"
  | ".cmd"
  | ".html"
  | ".htm";
```

Phase 2 must add scoped runnable-file routes:

| Route | Method | Required behavior |
| --- | --- | --- |
| `/api/runtime/runnable-files?project_id=...` | `GET` | List supported runnable files from runtime file records in the current project. |
| `/api/runtime/runnable-files/{runnable_file_id}/run` | `POST` | Run the file through governed/scoped execution and return run status/output or blocked approval state. |

List response:

```ts
interface RunnableFilesListResponse {
  schema: "runtime_runnable_files_v1";
  project_id: string;
  count: number;
  runnable_files: RunnableFileRecord[];
}

interface RunnableFileRecord {
  schema: "runtime_runnable_file_v1";
  runnable_file_id: string;
  file_id: string;
  project_id: string;
  title: string;
  location: string;
  extension: RunnableFileExtension;
  runner: "python" | "node" | "shell" | "cmd" | "html";
  media_type: string;
  size_bytes: number;
  updated_at: string;
  source_editable: boolean;
  run_requires_confirmation: boolean;
}
```

Run request:

```ts
interface RunnableFileRunRequest {
  project_id: string;
  args?: string[];
  stdin?: string;
  timeout_seconds?: number;
  working_directory?: string | null;
}
```

Run response:

```ts
interface RunnableFileRunResponse {
  schema: "runtime_runnable_file_run_v1";
  project_id: string;
  runnable_file_id: string;
  file_id: string;
  status: "completed" | "failed" | "blocked" | "running";
  exit_code?: number | null;
  stdout?: string;
  stderr?: string;
  started_at?: string;
  completed_at?: string | null;
  action_log_id?: string | null;
  irb?: ForgeIrbCanvas | null;
  error?: RuntimeResourceError | null;
}
```

Runnable-file rules:

- The Programs panel must not build shell commands in the browser.
- The Programs panel must not call `/api/agent/tool` directly for runs.
- Backend chooses the runner from the file extension and server policy.
- Backend binds execution to authenticated user and selected project.
- Backend runs through the same governed execution and confirmation policy as other runtime tools.
- A blocked run may return an IRB with `status: "blocked"` and a `tool_approval` block.
- No `ProgramRecord`, package record, or marketplace listing is created by listing or running a runnable file.

---

## 12. Tools Surface Contract

Tools remain intentionally narrow in this plan.

In scope:

- list available tools
- show tool details
- toggle enablement where the current backend supports it
- show configuration where the current backend supports it
- represent tool references as IRB resources
- approve or deny pending governed tool use inside IRB

Out of scope:

- user-facing dynamic tool create UI
- user-facing dynamic tool edit UI
- user-facing dynamic tool delete UI
- generated arbitrary UI for tool schemas inside IRB beyond known block types

Tool list routes may continue to use existing tool schema and settings endpoints. If Phase 2 needs extra fields for `ForgeIrbToolResource`, add them to backend tool list responses before frontend work starts.

---

## 13. Old Response-Interaction Replacement Boundary

Current active implementation paths observed during Phase 1:

| Current path | Phase 4/5 treatment |
| --- | --- |
| `system/contracts/response_interaction_v1.py` | Replace with `system/contracts/forge_irb_v2.py` for new turns. Keep old module only until safe cleanup. |
| `system/contracts/response_envelope_v1.py` `response_interaction` field | Add/use canonical `irb` field for new responses. Do not overload `response_interaction` as the frontend contract. |
| `dev/backend/services/agent_service.py` `_build_response_interaction` | Replace with IRB builder that emits `forge_irb_v2` blocks/actions/resources. |
| `dev/backend/services/agent_service.py` `get/apply/continue_response_interaction` | Replace with `get/apply/action/continue` IRB service methods behind `/api/agent/irb/*`. |
| `dev/backend/routers/agent.py` `/response-interaction*` and `/interactions/*` | Legacy routes may be removed, return `410`, or act as temporary internal aliases. New frontend must use `/api/agent/irb/*`. |
| `dev/frontend/src/types/interaction.ts` | Replace with `ForgeIrbCanvas`/resource/action types. |
| `dev/frontend/src/components/workspace/ResponseInteractionView.tsx` | Replace with new IRB component. Do not retain old visible controls. |
| `dev/frontend/src/components/workspace/queryBar/QueryInteractionDock.tsx` | Replace with new composer IRB dock behavior or remove if IRB is rendered elsewhere by Phase 5 design. |
| `MessageRenderer` annotation handling for `response_interaction_v1` | New rendering only recognizes `forge_irb_v2`; old annotations are ignored. |
| Tests asserting `response_interaction_v1` | Update to `forge_irb_v2` behavior in Phase 4/5. Old persisted compatibility tests are deleted or rewritten. |

Compatibility rule:

Old persisted `response_interaction_v1` canvases do not require migration and do not require frontend compatibility rendering. If old records appear after cutover, the frontend may ignore them and the backend may replace them on the next turn.

---

## 14. Error And Scope Contract

```ts
interface RuntimeResourceError {
  code:
    | "not_found"
    | "forbidden"
    | "invalid_project"
    | "unsupported_media_type"
    | "content_too_large"
    | "validation_error"
    | "confirmation_required"
    | "execution_failed";
  message: string;
  recoverable: boolean;
  details?: Record<string, unknown>;
}

interface ForgeIrbError extends RuntimeResourceError {
  irb_id?: string;
  action_id?: string;
}
```

Rules:

- `forbidden` and `invalid_project` errors must not reveal whether a resource exists in another user's/project's scope.
- Frontend copy may show a short message from `message`; detailed internals stay in logs.
- Confirmation-required execution should prefer a blocked IRB with `tool_approval` over a generic error when the user can act.
- Missing/deleted current-project resources can be shown as `missing` resources if the user is authorized to know about the original record.

---

## 15. Phase Gates After This Contract

Phase 2 can build backend resource APIs when:

- `ForgeIrbResource` shape above is treated as stable
- file content and preview route names are accepted
- runnable-file list/run route names are accepted
- Programs no longer depends on browser-built shell commands or direct `/api/agent/tool`

Phase 3 can design the frontend visual system when:

- it uses only the six canonical block types
- it renders `Forge Chooses` and `I Choose` as modes, not agent types
- it includes blocked/governed approval states inside IRB
- it includes file/tool/runnable-file resource chips/cards from this contract

Phase 4 can implement backend IRB runtime when:

- new query/WebSocket payloads expose `irb`
- old response-interaction compatibility is explicitly not required
- governance confirmation can return blocked IRBs
- continuation preserves project/session/work-item/model/file/tool/runnable-file metadata

Phase 5 can implement frontend resource and IRB UI when:

- it reads only `forge_irb_v2`
- it replaces `ResponseInteractionView`
- it routes file opens through the Files panel and file content/preview APIs
- it routes runnable-file execution through `/api/runtime/runnable-files/{id}/run`
- it keeps Tools limited to list/toggle/details/config

Phase 6 can clean up when:

- old `response_interaction_v1` code and tests have no active callers
- generated API types include the new IRB and resource routes
- `GLANCE.md` describes the new IRB/files/tools/programs behavior as implemented, not just contracted
