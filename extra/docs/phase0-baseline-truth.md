# Phase 0 — Baseline Authoritative Surfaces

Status: Frozen
Date: 2026-03-14

This document names the canonical implementation surfaces in JuLia as of Phase 0.
Any future work must build on these surfaces, not replace them.

---

## 1. Agents and Adapters

### Contracts

- **`agents/contracts.py`** — `AgentDefinition`, `AgentAdapterManifest`, `AgentAdapterReference`, `AgentInstance`, `enforce_child_capability_inheritance`
- **`agents/adapter_contract.py`** — adapter lifecycle and protocol contract

### Runtime

- **`agents/runtime/agent_manager.py`** (61KB) — agent lifecycle, session management, tool dispatch, brain switching, budget tracking
- **`agents/runtime/adapter_registry.py`** — adapter type registration, manifest collection, health probing
- **`agents/runtime/attachment_store.py`** — per-turn attachment management

### Implementations

| Adapter | Directory | Mode |
|---|---|---|
| React (native) | `agents/implementations/react/` | embedded |
| External | `agents/implementations/external/` | external |
| OpenCode | `agents/implementations/opencode/` | external |
| Fallback | `agents/implementations/fallback/` | fallback |

### Backend API

- **`dev/backend/routers/agent.py`** — `/api/agent/*` (register, update, enable, disable, delete, switch, lifecycle, query, budget)
- **`dev/backend/services/agent_service.py`** — service layer bridging routers to runtime

---

## 2. Governed Resource Types

All governed resources are defined in **`system/contracts.py`** via `PHASE1_CRUD_MATRIX_V1` and individual record dataclasses.

| Resource | Record | CRUD Authority | User API Prefix | Agent Tools |
|---|---|---|---|---|
| agents | `AgentDefinition` | JuLia runtime | `/api/agent/*` | `spawn_agent`, `list_agents`, `disable_agent`, `delete_agent` |
| tools | (dynamic) | JuLia tool manager | `/api/tools` | `register_tool`, `update_tool`, `delete_tool`, `toggle_tool` |
| files | `FileRecord` | JuLia runtime backbone | `/api/runtime/files` | `list_files`, `register_file`, `update_file`, `delete_file` |
| visions | `VisionRecord` | JuLia context store | `/api/visions` | `list_visions`, `get_vision`, `create_vision`, `update_vision`, `promote_item` |
| items | `ItemRecord` | JuLia context store | `/api/items` | `list_items`, `create_item`, `update_item`, `delete_item`, `promote_item` |
| work items | `WorkItemRecord` | JuLia runtime backbone | via runtime backbone | (internal) |
| saved views | `SavedViewRecord` | JuLia view/runtime backbone | `/api/runtime/views` | `list_saved_views`, `save_view`, `apply_saved_view`, `delete_saved_view` |
| action logs | `ActionLogRecord` | JuLia runtime backbone | via runtime backbone | (read-only inspection) |

### Service Ports (DI contracts)

- **`dev/backend/services/contracts.py`** — `RuntimeBackboneServicePort`, `VisionsServicePort`, `ItemsServicePort`, `ToolsServicePort`, `AgentServicePort`
- Implementations: `runtime_backbone_service.py`, `visions_service.py`, `items_service.py`, `tools_service.py`, `agent_service.py`

---

## 3. Personalization State

### Authoritative Service

- **`dev/backend/services/personalization_service.py`** (73KB) — full personalization engine: profiles, merge, turn injection, learning, corrections, collaboration policy evaluation, convergence reporting

### Contract

- **`dev/backend/services/contracts.py`** → `PersonalizationServicePort` — Protocol defining user profile, project profile, turn injection, proposed updates, learning events, collaboration policy, and convergence report surfaces

### Storage

- User profiles: `user/profiles/local/personalization/user_profile.json`
- Project profiles: `user/profiles/local/projects/{project_id}/personalization/project_profile.json`
- Learning events and corrections: managed by personalization service via persistence layer

### Frontend

- **`dev/frontend/src/app/settings/personalization/page.tsx`** — user-facing preference management
- **`dev/backend/routers/preferences.py`** — API routes for profile read/write

---

## 4. Audit and Action Logs

### Core Infrastructure

- **`system/kernel/audit.py`** — `summarize_for_audit()`, `sanitize_sensitive_data()`, `is_sensitive_field()`, `normalize_adapter_health()`, `resolve_adapter_connection_state()`

### Records

- **`system/contracts.py`** → `ActionLogRecord` — durable action log with tool name, input/output, cost, confirmation, risk, budget snapshot, approval request
- Storage path: `user/profiles/local/projects/{project_id}/logs/actions`

### Health Normalization

- Canonical connection states: `connected`, `degraded`, `disconnected`, `misconfigured`, `unauthorized`, `unknown`
- 20+ raw status aliases mapped to canonical states via `_ADAPTER_CONNECTION_STATE_ALIASES`

### Backend API

- **`dev/backend/services/runtime_backbone_service.py`** — `list_action_logs()`, `get_action_log()`, `approve_action_log()`
- **`dev/backend/routers/runtime_backbone.py`** — API routes

---

## 5. Connector Protocol

### Authoritative Files

- **`dev/backend/routers/connectors.py`** — mounted at `/api/connectors/external`
  - `GET /manifest` — returns connector manifest with protocol ID
  - `POST /invoke` — executes a named operation with payload and user context
- **`dev/backend/services/connector_service.py`** (47KB) — connector implementation, operation dispatch, manifest generation
- **`dev/backend/services/contracts.py`** → `ConnectorServicePort` — `get_manifest()`, `invoke()`
- **WebSocket**: `/ws/connectors/external` — real-time connector communication

---

## 6. Core Authority Model

### Capability Envelope

- **`system/contracts.py`** → `CapabilityEnvelope` — 11 known capability flags + custom extension, with `allows()`, `contains()`, `derive_child()` semantics
- Enforced via `enforce_capability_inheritance()` — child agents cannot exceed creator permissions

### Ownership Rules

- **`system/contracts.py`** → `PHASE1_OWNERSHIP_RULES_V1` — platform authority is JuLia; agents use JuLia-managed tools; secret settings stored by reference

### Storage Ownership

- **`system/contracts.py`** → `DEFAULT_STORAGE_OWNERSHIP` — canonical paths for settings, context, files, visions, views, work items, action logs, dynamic tools, plugin store

### Confirmation Policy

- **`system/contracts.py`** → `ConfirmationPolicyRecord`, `ConfirmationRule` — tiered confirmation with risk levels and destructive-boundary gating

### Provenance

- **`system/contracts.py`** → `ProvenanceMetadata` — `created_by`, `parent_id`, `source`, `version` — attached to all record types

---

## Existing ADRs

| ADR | Title |
|---|---|
| ADR-0001 | FastAPI Backend |
| ADR-0002 | Next.js App Router |
| ADR-0003 | Plugin-First Architecture |
| ADR-0004 | WebSocket Agent Streaming |
| ADR-0005 | Platform-Owned Generic Agent Attachment |
| ADR-0006 | Agent-Brain Platform Authority |
| ADR-0007 | Personalization Ownership and Memory Boundaries |
