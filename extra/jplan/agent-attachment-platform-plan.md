# JuLia Generic Agent Attachment Plan

Status: Proposed
Owner: JuLia core team
Mode: Platform-first agent attachment cutover

---

## Mission

Make JuLia the stable platform that owns state, tools, permissions, and auditability,
while allowing multiple agent backends to attach through one canonical contract.

After this cutover:

- A user can create, update, delete, enable, disable, and switch agents from JuLia.
- An attached agent can create and manage agents, tools, views, and visions only through
  JuLia-controlled permission and audit boundaries.
- Adapter choice is data-driven, not hardcoded in service `if/else` branches.
- Agent settings are exposed cleanly in the UI and backend.
- OpenCode, ReAct, and future adapters all use the same runtime contract.

---

## Phase 0 - Decision Lock and Scope Freeze

Purpose:

Freeze the system model before changing runtime code, APIs, or UI.

Decisions to lock:

- JuLia is the platform and authority owner.
- External agents are drivers, not authorities.
- "Any agent can attach" means any agent with a JuLia adapter/connector, not arbitrary
  unmanaged binaries.
- All agent, tool, view, and vision CRUD must flow through JuLia-owned APIs/tools so
  permissions, audit logs, and persistence stay consistent.
- Adapter settings are stored as data and referenced by profile/settings refs, not buried
  in hardcoded Python branches.
- UI must be schema-driven from backend adapter metadata, not from hardcoded dropdowns.

Repository areas to baseline:

- `agents/contracts.py`
- `agents/runtime/agent_manager.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/routers/agent.py`
- `dev/frontend/src/hooks/useAgents.ts`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `tools/runtime/tool_manager.py`
- `dev/backend/routers/tools.py`
- `dev/backend/routers/visions.py`
- `dev/backend/routers/runtime_backbone.py`

Current blockers to explicitly record:

- Adapter creation is hardcoded in `dev/backend/services/agent_service.py`.
- `opencode` is still a fallback stub, not a full independent adapter.
- Agent UI exposes static adapter options and weak settings support.
- Agent CRUD lacks a true update surface.
- Tool CRUD is only partially available to normal API clients.

Exit criteria:

- One written architecture decision record exists for attachment ownership, CRUD authority,
  adapter contract, and settings ownership.
- No implementation work starts until these decisions are frozen.

---

## Phase 1 - Canonical Domain Contract and CRUD Model

Purpose:

Define one stable platform contract for agents and related runtime objects before changing
runtime behavior.

Required outputs:

- Canonical `AgentDefinition` shape finalized around:
  - adapter id
  - adapter reference
  - profile
  - settings ref
  - capability envelope
  - metadata
  - health/status fields
- Canonical adapter manifest shape finalized around:
  - adapter id
  - label
  - mode (`embedded`, `external`, `pass_through`)
  - supported settings schema
  - health schema
  - capability discovery metadata
  - feature flags
- Canonical CRUD matrix finalized for:
  - agents
  - tools
  - saved views
  - visions
- Shared ownership rules defined for user-driven CRUD vs agent-driven CRUD.
- Secret-bearing settings are stored by reference, never returned raw to the browser.

Concrete work:

- Extend `agents/contracts.py` so adapter reference fields become first-class across the
  whole stack.
- Add missing backend contract support for agent update, not just register/delete/switch.
- Normalize tool creation so user/API clients and agents use the same backend authority.
- Normalize saved-view and vision payloads so they fit the same CRUD expectations as agents.
- Add adapter manifest and adapter settings schema endpoints to the backend contract.

Repository targets:

- `agents/contracts.py`
- `dev/backend/services/contracts.py`
- `dev/backend/routers/agent.py`
- `dev/backend/routers/tools.py`
- `dev/backend/routers/runtime_backbone.py`
- `dev/backend/routers/visions.py`

Exit criteria:

- Backend API contract is frozen for agent attachment and CRUD.
- Frontend and runtime work can build against this contract without guessing.

Serial dependency note:

- This phase is strictly serial after Phase 0.
- Do not start UI or adapter implementation work before this contract is stable.

---

## Phase 2 - Adapter Registry and Persistent Attachment Model

Purpose:

Replace hardcoded adapter branching with a generic registry/factory model.

Required outputs:

- One adapter registry that resolves adapter ids to adapter providers.
- One persistent storage model for adapter profiles and settings refs.
- One attach flow for creating runtime instances from stored definitions.

Concrete work:

- Introduce a runtime adapter registry under `agents/runtime/`.
- Replace `_create_adapter()` hardcoding in `dev/backend/services/agent_service.py` with
  registry lookup.
- Make adapter registration explicit at runtime bootstrap.
- Persist adapter reference data so agent definitions survive reloads.
- Separate adapter metadata from live runtime instance state.
- Add adapter health check and capability discovery hooks to the registry contract.

Repository targets:

- `agents/runtime/`
- `dev/backend/runtime.py`
- `dev/backend/services/agent_service.py`
- `system/` storage/settings modules used for persistence

Exit criteria:

- No backend service path hardcodes adapter behavior with direct `if token == ...` logic.
- The active agent is resolved through the registry only.
- Agent definitions can store adapter/profile/settings references durably.

Serial dependency note:

- This phase is strictly serial after Phase 1.
- Do not parallelize adapter-specific work until the registry contract is complete.

---

## Phase 3 - Permission, Audit, and Execution Boundaries

Purpose:

Make attachment safe so any adapter still behaves inside JuLia's rules.

Required outputs:

- Capability envelopes enforced the same way for all adapters.
- User and agent CRUD actions both pass through audit and permission checks.
- Tool execution stays JuLia-controlled even when reasoning comes from an external agent.

Concrete work:

- Enforce the same capability inheritance path for all attached adapters.
- Ensure agent-created agents/tools/views/visions cannot exceed creator permissions.
- Add uniform audit records for agent lifecycle changes and runtime object CRUD.
- Add adapter connection state and failure modes:
  - unavailable
  - degraded
  - misconfigured
  - unauthorized
- Expose safe status information to the UI without leaking secrets.
- Define how external adapters request tool execution through JuLia rather than bypassing it.

Repository targets:

- `agents/runtime/agent_manager.py`
- `tools/runtime/tool_manager.py`
- `dev/backend/services/agent_service.py`
- backend services for tools, views, and visions
- audit/state storage under `system/`

Exit criteria:

- A failed or external adapter cannot bypass JuLia's capability and audit boundaries.
- CRUD actions for agents, tools, views, and visions are policy-checked uniformly.
- The runtime is safe enough for UI and connector work to proceed.

Serial dependency note:

- This phase is strictly serial after Phase 2.
- Parallel lanes begin only after these boundaries are stable.

---

## Phase 4 - Parallel Lane A: Frontend Agent Settings and Lifecycle UX

Purpose:

Give users a real UI for attaching, configuring, and operating agents from stable backend
contracts.

Concrete work:

- Replace hardcoded adapter options in `AgentsPanel.tsx` with backend-driven manifests.
- Add create, edit, delete, enable, disable, switch, and health display flows.
- Add adapter settings forms generated from backend schema metadata.
- Support secret refs and profile selection without exposing raw secrets.
- Show adapter mode, health, feature support, and unsupported-state warnings clearly.
- Split lifecycle actions from configuration editing so updates do not misuse the register API.

Repository targets:

- `dev/frontend/src/hooks/useAgents.ts`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- related frontend API typing and forms

Exit criteria:

- A user can attach and configure supported agents entirely from the UI.
- The UI no longer assumes only `react` and `opencode` exist.
- The UI reads backend schema/health data instead of inventing adapter behavior locally.

Parallelization note:

- This lane may start only after Phase 3 is complete.

---

## Phase 5 - Parallel Lane B: First-Party Adapter Completion

Purpose:

Bring built-in adapters up to the new contract so JuLia has real reference implementations.

Concrete work:

- Make `react` fully conform to the registry contract.
- Replace the current `opencode` fallback stub with one of these explicit outcomes:
  - a real OpenCode adapter, or
  - a clearly named fallback adapter that is not mislabeled as OpenCode
- Add adapter-specific health checks, settings schema, and error reporting.
- Ensure built-in adapters publish manifest metadata for the frontend and backend.
- Add regression coverage for switching between built-in adapters.

Repository targets:

- `agents/implementations/react/`
- `agents/implementations/opencode/`
- runtime bootstrap and tests

Exit criteria:

- Built-in adapters no longer rely on hidden special cases.
- OpenCode naming reflects reality.
- JuLia has at least two honest examples of adapters under the same contract, or one real
  adapter plus one clearly marked fallback.

Parallelization note:

- This lane may run in parallel with Phase 4 and Phase 6 after Phase 3 is complete.

---

## Phase 6 - Parallel Lane C: External Connector Surface

Purpose:

Allow outside agent runtimes to drive JuLia through a stable connector instead of being
embedded directly in JuLia.

Concrete work:

- Define JuLia's external control surface for outside agents.
- Choose one canonical protocol for first implementation, preferably one of:
  - REST + streaming
  - WebSocket session protocol
  - MCP-style tool server bridge
- Expose JuLia-controlled operations for:
  - query/respond
  - tool execution
  - agent lifecycle
  - tool CRUD
  - view CRUD
  - vision CRUD
- Publish machine-readable capability/manifests so external agents can discover what JuLia
  can do.
- Add one reference connector example for an outside runtime.

Repository targets:

- backend routers/services for public connector endpoints
- `dev/engine/` if OpenCode remains an external runtime path
- `extra/docs/` for connector documentation

Exit criteria:

- An outside agent runtime can drive JuLia through a documented and tested connector.
- JuLia remains the authority over tools, state, and permissions.

Parallelization note:

- This lane may run in parallel with Phase 4 and Phase 5 after Phase 3 is complete.

---

## Phase 7 - Convergence, Verification, and Cutover

Purpose:

Merge all lanes into one stable product path and remove misleading transitional behavior.

Concrete work:

- Run full end-to-end tests across:
  - user creates agent
  - user edits agent settings
  - user switches active agent
  - agent CRUDs tools/views/visions within permissions
  - external connector drives JuLia successfully
- Remove dead hardcoded adapter paths and stub labels.
- Align frontend text, backend docs, and README wording with the final architecture.
- Add failure-mode verification for missing settings, broken connector, bad credentials,
  and revoked permissions.
- Freeze final OpenAPI and generated frontend contracts.

Repository targets:

- `dev/tests/`
- backend/frontend contract generation
- `README.md`
- `extra/docs/julia.md`

Exit criteria:

- JuLia can truthfully say it supports generic agent attachment by contract.
- User and agent CRUD paths are real, documented, and verified.
- The repo no longer contains misleading fallback behavior presented as finished support.

---

## Execution Order

Strictly serial phases:

- Phase 0 -> Phase 1 -> Phase 2 -> Phase 3

Parallel-safe phases after contracts and guardrails are frozen:

- Phase 4, Phase 5, and Phase 6 may run together

Final convergence:

- Phase 7 starts only after Phase 4, Phase 5, and Phase 6 all meet exit criteria

---

## Definition of Done

This plan is complete only when all of the following are true:

- Adapter support is registry-based and data-driven.
- Agent settings are durable, schema-driven, and editable.
- User CRUD and agent CRUD share the same JuLia authority model.
- At least one external connector path is documented and verified.
- The UI can manage agents without hardcoded adapter assumptions.
- OpenCode support is either real or clearly labeled as not yet real.
