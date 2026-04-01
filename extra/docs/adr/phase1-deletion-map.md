# Phase 1 — Deletion Map (Frozen)

> **Status:** Frozen — Phase 1 of the JuLia Sovereign Autonomy Rebuild Plan  
> **Date:** 2026-03-23  
> **Depends on:** [phase1-hard-wall-registry.md](phase1-hard-wall-registry.md)

---

## Purpose

File-by-file categorisation of code into three buckets. This is the **plan**
for subsequent phases. **No runtime code is deleted in Phase 1.**

---

## Category A — Delete Outright (Phase 2+)

No files are deleted outright in any phase. All current files contain useful
hard-wall substrate or will be refactored rather than removed.

---

## Category B — Shrink or Bypass (Phase 2+)

These code sections contain behaviour that is redundant with the doctrine or
will be replaced by cleaner mechanisms in later phases.

| File | Lines | Section | Disposition |
|------|-------|---------|-------------|
| `agents/.../runtime_agent.py` | 2838-2854 | `_looks_vague()` | **Relaxed now** (Phase 1 default change), **fully removed** in Phase 2 when vagueness is handled by the collaboration policy engine exclusively. |
| `agents/.../runtime_agent.py` | 2856-2879 | `_build_clarifiers()` | **Bypassed now** (returns `[]` when `prefer_infer_over_ask=True`), **removed** in Phase 2. |
| `agents/.../runtime_agent.py` | 2789-2826 | `_deterministic_response()` vagueness injection | **Bypassed now** (clarifiers list is empty by default), **simplified** in Phase 2 to remove the "I need clarifications" path. |
| `agents/.../runtime_agent.py` | 1064-1129 | `_INVENTORY_COUNT_PATTERNS` / `_INVENTORY_LIST_PATTERNS` | Compatibility-only pre-routing. **Move** to `InventoryQueryService` in Phase 2. |
| `agents/.../runtime_agent.py` | 2310-2363 | `_summarize_observation()` large if-chain | **Refactor** in Phase 3 to use a registry pattern instead of 40+ explicit branches. |

---

## Category C — Preserve as Hard-Wall Substrate

These files/modules are hard-wall enforcement code and **must not be deleted or weakened**.

| File | Purpose | Hard Walls Served |
|------|---------|-------------------|
| `tools/runtime/tool_manager.py` | Tool registry, permissions, capability matrix, confirmation policy, sandbox, audit, budget, execution scope. | HW-1 through HW-7 |
| `system/collaboration/policy_engine.py` | Collaboration policy evaluation (ask/infer/present/execute decisions). | Governs JO-7 boundary |
| `system/contracts.py` | All frozen schema records, personalization contracts, merge function. | Foundation for all hard walls |
| `system/kernel/sandbox.py` | Sandbox isolation for script execution. | HW-5 |
| `system/kernel/cost_controller.py` | Budget enforcement. | HW-7 |
| `system/kernel/audit.py` | Action truth normalization and audit summarization. | HW-6 |
| `tools/runtime/governed_executor.py` | Governed tool execution with scope checking. | HW-4 |
| `tools/runtime/tool_persistence.py` | Durable tool state. | HW-1 substrate |
| `system/kernel/builder.py` | Universal code builder. | HW-5 substrate |
| `system/kernel/compute_bridge.py` | Test execution bridge. | HW-5 substrate |
| `system/storage/context_store.py` | Context and action log storage. | HW-6 substrate |

---

## Change Control

This map is **frozen**. If a file's categorisation changes during a later
phase, a new versioned deletion map must be produced (e.g.
`phase2-deletion-map.md`).
