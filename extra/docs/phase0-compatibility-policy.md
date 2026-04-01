# Phase 0 — Compatibility Policy

Status: Frozen
Date: 2026-03-20
Phase: 0 — Freeze Contracts and Regression Truth

## Scope

This document defines the exact compatibility rules for the transition from
the current response/inventory semantics to the new orchestration kernel
contracts defined in `system/contracts/`.

## Old Inventory Endpoints

### `list_tools` agent-side tool

The current `list_tools` tool returns `{"count": N, "tools": items[:limit]}`
with default `limit=20`.  This contract is **unsafe for orchestration** because
it lets consumers speak about `N` tools while only holding a truncated subset.

**Compatibility rule:**

- The existing `list_tools` tool will continue to function.
- Starting from Phase 3, it must emit a deprecation warning in tool output:
  `"_deprecated": "list_tools default truncation; use inventory_page_v1 or inventory_aggregate_v1"`.
- New kernel services must use `InventoryPage` or `InventoryAggregate` contracts
  which enforce completeness invariants.
- No new code may rely on the old count-plus-truncated-items contract.

### Backend `/api/runtime/tools` and `/api/tools`

The backend tools listing endpoints already return full tool arrays.
These remain unchanged.

## Old Response Payloads

### `thought` field

Some existing consumers (frontend `useAgent.ts`, `AgentChatPanel.tsx`) render
a `thought` field from the agent response.

**Compatibility rule:**

- The `thought` field may continue to exist in internal (system_only / brain_visible)
  payloads for debugging.
- Starting from Phase 1, `thought` must NOT appear in any `response_envelope_v1`
  (user_visible) payload.
- Until Phase 1 completes the UI migration, a compatibility adapter may copy
  a sanitized summary into `ResponseEnvelope.public_steps` instead of exposing
  raw `thought`.
- The `ResponseEnvelope.__post_init__` validator will reject any payload
  containing `<system-reminder>` or `thought` at the public tier from day one.

### `<system-reminder>` blocks

Internal control-plane text (plan/build mode, operational instructions)
currently appears in tool output via the engine `read.ts` resolver.

**Compatibility rule:**

- Raw `<system-reminder>` content is classified as `system_only`.
- It must never appear in `user_visible` payloads.
- The existing `_strip_system_reminders` regex in `runtime_agent.py` is
  retained as a defense-in-depth fallback only. The architectural fix is
  the visibility firewall and response envelope validation (Phase 1).

## Visibility Tiers

The three visibility tiers (`system_only`, `brain_visible`, `user_visible`)
are additive — existing data structures gain a `visibility` field.

**Default visibility for existing objects:**

| Object | Existing field | Default visibility |
|---|---|---|
| Turn state records | (new) | `brain_visible` |
| Observation records | (new) | `brain_visible` |
| Action log records | existing | `brain_visible` |
| Work item records | existing | `user_visible` |
| Response payloads | existing | `user_visible` (via envelope) |
| Planner trace | existing | `system_only` |
| System reminders | existing | `system_only` |

Adding `visibility` to existing records is backward-compatible: consumers
that do not check the field see no change.

## Migration Strategy

1. **Phase 0** (this phase): Freeze contracts. No runtime behavior changes.
2. **Phase 1**: Build visibility firewall. All public responses flow through
   `ResponseEnvelope`. Raw `thought` removed from user plane.
3. **Phase 3**: Inventory endpoints gain deprecation markers.
   New inventory kernel services use `InventoryPage` / `InventoryAggregate`.
4. **Phase 7**: Old unsafe inventory and response semantics removed from
   default path. Compatibility-only paths flagged with explicit markers.
