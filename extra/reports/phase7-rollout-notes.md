# Phase 7 Rollout Notes

Date: 2026-03-29
Status: Canonical cutover tightened
Owner: JuLia core team

## What was deleted

- The workspace response-interaction submit path no longer routes through the legacy `/api/agent/respond` query endpoint.
- Frontend rendering no longer depends on response interaction state being nested only inside the generic `annotation` field.
- Proposal and scope cards no longer depend on a synthetic `_type` marker before they can render.
- The embedded React runtime no longer teaches the old `CLARIFY/PROPOSE_TEST/CUSTOM_TEST` marker dialect as the normal product path.

## What replaced it

- Workspace interaction actions now call the dedicated `/api/agent/interactions/apply` and `/api/agent/interactions/continue` routes.
- The chat client now surfaces top-level `response_interaction` and `selection_state` payloads as assistant annotations so the response bar and selection cards actually render.
- Continuation responses from interaction actions are ingested back into the local chat transcript so steering produces a visible next turn instead of disappearing into the background.
- The workspace transcript prefers canonical `public_text` and `public_steps`, with compatibility `response` and `steps` treated as a fallback.
- Plain follow-up chat turns now rebind to the active canvas/work item by default instead of dropping the continuation anchor between turns.
- The Phase 7 release gate now runs the curated Phase 5 behavior lane, targeted runtime integration tests, and the frontend interaction test together through `dev/scripts/phase7_integration_runner.py`.

## What remains platform controlled

- Destructive and external actions still stop at runtime confirmation boundaries.
- Execution scope, tool capability gates, and selection locks remain platform-owned hard walls.
- Work item persistence, response interaction storage, and audit-visible step records remain backend-controlled truth surfaces.
- The response interaction canvas remains schema-driven; the frontend renders the contract, but JuLia does not emit arbitrary UI code.
- `/api/agent/respond` remains available only as a compatibility-facing alias; the canonical product path is `/api/agent/query` plus `/api/agent/interactions/*`.

## Regressions to watch

- Assistant turns that lose the top-level `response_interaction` payload will render as plain text and silently drop the response bar.
- Interaction continues that bypass `continue_response_interaction` will lose persisted state, rehydration, or follow-up transcript visibility.
- Selection-state payload shape changes can hide proposal cards even while the backend still emits correct locks and scopes.
- External-confirmation or destructive-confirmation copy can regress if future turn-intent changes stop classifying those requests before the model plans execution.
