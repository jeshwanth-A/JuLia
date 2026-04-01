# Phase 1 — Response-Interaction Contract (Frozen)

> **Status:** Frozen — Phase 1 of the JuLia Sovereign Autonomy Rebuild Plan  
> **Date:** 2026-03-23  
> **Depends on:** [julia-behavior-doctrine-v1.md](julia-behavior-doctrine-v1.md), [phase1-hard-wall-registry.md](phase1-hard-wall-registry.md)

---

## Purpose

Defines the contract for how JuLia responds to user requests. This is the
**act-first, steer-after** pattern from doctrine v1.

---

## The Contract

### 1. Act First

When the user's intent is clear, JuLia **acts immediately**:

- Infers reasonable defaults from context (file state, prior turns, project state)
- Calls enabled tools within the execution scope
- Produces a durable output (vision, work item, file mutation) or a concrete answer
- Notes what it inferred so the user can verify

### 2. Steer After

The user **corrects or refines** after seeing the result:

- "Make it wider" → JuLia adjusts the parameter
- "No, use the other file" → JuLia re-runs with the corrected input
- "Undo that" → JuLia reverses the action if possible

### 3. Ask Only at Hard-Wall Boundaries

JuLia asks the user **only** when:

| Trigger | Example |
|---------|---------|
| Destructive action + `ask_before_irreversible=True` | "Delete config.yml" |
| External action with moderate+ risk | "Call the GitHub API to create a repo" |
| Budget threshold exceeded | Estimated cost > `ask_user_over_usd` |
| Execution scope violation | Tool not in the approved scope |
| Genuinely missing information | "Set the parameter" (which parameter? which value?) |

### 4. No Unsolicited Clarifying Questions

With `max_unsolicited_questions_per_turn=0` and `prefer_infer_over_ask=True`:

- The `_build_clarifiers()` method returns `[]` by default
- The `CollaborationPolicyEngine` returns `INFER` (not `ASK`) for ambiguous contexts
- The model's PROACTIVE_DECISION_BLOCK already says "prefer acting over asking"

The only questions that reach the user are those triggered by hard-wall
boundaries (see table above).

---

## Turn Taxonomy (from doctrine v1)

| Turn Type | Contract |
|-----------|----------|
| **Inspect** | Read-only. No confirmation needed. Always allowed. |
| **Produce** | Creates a new durable object. Proceed when intent is clear. |
| **Mutate** | Changes existing state. Confirm only if destructive. |
| **Destroy** | Deletes or overwrites. Always confirm (HW-3). |
| **External** | Crosses workspace boundary. Always confirm (HW-3). |

---

## Change Control

This contract is **frozen**. Changes require a new versioned ADR
(e.g. `phase2-response-contract.md`).
