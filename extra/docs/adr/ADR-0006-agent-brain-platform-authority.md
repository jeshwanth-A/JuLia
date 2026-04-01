# ADR-0006: Agent-brain platform authority and truth boundary

- **Status**: Accepted
- **Date**: 2026-03-14
- **Related plan**: `extra/jplan/agent-brain-platform-plan.md`
- **Related ADR**: `ADR-0005-platform-owned-generic-agent-attachment.md`
- **Phase 0 baseline**: `extra/docs/agent-brain-platform-phase-0-baseline.md`

## Context

JuLia is moving from generic agent attachment cleanup into a stricter multi-brain
platform program. The repository already contains partial registry, lifecycle,
manifest, health, connector, and UI work, but those surfaces are not yet
governed by one frozen architecture decision.

Phase 0 exists to lock the authority model before later phases change adapter
contracts, persistence, permission gates, frontend types, or external-brain
integration.

This freeze is recorded against the current working tree snapshot, not against a
pristine repository. The companion baseline document captures the current code
truth, including places where the new plan had already drifted from the audited
implementation snapshot.

## Decision

### Platform authority

- JuLia is the authority owner for state, persistence, settings, permissions,
  audit, and tool execution.
- External agents are drivers, not authorities.
- All agent-driven CRUD for agents, tools, visions, views, and files must
  execute through JuLia-owned services and tools under `CapabilityEnvelope`
  enforcement.

### Multi-brain architecture

- The program is locked to the Option B architecture: each agent brain
  (`react`, `codex`, `opencode`, future) owns its own orchestration loop.
- `ReactAgent` remains in the platform as the canonical embedded reference
  adapter.
- A future external brain must be first-class and must not be implemented as a
  relabeled pass-through to `ReactAgent`.

### Adapter truthfulness

- Adapter names must match actual behavior.
- The current `OpenCodeFallbackAdapter` is not a native OpenCode brain and must
  not remain the long-term truth surface for an adapter named `opencode`.
- Phase 1 is locked to Option A as the short-term remediation path: remove the
  product-labeled `opencode` fallback surface and, if fallback behavior is still
  needed, keep it only under an honestly named fallback adapter.
- A real OpenCode brain, if delivered, lands later as its own native adapter
  rather than as a wrapper over ReAct.
- The runtime adapter contract must expose whether an adapter is native or
  delegating without requiring code inspection.

### Settings and persistence ownership

- `settings_ref` is not merely descriptive metadata; it must resolve to a real
  settings-store entry.
- Secret-bearing settings must be stored by reference and must not be exposed
  raw through health, manifest, or frontend settings surfaces.
- Agent persistence must converge to one canonical surface. The split between
  `user/profiles/local/state/agents/registry.json` and
  `user/profiles/local/settings/settings.json` is transitional and must be
  removed in later phases.

### Contract publication

- Frontend agent and adapter types are generated from backend contracts, not
  maintained as handwritten source-of-truth types.
- Agent settings UI must render from backend-published manifest and schema
  metadata.
- New adapters must become discoverable to the frontend through backend registry
  metadata rather than frontend hardcoding.

### Tool-use truth

- Inventory, count, and listing questions must use actual JuLia tools and live
  store data.
- Attachment metadata is not authoritative inventory state.
- Guessing counts from context metadata is a bug.

### Change control

- These decisions are frozen for the agent-brain platform program.
- Later phases may refine contracts and implementation details, but they may
  not change platform authority, multi-brain ownership, truthful adapter naming,
  canonical settings resolution, or tool-use truth without a new ADR.

## Baseline scope

Phase 0 baselines the surfaces recorded in
`extra/docs/agent-brain-platform-phase-0-baseline.md`, including:

- `agents/adapter_contract.py`
- `agents/contracts.py`
- `agents/implementations/react/runtime_agent.py`
- `agents/implementations/opencode/adapter.py`
- `agents/runtime/adapter_registry.py`
- `agents/runtime/agent_manager.py`
- `agents/runtime/attachment_store.py`
- `dev/backend/runtime.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/routers/agent.py`
- `tools/runtime/tool_manager.py`
- `system/contracts.py`
- `system/settings/settings_registry.py`
- `dev/frontend/src/hooks/useAgents.ts`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `user/profiles/local/state/agents/registry.json`
- `user/profiles/local/settings/settings.json`

## Recorded blockers

- `settings_ref` is carried through contracts, UI, and adapter validators, but
  no canonical settings-store resolution path is present in the runtime flow.
- Agent persistence is split across `registry.json` and `settings.json`.
- `OpenCodeFallbackAdapter` still delegates `respond()` to `ReactAgent`.
- Frontend agent and adapter types are still handwritten, and current settings
  schema handling is not yet aligned with backend JSON-Schema-like payloads.
- Capability gating still overloads `can_register_tools` for agent CRUD.
- The new plan already drifted from the audited code snapshot in several places;
  later phases must use the baseline document as the authoritative current-state
  reference.

## Consequences

### Positive

- Later phases build against one frozen authority model.
- Documentation now distinguishes plan intent from current repository truth.
- Phase 1+ can remove dishonest or transitional surfaces without reopening the
  platform-authority question.

### Trade-offs

- Some existing docs and tests will need updates to match the frozen decisions.
- The current working tree already contains implementation churn beyond Phase 0;
  this ADR does not retroactively approve every existing runtime change.
- Follow-on phases must reconcile plan language with the recorded baseline
  before claiming exit criteria.

### Rejected alternatives

- Keep the `opencode` product name on a pass-through adapter indefinitely.
- Treat `settings_ref` as an opaque label with no backing-store semantics.
- Let the frontend remain the source of truth for adapter types and settings
  forms.
- Allow the agent to answer inventory questions from context metadata.
