# JuLia Pluggable Agent Integration - Implementation Plan

> **Goal**: Let JuLia stay the workspace/tool platform while different agent backends (React, OpenCode, Codex, Claude-style adapters, future MCP clients) can plug into it safely and predictably.

---

## Plain-language summary

JuLia should be the place that owns:

- project state
- files, visions, views, and tools
- permissions and confirmation rules
- execution truth and action logs

The agent should only decide **what to do next**.

That means:

- JuLia should not depend on one hardcoded agent forever
- outside agents should not directly own JuLia's files/tools/state
- every agent should connect through one clean adapter contract

Recommended model:

- **JuLia owns runtime and tools**
- **Agents plug into JuLia through adapters**
- **JuLia executes tools; agents request tool calls**

This keeps JuLia stable even if the active agent changes.

---

## What is already good in JuLia

JuLia already has most of the platform pieces needed:

- Agent lifecycle routes exist in `dev/backend/routers/agent.py`
- Tool list/update/delete routes exist in `dev/backend/routers/tools.py`
- Vision CRUD routes exist in `dev/backend/routers/visions.py`
- Saved-view CRUD routes exist in `dev/backend/routers/runtime_backbone.py`
- Agent/tool/vision CRUD tools already exist in `tools/runtime/tool_manager.py`
- Agent switching exists through `AgentManager` in `agents/runtime/agent_manager.py`

So the main weakness is **not** CRUD. The main weakness is the **agent connection layer**.

---

## What is missing today

Today the code is only partly generic:

1. Adapter creation is still hardcoded in `dev/backend/services/agent_service.py`
2. The current `opencode` adapter still routes to the React fallback in `agents/implementations/opencode/adapter.py`
3. The frontend hardcodes adapter choices in `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
4. There is no backend route that tells the UI which adapters are really available
5. There is no per-adapter settings schema for API key, endpoint, model, transport, or health state
6. There is no universal contract for how every adapter receives context, attachments, tool calls, and streaming events

Because of that, JuLia has agent slots, but it does not yet have a truly pluggable agent system.

---

## Target architecture

### Core idea

Use this model:

```text
User -> JuLia UI/API -> Active Agent Adapter -> Tool Request -> JuLia Tool Manager -> Result -> Agent Adapter -> User
```

### Ownership rules

- JuLia owns state, storage, permissions, action logs, and tool execution
- Adapters own reasoning and provider-specific communication
- External agents never bypass JuLia's capability and confirmation rules
- CRUD on Agent/Tool/View/Vision stays inside JuLia's controlled surfaces

### Design principle

If a new agent can be added without editing a hardcoded `if adapter == ...` block, the architecture is working.

---

## Phase 0 - Quick cleanup

**Scope**: Remove obvious confusion before building new pieces.

### Files changed

#### [MODIFY] `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- Remove unsupported adapter choices such as `pass_through`, or implement them for real
- Show adapter values returned by backend instead of hardcoded options

#### [MODIFY] `agents/implementations/opencode/adapter.py`
- Mark current adapter clearly as fallback/stub until a real OpenCode adapter exists

#### [MODIFY] `dev/backend/services/agent_service.py`
- Return a clear error when an unknown adapter is requested
- Stop implying plug-and-play support that does not exist yet

### Verification

```bash
python -m pytest -q dev/tests/test_agent_crud_tools.py
python -m pytest -q dev/tests/test_api_contracts.py
```

---

## Phase 1 - Freeze the adapter contract

**Scope**: Define exactly what every agent adapter must implement.

### Files changed

#### [NEW] `agents/adapter_contract.py`
- Add a single adapter interface or protocol
- Minimum methods:
  - `respond(query, context)`
  - `run_tool(name, arguments)`
  - `bind_runtime(**kwargs)`
  - `update_config(**kwargs)`
  - `get_budget_snapshot()`
- Recommended additions:
  - `describe_adapter()`
  - `validate_settings(settings)`
  - `healthcheck()`
  - `supports_streaming`
  - `supports_tool_calling`

#### [MODIFY] `agents/contracts.py`
- Keep `AgentDefinition`, but separate agent metadata from adapter metadata
- Add room for `adapter_settings_ref` or `adapter_profile`

#### [MODIFY] `agents/runtime/agent_manager.py`
- Make manager depend on the contract, not on specific adapter classes

### Result

After this phase, JuLia knows what an adapter is.

### Verification

```bash
python -m pytest -q dev/tests/test_agent_adapter_contract.py
```

---

## Phase 2 - Replace hardcoded adapter creation with a registry

**Scope**: Make adapter registration dynamic.

### Files changed

#### [NEW] `agents/runtime/adapter_registry.py`
- Add registry/factory for available adapters
- Support:
  - `register_adapter_type()`
  - `create_adapter()`
  - `list_adapter_types()`
  - `get_adapter_manifest()`

#### [MODIFY] `dev/backend/services/agent_service.py`
- Replace `_create_adapter()` hardcoded branching with registry lookup

#### [MODIFY] `dev/backend/runtime.py`
- Register built-in adapters during startup:
  - `react`
  - `opencode`
  - future `codex`, `anthropic`, `openai`, `mcp_client`, etc.

#### [MODIFY] `agents/__init__.py`
- Export registry pieces if needed

### Result

After this phase, adding a new adapter no longer requires changing backend branching logic.

### Verification

```bash
python -m pytest -q dev/tests/test_agent_adapter_registry.py
```

---

## Phase 3 - Add adapter manifests and settings schemas

**Scope**: Let JuLia describe what each adapter needs.

### Each adapter manifest should describe

- adapter id
- display name
- description
- transport type (`local`, `http`, `websocket`, `sdk`, `mcp`)
- whether tool calling is supported
- whether streaming is supported
- settings schema
- secret requirements
- healthcheck support

### Files changed

#### [NEW] `agents/runtime/adapter_manifest.py`
- Manifest dataclasses/helpers

#### [MODIFY] `dev/backend/routers/agent.py`
- Add routes such as:
  - `GET /api/agent/adapters`
  - `GET /api/agent/adapters/{adapter_id}`
  - `POST /api/agent/adapters/{adapter_id}/validate`

#### [NEW] `dev/backend/services/agent_adapter_service.py`
- Return adapter manifests to UI
- Validate adapter settings payloads

#### [MODIFY] `user/profiles/local/settings/`
- Add storage for adapter settings and secret references
- Keep secrets out of plain agent definitions when possible

### Result

After this phase, the UI can ask the backend: "What adapters exist, and what settings do they need?"

### Verification

```bash
python -m pytest -q dev/tests/test_agent_adapter_api.py
```

---

## Phase 4 - Normalize context, attachments, and tool calling

**Scope**: Every adapter should receive the same JuLia-shaped context.

### Standard adapter input should include

- user query
- project id
- conversation id if relevant
- attached file/vision/tool/agent references
- current capability envelope
- runtime state summary
- saved-view or viewport metadata when enabled

### Standard adapter output should include

- response text
- tool call requests
- observations/results
- clarifications
- test proposals
- custom test requests
- usage/budget metadata

### Files changed

#### [MODIFY] `agents/implementations/react/runtime_agent.py`
- Move JuLia context packaging into reusable helpers instead of keeping it React-only

#### [NEW] `agents/runtime/adapter_context.py`
- Shared payload builder for all adapters

#### [NEW] `agents/runtime/adapter_output.py`
- Shared parser/normalizer for all adapters

#### [MODIFY] `tools/runtime/tool_manager.py`
- Keep tool execution centralized in JuLia
- Ensure all tool results are normalized before returning to adapters

### Result

After this phase, different adapters behave differently in reasoning, but they all speak the same JuLia language.

### Verification

```bash
python -m pytest -q dev/tests/test_agent_context_normalization.py
python -m pytest -q dev/tests/test_agent_output_normalization.py
```

---

## Phase 5 - Build the first real pluggable adapters

**Scope**: Prove the architecture with at least three adapter styles.

### Recommended first adapters

1. **React adapter**
   - Keep as the local reference implementation

2. **Real OpenCode adapter**
   - Replace current fallback-only behavior
   - Connect to the actual engine/API instead of forwarding to React

3. **Generic remote LLM adapter**
   - For provider-backed agents that support tool calling or structured output
   - This becomes the base for Codex-like or Claude-like integrations

### Optional later adapter

4. **External runtime / MCP client adapter**
   - Lets an outside agent runtime drive JuLia through a standard protocol

### Files changed

#### [MODIFY] `agents/implementations/opencode/adapter.py`
- Make it real, not fallback-only

#### [NEW] `agents/implementations/remote_llm/adapter.py`
- Shared remote-provider adapter

#### [NEW] `dev/tests/test_opencode_adapter.py`
#### [NEW] `dev/tests/test_remote_llm_adapter.py`

### Result

After this phase, JuLia is no longer pretending to be pluggable; it is actually pluggable.

---

## Phase 6 - Upgrade the agent management UI

**Scope**: Make the frontend truly dynamic.

### Files changed

#### [MODIFY] `dev/frontend/src/hooks/useAgents.ts`
- Add calls for adapter manifests/settings validation

#### [MODIFY] `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- Replace hardcoded adapter dropdown with backend-driven adapter list
- Add create/edit flow with adapter-specific settings form
- Show adapter health, capability scope, and active status
- Show why an adapter is unavailable when validation fails

#### [NEW] `dev/frontend/src/components/workspace/sidebar/AgentSettingsForm.tsx`
- Render settings from schema instead of hardcoding fields

### Manual verification

1. Open Agents panel
2. See adapters loaded from backend
3. Create one agent for each adapter type
4. Edit adapter settings without changing frontend code
5. Switch active agent and send a query

---

## Phase 7 - Streaming and event unification

**Scope**: Keep websocket/chat behavior consistent no matter which adapter is active.

### Files changed

#### [MODIFY] `dev/backend/main.py`
#### [MODIFY] `dev/backend/routers/agent.py`
#### [MODIFY] `dev/frontend/src/lib/api.ts`

#### [NEW] `agents/runtime/stream_events.py`
- Define a single event schema for:
  - thinking/step started
  - tool requested
  - tool completed
  - clarification requested
  - final response
  - error

### Result

After this phase, the UI does not need special-case code for each adapter's stream format.

---

## Phase 8 - Optional external-agent mode

**Scope**: Allow JuLia to be driven by outside agent runtimes.

This is different from a JuLia-owned adapter.

In this mode:

- Claude Code / OpenCode / Codex-like runtimes remain the main agent loop
- JuLia exposes tools/state through a protocol such as MCP or structured HTTP APIs
- JuLia behaves like a capability server

### Recommendation

Do this **after** Phases 1-7, not before.

If done too early, JuLia will have two half-finished architectures instead of one strong one.

---

## Guardrails to keep

Even after the new adapter system is done, keep these rules:

- Agent/tool/view/vision CRUD stays behind JuLia permissions
- Tool execution happens inside JuLia, not directly inside random adapter code
- Confirmation boundaries stay in JuLia
- Action logs and output truth stay in JuLia
- Child agents never exceed parent capabilities

These rules are the reason JuLia stays trustworthy while the active agent changes.

---

## Success criteria

The plan is complete when all of the following are true:

1. A new adapter can be added without editing hardcoded backend branches
2. The frontend renders adapter choices and settings from backend manifests
3. JuLia can switch between at least three real adapter types
4. CRUD on Agent/Tool/View/Vision works regardless of active adapter
5. Tool execution, confirmation policy, and logging stay centralized in JuLia
6. The websocket/UI stream stays stable while adapters change underneath

---

## Recommended implementation order

Build in this order:

1. Phase 0 - cleanup
2. Phase 1 - adapter contract
3. Phase 2 - adapter registry
4. Phase 3 - adapter manifests/settings
5. Phase 4 - shared context and output normalization
6. Phase 5 - first real adapters
7. Phase 6 - UI upgrade
8. Phase 7 - stream unification
9. Phase 8 - optional external-agent mode

---

## Final recommendation

JuLia is already strong as the workspace, tool, and runtime platform.

The best next move is **not** to rebuild everything around one new agent. The best next move is to make JuLia a stable platform with a clean pluggable adapter layer.

That gives you two wins at once:

- JuLia keeps control of files, visions, views, tools, and permissions
- different agents can be connected later without rewriting the whole product
