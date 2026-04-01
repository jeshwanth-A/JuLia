# JuLia Generic Agent Connection Plan

## Goal

Make JuLia the platform that owns project state, tools, views, visions, and permissions, while allowing different agents to plug in through a clean adapter contract.

After this plan is complete:

- a user can manage agents, tools, views, and visions from JuLia
- an attached agent can request the same CRUD actions through JuLia-owned APIs and tools
- JuLia stays the only owner of execution, storage, and permission checks

## Plain-language model

JuLia is the machine.

The attached agent is the driver.

JuLia should decide:

- what exists
- what is allowed
- what gets executed
- what gets stored

The agent should decide:

- what to do next
- which JuLia action to request
- how to respond to the user

This means JuLia should be the platform, and agent adapters should be connectors.

## Current truth

What already exists:

- agent lifecycle CRUD exists
- tool list, update, and delete exist
- vision CRUD exists
- saved view CRUD exists
- JuLia already owns runtime state, storage, and tool execution

What is still missing:

- adapter creation is still hardcoded
- the current `opencode` path is still a fallback shape, not a real first-class external adapter
- the frontend still hardcodes adapter choices
- there is no backend-discovered adapter manifest and settings schema flow
- human CRUD and agent CRUD are not yet clearly unified behind one control plane

## Success condition

JuLia can add a new adapter type without backend branching edits, the UI discovers adapter types from backend metadata, one real external adapter works end to end, and both users and agents can perform allowed CRUD on agents, tools, views, and visions through JuLia-owned paths.

## Execution order

- `Phase 0` through `Phase 5` are strictly serial.
- `Phase 6` and `Phase 7` may run in parallel, but only after `Phase 5` exit criteria are met.
- `Phase 8` is strictly serial and starts only after both `Phase 6` and `Phase 7` are complete.

## Phase 0 - Truthful baseline cleanup

### Outcome

Remove misleading claims so the repo reflects what JuLia actually supports today.

### Work

- mark the current `opencode` adapter clearly as a stub or fallback until a real adapter exists
- remove or hide unsupported adapter choices from the UI
- return explicit backend errors for unknown adapter types
- document the current ownership rule: JuLia executes tools, adapters request actions

### Main files

- `agents/implementations/opencode/adapter.py`
- `dev/backend/services/agent_service.py`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `extra/docs/julia.md`

### Exit criteria

- the UI no longer implies unsupported plug-and-play support
- unknown adapter types fail clearly
- the docs describe the current state truthfully

## Phase 1 - Freeze the adapter contract

### Outcome

Define one stable contract that every adapter must follow.

### Work

- create one adapter protocol or interface for `bind_runtime`, `respond`, `update_config`, and status or budget access
- separate agent identity and lifecycle metadata from adapter implementation details
- make `AgentManager` depend on the contract instead of concrete adapter assumptions
- define what adapters may request from JuLia and what they may never bypass

### Main files

- `agents/contracts.py`
- `agents/runtime/agent_manager.py`
- new contract types under `agents/`

### Exit criteria

- one adapter contract exists and runtime code depends on it
- adapter-specific assumptions are isolated inside adapter implementations
- the contract is stable enough for the next phase to build against

## Phase 2 - Replace hardcoded adapter creation with a registry

### Outcome

JuLia creates adapters through a registry or factory instead of backend branching.

### Work

- add an adapter registry that can register, create, and describe adapter types
- register built-in adapters during runtime startup
- refactor agent service to create adapters through the registry
- return clean errors for unsupported, unavailable, or misconfigured adapters

### Main files

- new `agents/runtime/adapter_registry.py`
- `dev/backend/runtime.py`
- `dev/backend/services/agent_service.py`

### Exit criteria

- backend no longer relies on hardcoded adapter creation branches
- built-in adapters are registered through the registry
- adding a new adapter type no longer requires editing agent creation branches

## Phase 3 - Unify the control plane for human and agent CRUD

### Outcome

Users and agents use the same JuLia-owned control plane for managing agents, tools, views, and visions.

### Work

- define one service-layer ownership model for agent, tool, view, and vision CRUD
- make agent-initiated CRUD go through the same service layer and permission checks as user-initiated CRUD
- normalize which CRUD actions are allowed directly by users, allowed to agents, or require confirmation
- remove any adapter-specific shortcuts around resource creation, updates, or deletion
- document the rule that adapters may request CRUD, but JuLia performs CRUD

### Main files

- `dev/backend/services/agent_service.py`
- `dev/backend/services/tools_service.py`
- `dev/backend/services/visions_service.py`
- `dev/backend/services/runtime_backbone_service.py`
- `tools/runtime/tool_manager.py`

### Exit criteria

- user CRUD and agent CRUD pass through the same service-layer authority
- permissions and confirmation rules are enforced in one place
- CRUD ownership is documented and stable before adapter settings work begins

## Phase 4 - Add adapter manifests and settings schemas

### Outcome

The backend can describe supported adapters and their settings to the UI in a uniform way.

### Work

- define adapter manifest objects with id, label, description, transport, capability hints, and health support
- define adapter settings schemas and validation flow
- add backend routes to list adapter types and fetch adapter details
- store adapter settings separately from plain agent lifecycle metadata
- keep secrets out of plain agent metadata wherever possible

### Main files

- new `agents/runtime/adapter_manifest.py`
- `dev/backend/routers/agent.py`
- new backend metadata or validation service
- settings storage under `user/`

### Exit criteria

- backend can list supported adapters and their manifests
- backend can validate adapter settings payloads
- adapter settings storage is separate from normal agent lifecycle data

## Phase 5 - Normalize turn input, output, and execution boundaries

### Outcome

Every adapter receives the same JuLia-shaped request and returns the same JuLia-shaped result, while JuLia remains the only executor.

### Work

- define one normalized adapter input payload with query, project id, conversation id, attachments, capability envelope, and runtime summary
- define one normalized adapter output payload with response, tool requests, usage metadata, and structured errors
- normalize how files, visions, agents, and views are attached into a turn
- ensure adapters can request actions but cannot bypass JuLia permissions, persistence, or execution rules
- ensure all tool execution stays inside JuLia runtime only

### Main files

- `agents/runtime/agent_manager.py`
- `agents/implementations/react/runtime_agent.py`
- `tools/runtime/tool_manager.py`
- adapter contract and manifest files

### Exit criteria

- all built-in adapters use the same request and response shape
- tool execution remains JuLia-owned only
- attachment handling follows one shared flow
- the system shape is stable enough for safe parallelization

## Phase 6 - Make the UI adapter-driven

### Outcome

The frontend renders agent choices and settings from backend metadata instead of hardcoded values.

### Work

- replace hardcoded adapter dropdown values with backend-loaded adapter manifests
- add per-adapter settings forms driven by backend schema
- show adapter health, enabled state, capability hints, and validation errors
- let users create and edit agents using only supported adapter types
- expose allowed CRUD actions clearly for agents, tools, views, and visions where relevant

### Main files

- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `dev/frontend/src/hooks/useAgents.ts`
- new frontend settings form components under `dev/frontend/src/components/`

### Exit criteria

- the frontend no longer hardcodes adapter types
- users can create and configure agents from backend-discovered metadata
- validation and health feedback are visible in the UI

## Phase 7 - Implement one real external adapter end to end

### Outcome

Prove the architecture with one real non-fallback external adapter.

### Work

- choose one target first such as OpenCode, Codex, Claude-style HTTP, or an MCP-backed adapter
- implement transport, settings validation, auth handling, healthcheck, and response mapping
- make the adapter consume normalized JuLia input and request JuLia-managed tool calls
- remove fake support claims for that adapter until the real path works end to end

### Main files

- new adapter package under `agents/implementations/`
- adapter registry and manifest files
- backend validation or health service as needed

### Exit criteria

- one external adapter works without routing through a fallback agent
- the adapter can receive context, request JuLia tool usage, and return a valid JuLia-shaped result
- runtime and UI both treat this adapter as first-class

## Phase 8 - Hardening, regression coverage, and rollout docs

### Outcome

Lock the architecture so future adapters can be added safely and predictably.

### Work

- add adapter contract tests
- add registry and manifest API tests
- add regression tests for agent lifecycle CRUD
- add regression tests for tool, view, and vision CRUD through the unified control plane
- add one end-to-end test for the first real external adapter
- document the adapter authoring path for future integrations

### Main files

- `dev/tests/`
- `extra/docs/plugin-development.md`
- `extra/docs/julia.md`
- new adapter authoring doc under `extra/docs/implementation-plans/` if needed

### Exit criteria

- contract, registry, lifecycle, and CRUD regression coverage all pass
- one real external adapter has end-to-end coverage
- adapter authoring documentation is good enough for a second adapter implementation

## Parallelization rules for this plan

- `Phase 0` through `Phase 5` stay serial because they define ownership, contracts, runtime behavior, settings shape, and execution boundaries.
- `Phase 6` and `Phase 7` are the first safe parallel lanes because the backend contracts are frozen by then.
- `Phase 8` waits for both parallel lanes because it hardens the final integrated system.

## Definition of done

- a new adapter type can be added without backend branching edits
- frontend adapter choices come from backend metadata
- frontend settings forms come from backend schema
- agent CRUD still works
- tool CRUD still works
- view CRUD still works
- vision CRUD still works
- agent-requested CRUD flows through JuLia-owned services and permissions
- one real external adapter works end to end
- unsupported adapters fail clearly instead of pretending to work

## Important rule

JuLia should own execution truth.

Agents may decide what to do next.

JuLia should decide what is allowed, what runs, what is stored, and what the user sees as final state.
