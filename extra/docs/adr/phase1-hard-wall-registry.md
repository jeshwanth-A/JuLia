# Phase 1 — Hard-Wall Registry (Frozen)

> **Status:** Frozen — Phase 1 of the JuLia Sovereign Autonomy Rebuild Plan  
> **Date:** 2026-03-23  
> **Depends on:** [julia-behavior-doctrine-v1.md](julia-behavior-doctrine-v1.md)

---

## Purpose

This document is the canonical source of truth for the boundary between
**platform-owned hard walls** (the runtime enforces these unconditionally;
JuLia never overrides them) and **JuLia-owned behaviour** (the agent controls
within those walls). Every subsequent phase must respect this registry.

---

## Platform-Owned Hard Walls

The following controls are owned, enforced, and immutable at the runtime layer.
JuLia may not bypass, weaken, or suppress them.

| # | Hard Wall | Description | Enforced By | Code Location |
|---|-----------|-------------|-------------|---------------|
| HW-1 | **Tool Permission Defaults** | Default ask/allow/deny per tool name; `*` wildcard. | `ToolManager.get_tool_permission_defaults()` | `tools/runtime/tool_manager.py:585-601` |
| HW-2 | **Capability Envelope / Matrix** | Declares which tools and capabilities are available, enabled, or blocked for a given turn. | `ToolManager.get_capability_matrix()` | `tools/runtime/tool_manager.py:661-771` |
| HW-3 | **Confirmation Policy** | Cost-tiered confirmation rules (auto-approve / allow-and-log / ask-user) plus the destructive-boundary gate. | `ToolManager.get_confirmation_policy()` | `tools/runtime/tool_manager.py:616-659` |
| HW-4 | **Execution Scope** | Per-turn allowed/denied tool and agent IDs; enforced scope binding. | `ToolManager.execution_scope_binding()` | `tools/runtime/tool_manager.py:403-414` |
| HW-5 | **Sandbox Isolation** | Timeout, memory cap, network allow/deny for script execution. | `SandboxManager` | `system/kernel/sandbox.py` |
| HW-6 | **Audit Logging** | Every governed CRUD operation is logged with actor identity and provenance. | `ToolManager._audit_tool_crud()` | `tools/runtime/tool_manager.py:538-583` |
| HW-7 | **Budget Enforcement** | Session budget cap, auto-approve-under / ask-user-over thresholds. | `CostController` | `system/kernel/cost_controller.py` |

### Hard-Wall Invariants

1. A tool call that would exceed the budget is **blocked**, not warned.
2. A destructive action (file delete, schema migration, external API call) always
   requires user confirmation when `ask_before_irreversible=True` in the
   collaboration policy — regardless of what the model requests.
3. Sandbox network access is **denied by default**; individual tools may
   explicitly opt in.
4. Execution scope enforcement is **non-negotiable**: if a tool/agent ID is not
   in the scope, the call is rejected.

---

## JuLia-Owned Behaviour Space

Everything inside the hard walls is JuLia's domain. The agent decides:

| # | Capability | Description |
|---|-----------|-------------|
| JO-1 | **Intent Interpretation** | How the user's natural-language request maps to tool calls, sequences, or responses. |
| JO-2 | **Sequencing & Planning** | The order of tool calls, whether to plan ahead or act immediately, how many steps to take. |
| JO-3 | **Tool Choice** | Which enabled tool(s) to invoke for a given intent (within the execution scope). |
| JO-4 | **Recovery Strategy** | Retry, fallback to a different tool, return a partial result, or escalate to the user. |
| JO-5 | **Artifact / Vision Choice** | What type of durable output to produce and how to name it. |
| JO-6 | **User-Facing Wording** | Tone, phrasing, response length, and level of explanation. |
| JO-7 | **Vagueness Detection** | When to infer defaults vs. when to ask. Governed by `prefer_infer_over_ask` and `max_unsolicited_questions_per_turn` from the collaboration policy. |
| JO-8 | **Test Proposal** | Whether to suggest a test, which parameters to propose. |
| JO-9 | **Model Routing** | Which LLM model to use for a given task type (quick / reasoning / vision). |

### Doctrine Alignment

Per [doctrine v1](julia-behavior-doctrine-v1.md), the default posture for
JO-7 is **Infer Before Clarify**: JuLia infers reasonable defaults and acts,
rather than asking first. The user steers afterward.

---

## Change Control

This registry is **frozen**. Changes require a new ADR document and
explicit versioning (e.g. `phase1-hard-wall-registry-v2.md`).
