# JuLia / Forge — Definitive Project Context

> This is the single source of truth for any agent, human, or AI model that needs to understand this project.
> It is written so that a model with **zero code access** can answer virtually any question about the product, architecture, behavior, data flow, and current state.
> If you are an AI agent working in this repo, read this file first, then verify against live code.

---

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | `2026-04-21` against the local workspace |
| Repository name | `JuLia` |
| Public product name | `Forge` |
| Production URL | `https://forgefora.com` |
| License | MIT |
| Primary target | Web application + FastAPI API + embedded engine |
| Desktop/TUI | Legacy-only, not the primary product path |
| Branch at audit | `main` |
| HEAD at audit | `b0751b1` (`fix: include typescript in production web image`) |
| Recent live tag | `forge-live-20260415-b0751b1` |
| Working tree | Not clean: `25 modified`, `421 deleted`, `44 untracked` |
| Local change theme | Documentation/demo cleanup under `extra/`, active backend/frontend work |
| Latest verification | `extra/reports/phase6-runtime-spine-verification-latest.md` — 62 tests passed |

---

## How To Read This File

This file separates two kinds of truth:

1. **Stable baseline** — the architecture and product model the repo is built around.
2. **Current local snapshot** — what is literally true in the local workspace right now, including uncommitted changes.

**Rule**: For "what is the system supposed to be?" → use the stable baseline. For "what exists right now?" → use the current local snapshot. If they conflict, say so explicitly.

---

## Part 1: What This Project Actually Is

### The One-Liner

JuLia is the repository and runtime codebase for **Forge**, a governed AI workspace platform with a marketplace, published at `forgefora.com`.

### What That Actually Means (No Code, No Jargon)

Imagine you open a browser and visit forgefora.com. You sign up, pick a permanent "Forge name" (like a gamertag), and enter a workspace. This workspace looks like a cross between a project IDE and ChatGPT: there's a chat area in the middle, a sidebar on the left with your projects and sessions, and panels on the right with your files, tools, views, and a store.

You type a message. Forge doesn't just reply with text — it interprets your intent, optionally plans a multi-step approach, may ask for confirmation before risky actions, selects appropriate tools, executes them under governed rules, persists the results as durable records (files, visions, work items, action logs), and then renders the response with structured continuation controls so you can steer the next step instead of starting from scratch.

That last part is the core product thesis: **Forge preserves work continuity and governed state, not just returns text.** Every interaction builds on the last. Work items track delegation. Task graphs plan multi-step execution. Proposals require confirmation before destructive actions. Everything is auditable.

On top of this, there's a full marketplace economy: seller onboarding, Stripe Connect payouts, package submissions, admin moderation, buyer reviews — the works. Though the marketplace is built, the core focus right now is perfecting the workspace experience.

### The Closest Mental Model

Think of it as:
- **ChatGPT** for the conversational surface
- **+ VS Code** for the project workspace shell
- **+ Asana** for the governed task board
- **+ Shopify App Store** for the package marketplace
- **+ Stripe Dashboard** for the seller economy
- All unified under one runtime that the platform controls

### What It Is Not

- Not a stateless chatbot. Every turn ties back to project/session/task context.
- Not an uncontrolled autonomous agent sandbox. The platform explicitly owns permissions, scope, confirmation, and audit. Agents are adapters, not sovereigns.
- Not primarily a desktop app anymore. Web + API is the primary stack.
- Not a wrapper around ChatGPT. It has its own runtime, kernel, tool system, and persistence layer.

---

## Part 2: Who Uses This And What They Experience

### Personas

#### 1. Workspace User (primary)
Signs in → claims Forge name → enters workspace → connects a model provider (OpenAI or NVIDIA) → opens/creates projects → chats with Forge while using surrounding workspace panels (files, tools, views, task board, store, settings). Can drag-and-drop files and visions into chat. Can reference items with `@`. Can use slash commands for runtime operations.

#### 2. Seller / Creator
Onboards for seller access → connects Stripe → satisfies tax/onboarding requirements → creates package listings → submits for review → tracks analytics, finance, payouts, and notifications.

#### 3. Admin / Operator
Inspects platform health → reviews submissions → handles refunds and disputes → moderates reviews and listings → inspects abuse queues and runs support repair flows.

#### 4. Developer / Platform Engineer
Modifies frontend/backend/runtime code → evolves tools, agents, and packages → runs verification gates → maintains the hosted deploy path.

### The User Journey, Step By Step

1. Land on `forgefora.com` and authenticate (email/password, email OTP, or Google OAuth).
2. Claim a permanent Forge name (globally unique, cannot be changed casually).
3. Pass diagnostics/onboarding flow if needed.
4. Enter the workspace.
5. Connect an LLM provider if none is configured. Currently supported: **OpenAI** and **NVIDIA NIM**. Auth happens through the embedded engine's auth.json, supporting API key, OAuth, and environment-variable sources.
6. Open or create a project. Projects hold state, settings, conversations, budget policy, and workspace continuity.
7. Chat with Forge. The query bar supports natural language, `/` slash commands, `@` file references, and image/file drag-and-drop.
8. View and manage results in the workspace panels: files, programs, project hub, tools, views, task board, store, settings.
9. Use response continuation controls to steer multi-step work instead of re-explaining from scratch.

---

## Part 3: Core Concepts — The Vocabulary That Matters

These terms show up everywhere in the codebase and the product. An external AI model needs to know them to answer questions accurately.

### Forge Name
A permanent, globally unique user-facing identity label. Set during onboarding. This is the name shown across all of Forge.

### Project
The main unit of ongoing work. Holds state, settings, conversations, budget policy, and workspace continuity. All files, visions, work items, and views are scoped to a project.

### Session
The active runtime/chat session within a project. Sessions maintain conversation history, turn continuity, and active work item bindings. They are NOT disposable one-off prompts.

### Turn
A single request→response cycle within a session. Each turn has a lifecycle: `start_turn` → process → `record_observation`s → `finish_turn`. Turns carry intent frames, proposal references, execution scope references, and observation chains.

### Work Item
A tracked unit of work created by Forge during execution. Work items live on the task board and carry delegation timeline, selected model, status, and attached response controls. They are the product's answer to "what is Forge currently working on?"

### Response Interaction
The structured continuation surface attached to a response. Instead of only returning text, Forge attaches controls/state that let the user steer or continue the active task. This is the "canvas continuation" concept — the workspace rehydrates the current work item instead of starting from scratch.

### Response Envelope v1
The canonical response format: `public_text`, `public_steps`, `response_interaction`, and governed state. This is NOT raw chat output — it's a structured package that the frontend consumes.

### File
A durable runtime file record owned by the platform. Has metadata, tags, favorites, archival state, media type, storage mode, project scope, and provenance tracking.

### Vision
A first-class visual/design artifact record. Can be created directly or promoted from items. Has its own CRUD surface and drag-and-drop support.

### View
A saved workspace/view-state concept with reset-safe persistence. This is about how the workspace is arranged or represented (layout, camera, panels, overlays), not just a web page route.

### Tool
A governed executable capability. Tools can inspect, modify, generate, or act — but they run under platform rules around scope, confirmation, persistence, and audit. Tools must satisfy the **output truth contract**: durable write or metadata commit, machine-readable record, storage reference, explicit output type, and action-log entry.

### Package / Plugin
An installable runtime capability distributed through the marketplace/store. "Package" is the canonical name. "Plugin" still exists as a compatibility name. The system has built-in presets: `preset-default`, `preset-power-user`, `preset-beginner`, `preset-cost-saver`, `preset-quality`.

### Action Log
An audit record created when tools execute. Every tool execution that satisfies the output truth contract must produce an action-log entry.

### Proposal
A governed pre-execution plan. Before risky or multi-step work, the system may generate proposals requiring user confirmation. Proposals reference execution scopes that lock down what the agent is allowed to do.

### Capability Envelope
The permission boundary for agents and tools. A hierarchical, inheritable permission model: `can_toggle_tools`, `can_change_settings`, `can_manage_plugins`, `can_manage_visions`, `can_manage_store`, `can_self_configure`, `can_register_tools`, `can_manage_agents`, `can_manage_files`, `can_manage_items`, `can_manage_views`. Child agents cannot exceed parent permissions.

### Confirmation Policy
Risk-tiered rules for tool execution: what's auto-approved, what requires user confirmation, what's blocked. Supports cost-based thresholds (`auto_approve_under_usd`, `ask_user_over_usd`) and category-based rules (destructive, external, network, plugin, etc.).

---

## Part 4: How A Request Actually Flows (The Full Lifecycle)

This is the section that makes or breaks whether a web-only AI can reason about bugs, behavior, and architecture. Here's exactly what happens when a user types a message and hits Enter.

### Step 1: Frontend Capture
The `QueryBar.tsx` component captures the user's text, any attached files/images, slash command prefix, and `@` references. It packages this into a request and sends it to the backend via the FastAPI API or WebSocket at `/ws/agent`.

### Step 2: Backend Receives
The `AgentChatPanel.tsx` → `useAgent.ts` hook communicates with the backend. The `dev/backend/routers/agent.py` router receives the request. The `dev/backend/services/agent_service.py` service handles orchestration. Auth is validated. The request is tied to the current project, session, and any active work item.

### Step 3: Turn Kernel Starts
The `system/kernel/turn_kernel.py` `TurnKernel` creates a `TurnState` record. It loads turn continuity from prior turns (latest turn outcome, latest response interaction, recent observation refs). This is how Forge "remembers" what it was working on.

### Step 4: Turn Orchestrator Processes
The `system/kernel/turn_orchestrator.py` (100KB — the central nervous system of the runtime) orchestrates the full turn lifecycle:
1. **Intent Resolution**: `system/kernel/turn_intent_resolver.py` classifies the user's intent (coding, design, analysis, conversation, inventory query, etc.)
2. **Personalization Injection**: If personalization is configured, `system/kernel/turn_orchestrator.py` and `dev/backend/services/personalization_service.py` inject learned user preferences, collaboration policy, and turn injection payloads.
3. **Proposal/Scope Check**: If the work requires confirmation, `system/kernel/proposal_manager.py` creates a proposal for user approval before execution.
4. **Agent Dispatch**: The request is sent to the active agent adapter via `agents/runtime/agent_manager.py`.

### Step 5: Agent Executes
The agent runtime (`agents/runtime/agent_manager.py`, 66KB) manages adapter lifecycle, brain bridges, and attachment state. The default built-in adapter is the **ReAct agent** (`agents/implementations/react/runtime_agent.py`, ~170KB — the largest single file in the repo).

The ReAct agent:
1. Resolves the active model. Models are identified by `provider/model` tokens (e.g., `openai/gpt-5`, `nvidia/deepseek-ai/deepseek-v3.2`).
2. Resolves API credentials through a cascade: environment variables → `user/profiles/local/state/opencode/auth.json` → settings.json → legacy config.
3. Builds a system prompt incorporating project context, memory, viewport, tool definitions, personalization, and turn continuity.
4. Calls the LLM provider's API (OpenAI-compatible chat completions endpoint).
5. If the LLM returns tool calls, the ReAct loop executes them through `tools/runtime/tool_manager.py` (243KB — the largest module in the repo), records observations, and loops back for more reasoning.
6. If self-correction is enabled and a tool fails, it retries with error context.
7. After all iterations or a final text response, it packages the output as `AgentOutput` with response text, clarifying questions, tags, test proposals, steps, and model used.

### Step 6: Tool Execution
When the ReAct agent calls a tool, the `tools/runtime/tool_manager.py` handles:
1. **Tool Resolution**: Finds the tool by name from the registry (built-in or dynamic).
2. **Confirmation Check**: Checks the confirmation policy. Destructive, external, network, or high-cost operations may require user confirmation.
3. **Sandboxing**: Custom code execution runs in sandboxed environments with configurable timeout, memory limits, and network access.
4. **Execution**: Runs the tool with arguments.
5. **Persistence**: Results are saved as durable records (files, visions, work items, action logs).
6. **Output Truth Contract**: Every successful tool execution must produce: durable write or metadata commit, machine-readable record, storage reference, explicit output type, and action-log entry.

### Step 7: Response Composition
The `system/kernel/presentation_composer.py` and turn orchestrator compose the final response:
1. Package the text response as `public_text`.
2. Package tool execution steps as `public_steps`.
3. Build a `response_interaction` object with continuation controls, active work item reference, and state for the frontend to render.
4. Record observations via `turn_kernel.record_observation()` and `record_step_observations()`.
5. Finish the turn via `turn_kernel.finish_turn()`.

### Step 8: Frontend Renders
The frontend receives the response envelope and:
1. `AgentChatPanel.tsx` (52KB) renders the message stream.
2. `MessageRenderer.tsx` renders individual messages with markdown, code blocks, and tool execution details.
3. `ResponseInteractionView.tsx` (35KB) renders the continuation controls — buttons, form fields, state indicators that let the user steer the next turn.
4. `TaskBoard.tsx` updates the work item status on the task board.
5. Side panels (files, views, tools) update if new durable records were created.

### Step 9: Turn Continuity
When the user sends a follow-up message, the cycle repeats — but now `turn_kernel.build_turn_continuity()` loads the previous turn's outcome, response interaction state, recent observations, and work item references. The ReAct agent sees this context and can continue where it left off instead of starting from scratch.

### WebSocket Streaming Protocol
Real-time agent communication uses `/ws/agent`. Events flow as JSON frames:
- `token` — Incremental text response tokens (streamed as they're generated)
- `tool_call` — Tool execution notifications with name and arguments
- `tool_result` — Tool execution outcomes with success/failure and output
- `thinking` — Agent reasoning/thinking display (if enabled in settings)
- `permission_request` — Confirmation dialog when a tool requires user approval before execution
- `done` — Turn completion signal with the final response envelope
- `error` — Error notification with retryable flag

The frontend `useAgent.ts` hook manages the WebSocket lifecycle, handles reconnection, processes streaming tokens, and triggers permission dialogs inline when the agent needs approval for a risky tool call.

The external connector protocol uses `/ws/connectors/external` for remote brain orchestration — external agents connect here and issue tool calls that the platform executes under its own governance.

---

## Part 5: Architecture In Detail

### Layer Stack

```
┌─────────────────────────────────────────────────────────┐
│  Caddy (edge reverse proxy, TLS, security headers)      │
├─────────────────────────────────────────────────────────┤
│  Next.js 15 + React 19 Frontend  (web:3000)             │
│    App Router, workspace shell, settings, marketplace   │
├─────────────────────────────────────────────────────────┤
│  FastAPI Backend  (api:8000)                            │
│    REST routers, WebSockets, services, auth, CORS       │
├─────────────────────────────────────────────────────────┤
│  Embedded Engine  (engine:4096)                         │
│    Derived from OpenCode, Bun/TypeScript                │
│    Model provider auth, session streaming, slash cmds    │
├─────────────────────────────────────────────────────────┤
│  System Core  (system/)                                 │
│    Turn kernel, task graph, proposals, storage,          │
│    registries, settings, packages, collaboration         │
├─────────────────────────────────────────────────────────┤
│  Agent Layer  (agents/)                                 │
│    Adapter registry, ReAct runtime, fallback,           │
│    external connectors, Codex brain                      │
├─────────────────────────────────────────────────────────┤
│  Tool Layer  (tools/)                                   │
│    Tool manager, governed executor, vision/media tools,  │
│    sandboxing, dynamic registration                      │
├─────────────────────────────────────────────────────────┤
│  Views  (views/)                                        │
│    View contracts, templates, reset-safe persistence     │
├─────────────────────────────────────────────────────────┤
│  Storage  (user/profiles/local/...)                     │
│    JSON-file backed, project-scoped, profile-scoped      │
└─────────────────────────────────────────────────────────┘
```

### Storage Architecture (Important — There Is No Traditional Database)

This is a critical architectural fact: **Forge does NOT use PostgreSQL, MySQL, MongoDB, or any traditional relational/NoSQL database for its core runtime state.** All runtime storage is **JSON-file-backed under `user/profiles/local/`**:

- **Files, visions, work items, action logs, views** — stored as JSON files on disk under project-scoped directories
- **Settings** — `settings.json` at workspace root
- **Auth state** — `user/profiles/local/state/opencode/auth.json` for provider credentials
- **Memory** — `memory_store.json` for agent conversation memory
- **Turn state and observations** — In-memory stores with optional file persistence
- **Package registry** — JSON registry under `user/profiles/local/store/`

The ONLY external database dependency is **Supabase**, and it's used **exclusively for authentication** (user accounts, sessions, email OTP, OAuth). All workspace data, project state, runtime records, and tool outputs are local JSON files.

The `dev/backend/services/persistence_service.py` (167KB) is the core storage layer that abstracts all file-backed CRUD. Every other service ultimately delegates storage to this service.

### The 3D Viewport

The workspace includes an optional 3D viewport (`dev/frontend/src/components/workspace/Viewport3D.tsx`) that renders mesh data using Three.js. It is used to visualize 3D model outputs from tools — for example, when the agent generates geometry via the Universal Code Builder (`system/kernel/builder.py`), the resulting mesh is rendered in the viewport. This is a secondary capability, not the primary product surface. The viewport supports camera presets (iso, front, top), orbit controls, and a gizmo helper.

### Repo Map

| Path | What It Owns |
| --- | --- |
| `dev/frontend/` | Next.js 15 App Router web app with React 19, TypeScript, Three.js (3D), Supabase auth client, Vitest, Playwright |
| `dev/backend/` | FastAPI API server: routers, services (DI container), WebSocket endpoints, Dockerfile, SQL schemas, observability |
| `dev/engine/` | Embedded workspace engine (TypeScript/Bun), derived from OpenCode. Handles model provider auth, session streaming, slash commands, file search |
| `dev/scripts/` | Verification (`verify.py`), OpenAPI export, marketplace seeding, phase runners |
| `dev/tests/` | Python regression + integration tests (89 test files) |
| `dev/deploy/` | Deployment scripts, env examples, release workflow, observability configs (Prometheus, Loki, Grafana, Alertmanager) |
| `system/` | The kernel. Turn lifecycle, task graphs, proposals, storage, registries, settings, packages, contracts, collaboration, observability |
| `system/kernel/` | **31 modules**. turn_kernel, turn_orchestrator (100KB), task_graph_service (49KB), proposal_manager (20KB), visibility_firewall (16KB), turn_intent_resolver (17KB), format_adapter (16KB), cost_controller (13KB), sandbox (16KB), intent_normalizer (9KB), and more |
| `system/contracts.py` | **78KB** of system-level contracts: capability envelopes, confirmation policies, file/vision/work-item/view records, marketplace schemas, CRUD matrices, ownership rules, personalization schemas |
| `system/storage/` | Project state, observation store, turn state store, file-backed persistence |
| `system/packages/` | Package/plugin manager, plugin loading and lifecycle |
| `system/settings/` | Settings registry, defaults, schema |
| `system/collaboration/` | Collaboration policy engine, action classification |
| `agents/` | Agent contracts (`AgentDefinition`, `AgentInstance`, `AgentAdapterManifest`, `AgentAdapterReference`), adapter lifecycle |
| `agents/runtime/` | Agent manager (66KB), adapter registry (10KB), brain adapter (9KB), brain bridge (12KB), attachment store (5KB) |
| `agents/implementations/react/` | The ReAct agent runtime (170KB) — the primary "brain" |
| `agents/implementations/fallback/` | Honest fallback wrapper delegating to ReAct |
| `agents/implementations/external/` | External adapter contract for remote brains |
| `tools/` | Tool contracts, runtime manager (243KB — the largest file), governed executor, persistence, vision/media tools |
| `views/` | View contracts, templates, runtime view manager |
| `user/` | Local runtime root: profile data, project state, settings. Only safe templates are versioned. |
| `store/` | Registry-style store/marketplace metadata |
| `extra/` | Deploy assets, docs, reports, PDFs, sensitive deployment material |

### Where To Find Specific Things

| You Want To Find... | Look Here |
| --- | --- |
| FastAPI app bootstrap & middleware | `dev/backend/main.py` |
| API service dependency injection | `dev/backend/services/container.py` |
| Auth (login, signup, OTP, OAuth, sessions) | `dev/backend/routers/auth.py`, `dev/backend/services/auth_service.py` (106KB) |
| Agent query/respond orchestration | `dev/backend/routers/agent.py` (30KB), `dev/backend/services/agent_service.py` (77KB) |
| External connector protocol | `dev/backend/services/connector_service.py` (50KB), `dev/backend/routers/connectors.py`, `dev/backend/ws/connector_ws.py` |
| Runtime backbone (files, views, work items, visions, action logs) | `dev/backend/routers/runtime_backbone.py` (21KB), `dev/backend/services/runtime_backbone_service.py` (54KB) |
| Projects CRUD and conversations | `dev/backend/routers/projects.py`, `dev/backend/services/project_service.py` (26KB) |
| Personalization and preferences | `dev/backend/routers/preferences.py` (14KB), `dev/backend/services/personalization_service.py` (82KB) |
| Billing and Stripe integration | `dev/backend/routers/billing.py`, `dev/backend/services/billing_service.py` (53KB) |
| Marketplace/Packages | `dev/backend/routers/plugins.py` (22KB), `dev/backend/services/plugin_service.py` (58KB) |
| Marketplace accounts (buyer profile, billing, quotas) | `dev/backend/services/marketplace_account_service.py` (31KB) |
| Marketplace operations (seller, admin) | `dev/backend/services/marketplace_operations_service.py` (46KB) |
| Persistence layer | `dev/backend/services/persistence_service.py` (167KB — the second-largest file) |
| Turn lifecycle | `system/kernel/turn_kernel.py`, `system/kernel/turn_orchestrator.py` (100KB) |
| Task graph/planning | `system/kernel/task_graph_service.py` (49KB) |
| Proposal/confirmation governance | `system/kernel/proposal_manager.py` (20KB) |
| Workspace shell + layout | `dev/frontend/src/components/workspace/WorkspaceShell.tsx` (23KB) |
| Chat panel + message rendering | `dev/frontend/src/components/workspace/AgentChatPanel.tsx` (52KB) |
| Response continuation UI | `dev/frontend/src/components/workspace/ResponseInteractionView.tsx` (35KB) |
| Query bar (input + slash commands) | `dev/frontend/src/components/workspace/QueryBar.tsx` (38KB) |
| Right context panel (files, programs, project hub, tools, views) | `dev/frontend/src/components/workspace/ContextPanel.tsx` |
| Left sidebar (projects, sessions, work items) | `dev/frontend/src/components/workspace/Sidebar.tsx`, `dev/frontend/src/components/workspace/sidebar/` |
| Settings overlay | `dev/frontend/src/components/workspace/SettingsTab.tsx` (27KB) |
| Store overlay | `dev/frontend/src/components/workspace/StoreTab.tsx` (17KB) |
| Frontend runtime bridge | `dev/frontend/src/lib/juliaRuntime.ts`, `dev/frontend/src/lib/api.ts` (78KB) |
| OpenCode provider hook | `dev/frontend/src/hooks/OpenCodeProvider.tsx` (31KB), `dev/frontend/src/hooks/useOpenCode.ts` (15KB) |
| Agent hook | `dev/frontend/src/hooks/useAgent.ts` (29KB) |
| Deployment topology | `docker-compose.prod.yml`, `Caddyfile`, `dev/deploy/README.md` |
| Operator runbook | `extra/deploy/forge-production-runbook.md` |

---

## Part 6: The Agent Model

### How Agents Work

Agents are **adapters** registered through a platform-owned manager. The platform (JuLia/Forge) is always the authority — adapters do NOT own storage, policy, or audit.

### Adapter Registry

The `agents/runtime/adapter_registry.py` manages adapter definitions. Each adapter has:
- An `adapter_id` (e.g., `react`, `fallback`, `reference_external`, `codex`)
- A `mode`: `embedded`, `external`, or `fallback`
- A manifest with settings schema, health schema, capability discovery, and feature flags
- A capability envelope that inherits from the system envelope

### Built-In Adapters

| Adapter | Mode | What It Does |
| --- | --- | --- |
| `react` | embedded | The primary brain. A ReAct-style loop with tool calling, model routing, memory, vision context, and intent resolution. Shared runtime binding key: `shared.react`. |
| `fallback` | fallback | Transparent wrapper that delegates to the ReAct runtime when the primary adapter fails or is unavailable. |
| `reference_external` | external | Reference contract for attaching a remote brain that orchestrates JuLia-managed tool execution over the connector protocol. |
| `codex` | external | Native external Codex brain integration. Runs its own orchestration loop while JuLia retains authority over tools, state, permissions, and audit. |

### Provider/Model System

Models are identified by `provider/model` tokens (e.g., `openai/gpt-5`, `nvidia/deepseek-ai/deepseek-v3.2`).

**Currently supported providers:**
- `openai` — Models: gpt-5, gpt-5-mini, gpt-4o
- `nvidia_nim` — Models: deepseek-v3.2, deepseek-v3.1, deepseek-r1 variants, gemma-3/4 variants

**Credential resolution cascade** (checked in order):
1. Environment variables (`OPENAI_API_KEY`, `NVIDIA_NIM_API_KEY`, etc.)
2. `user/profiles/local/state/opencode/auth.json` (the embedded engine's auth store)
3. `settings.json` provider config block
4. Legacy fallback values

**Auth types:** `api` (API key), `oauth` (OAuth 2.0 with refresh), `wellknown` (well-known endpoint)

### The ReAct Loop In Detail

The ReAct agent (`agents/implementations/react/runtime_agent.py`) runs a `Thought → Action → Observation` loop:

1. **Build system prompt**: Incorporates vocabulary contract, tool definitions, memory (summarized or windowed), vision context, viewport snapshot, personalization injection, turn continuity context, and project state.
2. **Call LLM**: Sends messages to the provider API with function/tool definitions.
3. **Parse response**: Extracts text response and/or tool calls.
4. **Execute tools**: For each tool call, runs through the tool manager with confirmation checks.
5. **Record observations**: Each tool result becomes an `Observation` with success/failure state.
6. **Loop or finish**: If more tool calls are returned, loop (up to `max_iterations`, default 5). If self-correct is enabled and a tool failed, retry with error context.
7. **Package output**: Final `AgentOutput` with response, steps, tags, model used, and annotation.

### Model Routing

The `system/kernel/model_router.py` supports:
- **Manual mode**: Uses a single user-selected active model.
- **Automatic mode**: Routes to preset models based on task type (quick, design, tools, reasoning, codegen).
- **Routing headings**: Frontend task-routing categories with default models per heading (e.g., "Frontend" → `openai/gpt-5`, "Backend" → `openai/gpt-5`).

---

## Part 7: The Tool System

### How Tools Work

Tools are first-class governed capabilities, not loose function calls. The tool system is the most complex single module in the repo (`tool_manager.py` at 243KB).

### Tool Execution Contract

Every successful tool execution must satisfy the **output truth contract**:
1. ✅ Durable write or metadata commit
2. ✅ Machine-readable record (structured output)
3. ✅ Storage reference (where the output lives)
4. ✅ Explicit output type (file, vision, work_item, etc.)
5. ✅ Action-log entry (audit trail)

### Confirmation Policy

The confirmation policy is tiered:
- `auto_approve_under_usd`: Operations below this cost threshold are auto-approved (default: $0.10)
- `ask_user_over_usd`: Operations above this cost threshold require explicit user approval (default: $5.00)
- `destructive_boundary_requires_confirmation`: Always true for destructive operations
- Category rules can be set per surface (e.g., network operations always require confirmation)

### Tool Categories

- **Built-in tools**: Core capabilities registered at startup
- **Dynamic tools**: User/agent-registered tools at runtime
- **Store/package tools**: Tools provided by installed packages
- **Vision/media tools**: Image analysis, generation, and manipulation
- **Inventory tools**: Workspace state queries (list files, views, agents, etc.)

### Sandboxing

Custom code execution is sandboxed:
- Configurable timeout (default: 30s)
- Configurable memory limit (default: 512MB)
- Network access is off by default (`sandbox_allow_network: false`)

---

## Part 8: The Settings System

### settings.json

The root `settings.json` controls:

```
core:
  font_family, font_size, accent_color, theme

security:
  email_otp_on_login, signup_email_otp_required

plugins:
  enabled (list of active plugin IDs)
  disabled (list of disabled plugin IDs)
  active_preset (preset-default, preset-power-user, etc.)

agent_capabilities:
  can_toggle_tools, can_change_settings, can_manage_plugins, etc.

plugin.tools:
  tool_mode (function_calling | text_parse | mcp)
  max_iterations (1-10, default 5)
  tool_confirmation (tiered)
  session_budget_usd, auto_approve_under_usd, ask_user_over_usd
  sandbox settings
  permissions (* → ask)
  compaction settings
  mcp_servers, agent_model_overrides

plugin.memory:
  strategy (summarized)
  window_size (20)
  cross_session (true)

plugin.router:
  mode (manual | automatic)
  active_model (e.g., gpt-5.4)
  presets (quick, design, tools, reasoning, codegen)

plugin.loop:
  active (react)
  query_mode (agent_choose)
  show_thinking, thinking_display
  planning_for_complex
  routing_headings (array of {name, default_model})

plugin.providers:
  active providers list
  per-provider config: api_key, base_url
```

### Personalization System

The personalization system (`dev/backend/services/personalization_service.py`, 82KB) learns user preferences over time:
- **User profile**: General preferences, communication style, expertise level
- **Project profile**: Per-project preferences and context
- **Collaboration policy**: How Forge should collaborate with the user (proactivity, confirmation level, detail level)
- **Turn injection payload**: Context injected into every turn based on learned preferences
- **Preference learning events**: The system records user corrections and feedback to improve future interactions

---

## Part 9: Frontend Architecture

### Technology Stack
- **Framework**: Next.js 15 with App Router
- **UI Library**: React 19
- **Language**: TypeScript
- **3D**: Three.js (via `@react-three/fiber` and `@react-three/drei`)
- **Auth Client**: Supabase (`@supabase/supabase-js`)
- **Testing**: Vitest (unit), Playwright (e2e)
- **Styling**: 220KB `globals.css` (vanilla CSS, not Tailwind)
- **Contracts**: Generated from OpenAPI via `openapi-typescript`

### Page Routes

| Route | Purpose |
| --- | --- |
| `/` | Redirects to `/login` or `/workspace` |
| `/login`, `/signup` | Authentication |
| `/forgot-password`, `/reset-password` | Password recovery |
| `/auth/callback`, `/auth/verify-email-code` | OAuth callback, email verification |
| `/workspace` | **The main product surface** |
| `/account` | User account management |
| `/settings`, `/settings/personalization` | Global settings |
| `/welcome` | Onboarding |
| `/forge/setup` | Forge name setup |
| `/projects`, `/projects/[id]/settings` | Project management |
| `/packages`, `/packages/[id]` | Package marketplace |
| `/plugins`, `/plugins/[id]` | Legacy compatibility for packages |
| `/seller/*` | Seller dashboard (onboarding, settings, listings) |
| `/admin/*` | Admin dashboard (finance, moderation, monitor, sellers, submissions, support) |

### Workspace Layout (the most important UI)

```
┌────────────────────────────────────────────────────────────────┐
│                          App Shell                             │
├──────────┬──────────────────────────────┬──────────────────────┤
│          │                              │                      │
│  LEFT    │      CENTER PANE             │    RIGHT PANEL       │
│ SIDEBAR  │                              │    (Context Rail)    │
│          │  ┌──────────────────────┐    │                      │
│ Projects │  │ Agent Chat Panel     │    │  Files               │
│ Sessions │  │ - Message stream     │    │  Programs            │
│ Work     │  │ - Tool execution     │    │  Project Hub         │
│ Items    │  │ - Task board         │    │  Tools               │
│ Agents   │  │ - Continuation UI    │    │  Forge (settings)    │
│ Activity │  │ - Permission dialogs │    │  Views               │
│          │  └──────────────────────┘    │                      │
│          │  ┌──────────────────────┐    │                      │
│          │  │ Query Bar            │    │                      │
│          │  │ - Text input         │    │                      │
│          │  │ - Slash commands     │    │                      │
│          │  │ - @ file references  │    │                      │
│          │  │ - File drag & drop   │    │                      │
│          │  │ - Model selector     │    │                      │
│          │  └──────────────────────┘    │                      │
├──────────┴──────────────────────────────┴──────────────────────┤
│  Overlays: Store | Settings | About | Action Logs | Overview   │
└────────────────────────────────────────────────────────────────┘
```

### Key Frontend Components (by size and importance)

| Component | Size | Responsibility |
| --- | --- | --- |
| `AgentChatPanel.tsx` | 52KB | The chat surface — message rendering, response interaction integration, task board, thinking display, permission dialogs |
| `ProjectHubTab.tsx` | 43KB | Project management — create/select/archive/delete/duplicate projects, edit instructions/settings/budget |
| `QueryBar.tsx` | 38KB | Input surface — text, slash commands, `@` references, file drag-drop, model selection, send/abort controls |
| `ResponseInteractionView.tsx` | 35KB | Continuation controls — renders the structured response interaction envelope as interactive UI |
| `FilesPanel.tsx` | 31KB | File browser — list, preview, create, upload, drag-drop, favorite, archive |
| `AgentsPanel.tsx` (sidebar) | 31KB | Agent management — list, enable/disable, switch, register, adapter lifecycle |
| `ViewsTab.tsx` | 30KB | View management — save, apply, reset workspace views |
| `SettingsTab.tsx` | 27KB | Workspace settings — model selection, provider config, tool settings, personalization |
| `WorkItemsPanel.tsx` | 25KB | Task board sidebar — list, filter, status management of work items |
| `WorkspaceShell.tsx` | 23KB | Main layout — sidebar, center pane, context panel, overlays, keyboard shortcuts |
| `SessionsPanel.tsx` | 19KB | Session management — list, create, switch, delete sessions |
| `StoreTab.tsx` | 17KB | Package marketplace browser — search, install, reviews |
| `ToolsTab.tsx` | 13KB | Tool management — list, enable/disable, registration |

### Key Frontend Hooks

| Hook | Purpose |
| --- | --- |
| `useAgent.ts` (29KB) | Core agent communication — send queries, receive responses, handle streaming, manage response interactions |
| `OpenCodeProvider.tsx` (31KB) | Embedded engine connection — session state, model provider management, event streaming |
| `useOpenCode.ts` (15KB) | Engine API bridge — sessions, messages, commands, provider auth |
| `useAuth.ts` | Supabase authentication and session management |
| `useForgeAccountProfile.ts` | Forge name and account profile management |
| `useRuntimeFiles.ts` | File CRUD via runtime backbone API |
| `useVisions.ts` | Vision CRUD |
| `useActionLogs.ts` | Action log queries |
| `useTheme.ts` | Theme preference (light/dark/system) |

---

## Part 10: Backend API Surface

### Infrastructure Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Liveness check |
| `GET /ready` | Readiness gate (detailed dependency + SLO check) |
| `GET /api/health` | Same as `/ready` with full payload |
| `GET /metrics` | Prometheus metrics export |

### WebSocket Endpoints

| Endpoint | Purpose |
| --- | --- |
| `/ws/agent` | Streaming agent responses and events |
| `/ws/connectors/external` | External connector protocol |

### Router Families

| Prefix | What It Covers |
| --- | --- |
| `/api/auth` | Login, signup, email OTP, OAuth (Google), refresh, logout, forgot/reset password, current user |
| `/api/account` | Profile, forge name, avatar, sessions, billing, limits, entitlements, project settings/budgets, upload check |
| `/api/agent` | Adapters, lifecycle, selection/scope/proposals, response interaction, query/respond, tool calls, memory, budget |
| `/api/runtime` | Capability matrix, confirmation policy, workspace/view state, files, views, action logs, work items, visions |
| `/api/projects` | CRUD, duplicate, archive, save/load, conversations, export |
| `/api/preferences` | User/project preferences, personalization learning events, policy evaluation/presets/corrections |
| `/api/settings` | Runtime settings and schema |
| `/api/tools` | Tool listing/creation/update/delete |
| `/api/visions` | Vision CRUD and promote |
| `/api/items` | Item CRUD |
| `/api/models` | Model listing, mesh, params, export, snapshot |
| `/api/packages` | Marketplace browsing, upload/install/uninstall, seller submissions, reviews, admin moderation |
| `/api/plugins` | **Deprecated** compatibility alias for `/api/packages` |
| `/api/seller` | Seller profile, onboarding, listings, analytics, finance, payouts, notifications |
| `/api/admin` | Submissions, moderation, refunds, disputes, finance reconciliation, support repair/emergency, audit, abuse queue |
| `/api/billing` | Subscription, seller onboarding, checkout (Stripe) |
| `/api/compute` | Providers, tests, jobs, simulations, checkpoints, retry/pause/resume |
| `/api/tests` | Test listing, run, results |
| `/api/connectors/external` | External connector manifest and invoke surface |

### Backend Service Architecture

The backend uses a **singleton DI container** (`dev/backend/services/container.py`) with thread-safe lazy initialization. Services are resolved by name:

| Service | Backing Implementation |
| --- | --- |
| `auth` | `AuthService` (106KB) — Supabase integration, OAuth, OTP, session management |
| `agent` | `AgentService` (77KB) — Agent orchestration bridge |
| `connector` | `ConnectorService` (50KB) — External connector protocol |
| `model` | `ModelService` — Model listing and provider catalog |
| `package` / `plugin` | `PackageService` (58KB) — Package CRUD, marketplace, install/uninstall |
| `project` | `ProjectService` (26KB) — Project CRUD, conversations, export |
| `personalization` | `PersonalizationService` (82KB) — Preference learning, policy evaluation |
| `settings` | `SettingsService` — Runtime settings |
| `tools` | `ToolsService` — Tool CRUD |
| `visions` | `VisionsService` (19KB) — Vision CRUD |
| `items` | `ItemsService` — Item CRUD |
| `runtime_backbone` | `RuntimeBackboneService` (54KB) — Files, views, action logs, work items, visions |
| `tests` | `TestService` — Test execution |
| `compute` | `ComputeService` (43KB) — Compute jobs, simulations |
| `billing` | `BillingService` (53KB) — Stripe integration |
| `marketplace_account` | `MarketplaceAccountService` (31KB) — Buyer profiles, billing, quotas |
| `seller_console` | `SellerConsoleService` — Seller operations |
| `admin_backoffice` | `AdminBackofficeService` — Admin operations |
| `persistence` | `PersistenceService` (167KB) — Core storage layer |

### Backend Middleware

1. **Request logging**: Every request gets an `X-Request-ID` header (accepted or generated). Structured JSON logging with method, path, status code, and duration.
2. **CORS**: Explicit origin allowlist. Wildcard `*` is blocked in production.
3. **Exception handling**: HTTP exceptions return structured error envelopes with `request_id`, error `code`, `retryable` flag. 500s are logged with stack traces and sent to Sentry.
4. **Auth guardrails**: Validated at startup via `validate_auth_guardrails()`.

---

## Part 11: The Embedded Engine

The embedded engine (`dev/engine/`) is a TypeScript/Bun service derived from OpenCode. It is NOT a separate product — it's infrastructure that the JuLia backend uses.

### What It Handles
- `/` slash command discovery
- `@` file search
- Provider/model catalog and provider auth (auth.json management)
- Session streaming and events
- Health check at `/global/health`

### How It Connects
- The FastAPI backend can auto-start the engine when `JULIA_AUTOSTART_OPENCODE=true` (non-production only)
- In production, the engine runs as a separate container
- The engine listens on port `4096`
- Caddy routes `/opencode/*` → `engine:4096`

### Compatibility Naming
Environment variables still use `OPENCODE` naming (`NEXT_PUBLIC_OPENCODE_URL`, `JULIA_AUTOSTART_OPENCODE`, etc.). This is intentional compatibility naming that hasn't been migrated yet.

---

## Part 12: Marketplace & Economy

### Package Lifecycle

1. Seller creates a draft listing with metadata and version
2. Seller submits listing for review (`submitted` → `under_review`)
3. Admin reviews and approves/rejects (`approved` or `rejected`)
4. Approved listings can be published (`published` — visible in marketplace)
5. Buyer discovers, installs, and optionally reviews packages
6. Listings can be suspended by admin

### Financial Model

- **Platform fee**: 5% on Stripe Connect
- **Connect account type**: Express
- **Tax provider**: Stripe Tax with immutable per-order snapshots
- **Refund/dispute states**: requested → approved/denied → processed; open → won/lost/resolved
- **Payout ledger**: JuLia is the authoritative source for seller earnings
- **BYOK usage estimates**: Provider-side estimates are NEVER presented as authoritative JuLia charges

### Visibility Model

| Role | Can See | Cannot See |
| --- | --- | --- |
| Buyer | Own entitlements, receipts, public listings, own reviews | Raw server structure, other buyers, internal moderation, seller payouts |
| Seller | Own listings, own payouts, own moderation outcomes, listing analytics | Other sellers, buyer payment methods, platform abuse controls |
| Admin | Seller workflows, refunds/disputes, review reports, account enforcement | Raw third-party secrets, unscoped production credentials |

---

## Part 13: Development Workflow

### Prerequisites
- Python 3.11+
- Node.js 20+
- npm
- Bun (for `dev/engine`)
- Docker (for compose-based runs)

### Run Locally

```bash
# Backend API
python -m uvicorn dev.backend.main:app --reload --host 0.0.0.0 --port 8000

# Frontend
cd dev/frontend && npm run dev

# Engine (optional — API can auto-start it)
cd dev/engine && bun run serve.ts
```

### Makefile Shortcuts

```bash
make install          # Install all dependencies
make api              # Start backend
make web              # Start frontend
make engine           # Start engine
make contracts        # Regenerate OpenAPI contracts
make verify           # Run full verification gate
make focused-hardening # Run focused hardening tests
make compose-up       # Start Docker Compose stack
make compose-down     # Stop Docker Compose stack
```

### Verification Pipeline

`dev/scripts/verify.py` runs:
- Focused runtime-spine tests
- OpenAPI export
- `ruff` (Python linting)
- `mypy` (Python type checking)
- `bandit` (Python security scanning)
- `pytest -q` (Python tests)
- Frontend `typecheck`
- Frontend `test:coverage`
- Frontend `lint`
- Frontend `build`

### Test Footprint
- `dev/tests/` contains **89** Python test files
- Focused runtime-spine report: **62** passing tests
- Frontend: Vitest and Playwright configured

---

## Part 14: Production / Deployment

### Hosting Shape

Production runs as the `forge-beta` Docker Compose stack:

| Service | Image | Port | Purpose |
| --- | --- | --- | --- |
| `caddy` | `caddy:2.8.4-alpine` | 80, 443 | TLS termination, reverse proxy, security headers |
| `web` | `$FORGE_WEB_IMAGE` | 3000 (internal) | Next.js frontend |
| `api` | `$FORGE_API_IMAGE` | 8000 (internal) | FastAPI backend |
| `engine` | `$FORGE_ENGINE_IMAGE` | 4096 (internal) | Embedded engine |

Optional observability profile: `prometheus`, `loki`, `promtail`, `alertmanager`, `grafana`

### Caddy Routing
- `/opencode/*` → `engine:4096`
- `/api*`, `/ws*`, `/health`, `/ready` → `api:8000`
- Everything else → `web:3000`

### Security Headers (Caddy)
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `X-Frame-Options: DENY`
- `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`

### Release Model
- Deploy branch: `main`
- Server: DigitalOcean Ubuntu 24.04 droplet
- Release model: tagged immutable release bundles + pulled images
- Manual deploys for beta 0.1: `/srv/forge/bin/deploy-release.sh <release-tag>`
- Rollback: `/srv/forge/bin/rollback-release.sh [release-tag]`

### Persistent Volumes
- `forge_user_data` — User data and runtime state
- `forge_engine_home` — Engine data
- `caddy_data`, `caddy_config` — TLS certificates and config
- Observability volumes for Prometheus, Loki, Alertmanager, Grafana

---

## Part 15: Environment Variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes (web) | Browser API base URL (local: `http://localhost:8000`) |
| `NEXT_PUBLIC_OPENCODE_URL` | Yes (web) | Engine URL (local: `http://localhost:4096`) |
| `JULIA_AUTH_MODE` | Yes | `mock` for local, `supabase` for production |
| `JULIA_DEV_MODE` | Optional | Relaxed auth fallback in dev |
| `NEXT_PUBLIC_JULIA_DEV_MODE` | Optional | Frontend dev bypass controls |
| `JULIA_AUTOSTART_OPENCODE` | Optional | Auto-start engine from FastAPI |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Required in supabase mode | Supabase auth and persistence |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Required in supabase mode | Client-side Supabase auth |
| `CORS_ALLOW_ORIGINS` | Required in production | Comma-separated origin allowlist (no wildcard) |
| `JULIA_LOG_LEVEL` | Optional | Backend log verbosity |
| `JULIA_SENTRY_DSN` | Optional | Sentry error tracking |
| `OPENAI_API_KEY`, `NVIDIA_NIM_API_KEY`, `NETMIND_API_KEY` | Optional | Provider credentials |
| `FORGE_DOMAIN` | Production | Domain name (default: `forgefora.com`) |
| `FORGE_ADMIN_EMAIL` | Production | Admin email |

---

## Part 16: Naming & Compatibility

- **`JuLia`** — Repository, runtime, module, and environment namespace
- **`Forge`** — Public product/site identity for the hosted beta
- **`plugins` → `packages`** — Migration in progress. Backend canonical: `/api/packages/*`. Compatibility alias: `/api/plugins/*`. Both frontend routes exist.
- **`OpenCode`** — The embedded engine provenance. Environment variables like `JULIA_AUTOSTART_OPENCODE` and `NEXT_PUBLIC_OPENCODE_URL` intentionally retain this naming.
- **`JULIA_*`** — Environment variable namespace. Cookie keys: `julia_access_token`, `julia_refresh_token`.

---

## Part 17: Sensitive Material

The local workspace contains deployment material under `extra/deploy/` that must be treated as sensitive:
- SSH private key: `extra/deploy/forgefora-prod-01_key.pem`
- Google OAuth client secret JSON
- Production `.env` files in `dev/deploy/`

**Do not share `extra/deploy/` with outside agents or paste those files into chats.**

---

## Part 18: Current Local Working-Tree State

### High-Level
The workspace is mid-consolidation. Historical docs are being aggressively removed. Code work is active in backend auth/persistence/personalization and frontend account/personalization areas.

### What Is Actively Changing
- Backend: `auth_service.py`, `persistence_service.py`, `agent_service.py`, `personalization_service.py`, `project_service.py`, `query_attachment_service.py`, `agent_ws.py`, `preferences.py`
- Frontend: `RequireForgeName.tsx`, `AgentPersonalizationPanel.tsx`, `useForgeAccountProfile.ts`, tests
- Config: `verify.py`, `requirements*.txt`, `vitest.config.ts`, `pyproject.toml`

### What Is Being Removed
Large amounts of historical material: `extra/demos/`, `extra/docs/`, `extra/jplan/`, `extra/legacy-cutover/`, old reports, legacy root helper files

### What Is New/Untracked
- Test files for Forge-name/account hooks
- `extra/deploy/` deployment material
- PDFs under `extra/docs/`
- Package entries under `system/packages/available/` and `system/packages/installed/`

---

## Part 19: Documentation State

The old `extra/docs/*` tree is NOT a safe source of truth anymore. Most historical ADRs, runbooks, and reference docs are deleted locally.

**Current long-lived docs that still matter:**
- `README.md` (this repo)
- `AGENTS.md` (agent operating contract)
- **This file** (`GLANCE.md`)
- `dev/deploy/README.md`
- `extra/deploy/forge-production-runbook.md`
- `dev/tests/README.md`
- `views/README.md`
- `dev/reports/README.md`
- `extra/reports/phase6-runtime-spine-verification-latest.md`

---

## Part 20: Known Risks And Caveats

1. The repo is NOT in a clean frozen state. Any answer about "current status" must distinguish committed baseline from local WIP.
2. Some docs cited in older markdown are absent in the current local tree.
3. `extra/deploy/` contains sensitive operator material — do not share.
4. Compatibility names (`plugins`, `OpenCode`, `JULIA_*`) are intentionally present even where naming has moved to Forge/packages.
5. The `tool_manager.py` (243KB) and `turn_orchestrator.py` (100KB) are the two most complex modules. Changes to either need extreme care.
6. The `persistence_service.py` (167KB) is the core storage layer — touching it affects everything.
7. The frontend `globals.css` is 220KB of vanilla CSS — not Tailwind. Design changes need to work within this system.

---

## Quick Reference: If An External AI Asks...

| Question | Answer |
| --- | --- |
| What is JuLia? | Repository/runtime name for a governed AI workspace platform. The public product is Forge. |
| What is the main product surface? | The browser workspace at `/workspace`, backed by FastAPI API and embedded engine. |
| Is the desktop app the main target? | No. Web + API is primary. Desktop/TUI is legacy-only. |
| How do I run it locally? | Backend: `python -m uvicorn dev.backend.main:app --reload`, Frontend: `cd dev/frontend && npm run dev`, Engine: `cd dev/engine && bun run serve.ts` |
| What LLM providers are supported? | OpenAI (gpt-5, gpt-5-mini, gpt-4o) and NVIDIA NIM (DeepSeek, Gemma variants). |
| Where is the main business logic? | `system/kernel/turn_orchestrator.py` (100KB), `tools/runtime/tool_manager.py` (243KB), `agents/implementations/react/runtime_agent.py` (170KB) |
| How does auth work? | Supabase in production, mock mode for local dev. Email/password, email OTP, and Google OAuth. |
| What database does it use? | **No traditional database.** All runtime state is JSON-file-backed under `user/profiles/local/`. Supabase is used ONLY for auth. |
| Does it have a 3D component? | Optional only. There is a Three.js mesh viewport and a geometry builder (using the `cadquery` library), but Forge is an AI workspace platform, not a 3D modeling tool. |
| Does it have a marketplace? | Yes. Full package marketplace with seller onboarding, Stripe Connect, admin moderation. |
| What's the deployment model? | Docker Compose stack on a DigitalOcean droplet. Caddy reverse proxy. Immutable tagged releases. |
| How does real-time streaming work? | WebSocket at `/ws/agent` streams token-by-token responses, tool call notifications, permission dialogs, and completion signals as JSON frames. |
| If I need one file to hand another agent, which file? | Use this file first. |

---

*This file is maintained as per `AGENTS.md` rules. Whenever a meaningful change is made to the project, this file must be updated in the same pass.*
