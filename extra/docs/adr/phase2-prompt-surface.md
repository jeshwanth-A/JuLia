# Phase 2 — Compact Sovereignty Prompt Surface

> **Status:** Landed — Phase 2 of the JuLia Sovereign Autonomy Rebuild Plan  
> **Date:** 2026-03-23  
> **Supersedes:** [phase1-prompt-surface.md](phase1-prompt-surface.md) for the
> runtime agent prompt shape

---

## Purpose

Record the Phase 2 prompt-surface reduction that removes prompt-time
governance bloat while preserving hard-wall guidance.

---

## Prompt Blocks

### 1. `IDENTITY_BLOCK`

Unchanged. JuLia is still framed as a local workspace operator that prefers
concrete local state over generic advice.

### 2. `CAPABILITY_BLOCK`

Changed from raw `CAPABILITY_MATRIX_JSON` injection to a compact capability
summary.

Phase 2 payload:

- `CAPABILITY_SUMMARY_JSON`
- real action affordances
- hard blocks
- enabled tool names only when text tool-calling needs them

Removed from the model prompt:

- backend API exposure
- UI exposure
- storage-root JSON
- CRUD and ownership metadata

The full capability matrix remains available as a runtime/API truth surface.

### 3. `CONFIRMATION_POLICY_BLOCK`

Changed from raw `CONFIRMATION_POLICY_JSON` injection to a compact
confirmation summary.

Phase 2 payload:

- `CONFIRMATION_SUMMARY_JSON`
- destructive, external, and cost boundaries in compact form

The full confirmation policy remains available as a runtime/API truth surface.

### 4. `RUNTIME_STATE_BLOCK`

Changed from broader runtime JSON to:

- concise explanatory lines
- `TURN_CONTEXT_JSON`
- `PROJECT_STATE_JSON`

This keeps the model grounded in turn-local state without restating large
runtime structures.

### 5. `COLLABORATION_POLICY_BLOCK`

Added as a compact prompt rendering of the active merged collaboration policy.
This aligns prompt guidance with the same policy engine used for runtime
decisions and reduces duplicated ask-vs-act logic.

### 6. `PROACTIVE_DECISION_BLOCK`

Shrunk to first-move guidance:

- prefer the first useful move for routine local work
- use search, drafting, local creation, and recovery before deflection
- pause only at hard boundaries

### 7. `OUTPUT_DISCIPLINE_BLOCK`

Kept, but stripped of schema micromanagement.

Removed:

- schema-name JSON
- contract vocabulary JSON
- forced internal noun policing
- built-in `CLARIFY:` prompting language

Kept:

- truthfulness about durable writes
- observed vs inferred vs pending distinction
- exact ids and paths when known
- structured test proposal markers

### 8. `TOOL_FOLLOWUP_BLOCK`

Unchanged in role. Still carries prior observations and repetition avoidance for
ongoing tool loops.

---

## Phase 2 Outcome

The runtime prompt is materially smaller and more autonomy-aligned:

- no raw capability-matrix dump
- no raw confirmation-policy dump
- no broad runtime-governance JSON dump
- no prompt-time vocabulary policing that forces internal nouns into ordinary
  user speech
- less duplicated ask-first behavior between runtime and prompt

---

## Change Control

Any future change to the prompt blocks should be recorded in a new versioned
ADR.
