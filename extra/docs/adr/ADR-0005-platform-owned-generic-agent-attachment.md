# ADR-0005: Platform-owned generic agent attachment

- **Status**: Accepted
- **Date**: 2026-03-12
- **Related plan**: `extra/jplan/agent-attachment-platform-plan.md`

## Context

JuLia needs to support multiple agent backends without giving up control of
state, tools, permissions, confirmation boundaries, audit records, or
persistence.

The repository already has partial lifecycle and CRUD surfaces, but the
attachment model is not yet frozen:

- `dev/backend/services/agent_service.py` still hardcodes adapter creation.
- `agents/implementations/opencode/adapter.py` is a fallback stub rather than
  an independent adapter.
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx` hardcodes
  adapter choices and does not consume backend adapter metadata.
- `dev/backend/routers/agent.py` and `dev/backend/services/contracts.py` do not
  expose a true agent update surface.
- `dev/backend/routers/tools.py` exposes only part of the normal-client tool
  CRUD surface.

Phase 0 exists to freeze ownership and scope before Phase 1-7 runtime, API, and
UI work changes those surfaces.

## Decision

### Platform authority

- JuLia is the platform and authority owner for state, storage, tools,
  permissions, confirmations, and auditability.
- External agents are drivers, not authorities.
- "Any agent can attach" means any agent that implements a JuLia adapter or
  connector contract. Arbitrary unmanaged binaries are out of scope.

### CRUD authority

- All agent, tool, saved-view, and vision create, update, and delete flows must
  pass through JuLia-owned APIs, services, or tools.
- User-driven and agent-driven CRUD share the same permission, persistence, and
  audit boundaries.
- Tool execution remains JuLia-controlled even when reasoning comes from an
  external adapter.

### Attachment contract

- Adapter choice is data-driven and resolved from JuLia-owned registry or
  manifest data, not hardcoded `if/else` branches in backend services.
- Agent definitions must treat adapter identity and adapter reference data as
  first-class contract fields.
- The canonical attachment contract must support adapter id, adapter
  reference/profile, settings reference, capability envelope, metadata, and
  health or status metadata.
- OpenCode, ReAct, and future adapters must conform to the same runtime
  contract.

### Settings and UI ownership

- Adapter settings are stored as JuLia-owned data and referenced by profile or
  settings refs, not buried in hardcoded Python branches.
- Secret-bearing settings are stored by reference and must not be returned raw
  to the browser.
- The backend publishes adapter manifest and schema metadata.
- The UI renders adapter selection, settings forms, health, and feature support
  from backend metadata instead of hardcoded dropdowns.

### Change control

- These decisions are frozen for the generic attachment program.
- Later phases may refine the contract, but may not change the authority model
  without a new ADR.

## Baseline scope

Phase 0 baselines the current attachment-related surfaces before implementation
changes:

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

## Recorded blockers

The current repository baseline must treat these as explicit blockers for later
phases:

- Adapter creation is hardcoded in `dev/backend/services/agent_service.py`.
- `opencode` is still a fallback stub, not a full independent adapter.
- The agent UI exposes static adapter options and weak settings support.
- Agent CRUD lacks a true update surface.
- Tool CRUD is only partially available to normal API clients.

## Consequences

### Positive

- Later phases can build a registry, manifest, and settings model against one
  clear authority boundary.
- Frontend and backend work no longer need to guess who owns adapter selection,
  settings, or tool execution.
- JuLia can support multiple adapters without weakening permissions or
  auditability.

### Trade-offs

- Existing hardcoded or fallback behavior must be treated as transitional until
  later phases replace it.
- The UI and API cannot truthfully claim arbitrary plug-and-play support until
  manifest, registry, and connector work lands.
- Follow-on phases must unify service-layer CRUD and adapter metadata
  publication before generic attachment is complete.
