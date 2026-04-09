# Forge Response Bar Remediation Report

Date: 2026-04-08
Status: Investigation complete, remediation plan required
Owner: Forge core runtime

## Executive Summary

Forge is currently split between two interaction models:

- the intended integrated response-bar model
- the older standalone preflight/approval canvas model

That split is the root reason the product still feels wrong.

The system already has:

- a `response_interaction` contract
- a `response_bar` contract
- recommended state
- continuation routes
- preview blocks
- interactable file/program preview events

But the live UI still renders the active interaction as a separate box above the composer, while `response_bar` remains mostly unused metadata. This produces the exact bad feel reported by the user:

- interaction appears as an external control box instead of part of Forge's normal reply surface
- `Forge chooses` vs `I choose` is inconsistent
- `Proceed with agent recommendations` has been partially fixed but still sits in the wrong surface
- approval/preflight copy dominates turns that should feel like guided continuation
- hidden plan/reminder text still leaks through some engine/render paths
- saved conversational memory was previously not stable enough for self-knowledge turns

The core diagnosis is not “missing controls”. It is “wrong surface owns the controls”.

## What The User Expects

The intended product model is:

1. Forge answers in the transcript normally.
2. The next-step interaction surface lives in the same command/response bar region, not in a detached box.
3. If query mode is `I choose`, Forge shows recommended options already filled in, with a clear way to accept Forge's recommendation or modify it.
4. If query mode is `Forge chooses`, Forge uses recommended state automatically and continues without waiting, unless a hard boundary requires approval.
5. File previews, program previews, toggles, forms, and route choices all belong to that same unified continuation surface.
6. Internal plan-mode reminders and synthetic engine narration never appear in user-visible UI.

That is not what the live product currently does.

## Current Failure Set

### 1. Active interaction still renders as a detached external box

The active interaction is still mounted as a standalone card above the composer:

- `dev/frontend/src/components/workspace/AgentChatPanel.tsx:1721-1727`

This is the structural reason the user keeps seeing “some external box thing”. The UI is literally implemented that way.

### 2. `response_bar` exists in data but is not the actual UI surface

The backend already emits `response_bar`:

- `dev/backend/services/agent_service.py:1047-1052`

But the composer/query surface does not consume it as a first-class product primitive:

- `dev/frontend/src/components/workspace/QueryBar.tsx`

So the contract exists, but the surface we discussed is not actually wired.

### 3. Legacy preflight copy still dominates the interaction experience

The backend interaction builder still creates titles and labels such as:

- `Confirm external action`
- `Recommendation`
- `Route`
- `Choose how Forge should approach this request.`

Source:

- `dev/backend/services/agent_service.py:909-950`

This language belongs to the old approval/preflight canvas model, not the integrated response-bar model.

### 4. `Forge chooses` and `I choose` are only partially realized

The query-mode contract was previously split between `agent_choose` and `forge_choose`. That mismatch has been corrected in the runtime paths, but the visible product behavior still does not fully match the intended model because the UI surface itself is wrong.

Current state:

- backend/service/orchestrator now normalize to `forge_choose`
- `Proceed with agent recommendations` now continues execution instead of only applying state
- but the interaction still appears inside the old detached canvas surface

So the behavior is partially fixed while the UX model remains wrong.

### 5. `response_interaction` and `response_bar` are not clearly separated as preflight vs post-execution surfaces

Today one canvas is doing too many jobs:

- approval gate
- manual route steering
- latest workspace preview
- continuation steering

This makes the same UI feel repetitive, generic, and control-plane-heavy.

There is no crisp distinction between:

- preflight steering before action
- post-execution response bar after action

### 6. Interactable preview events exist but are not fully wired into workspace behavior

The response interaction view can emit:

- `ric:open-file`
- `ric:run-program`

Source:

- `dev/frontend/src/components/workspace/ResponseInteractionView.tsx:18-25`

But the workspace did not originally have corresponding listeners. This means the UI can look interactive without actually opening files or running programs in the workspace shell.

### 7. Internal system reminders still leak through at engine/render boundaries

The engine continues to generate synthetic plan-mode/system-reminder text parts:

- `dev/engine/src/session/prompt.ts:1383+`

Frontend sanitization has been added for several user-visible paths, but the fact the user still saw reminder leakage proves sanitization is still incomplete or too downstream. Internal reminder text must be stopped at source or filtered at every visible entry point.

### 8. Forge self-knowledge previously ignored saved conversational memory

This was reproduced by the user with:

1. “I am Jeshwanth”
2. “Do you know my name Forge?”

Forge responded as if it had no memory. The underlying issue was that saved follow-up memory was scoped too narrowly and not consistently carried into normal subsequent turns, while meta fallback logic did not reliably read that memory.

This specific issue has now been fixed in the current working tree:

- `system/kernel/turn_orchestrator.py`
- `agents/implementations/react/runtime_agent.py`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`

## Root Cause Analysis

### Root cause 1. Surface ownership is wrong

The interaction system is still architected as “transcript plus detached interaction card plus composer” instead of “transcript plus integrated response bar/composer surface”.

This is the highest-order product failure.

### Root cause 2. Backend contract and frontend surface drifted apart

The backend has richer response-interaction and response-bar contracts than the frontend currently expresses. That drift produces half-implemented capabilities:

- `recommended_state` exists
- `response_bar` exists
- preview refs exist
- action types exist

But the UI still mostly treats the canvas as a generic steering form.

### Root cause 3. Preflight and post-execution interaction were never split cleanly

The same schema is being used for multiple conceptual phases without enough UI distinction. That leads to the same repetitive blocks appearing for:

- “approve this”
- “choose a route”
- “review latest preview”
- “continue with recommendations”

The result feels like governance chrome instead of a living assistant continuation surface.

### Root cause 4. Internal engine text is still allowed to become user-visible

The engine still creates synthetic reminder/plan text. Sanitization exists, but because it is distributed across render paths, leaks still happen when a new visible surface bypasses or predates that sanitization.

### Root cause 5. Conversation memory was treated as local follow-up state, not session memory

This produced generic self-knowledge responses even after the user explicitly told Forge personal context in-session.

## What Has Already Been Fixed In Working Tree

These are not proposals; they are already implemented in the current workspace:

1. Forge public identity cleanup across core user-visible runtime paths.
2. Meta fallback no longer uses the old `JuLia` copy.
3. `Proceed with agent recommendations` now routes through continuation instead of state-apply only.
4. Query-mode normalization was tightened around `forge_choose`.
5. Synthetic reminder/tool-trace sanitization was added to multiple frontend/backend surfaces.
6. Saved name/self-knowledge memory now persists across turns in the tested paths.

## What Is Still Unfixed

1. The interaction surface is still mounted as a detached box instead of integrated response bar UI.
2. `QueryBar` still does not treat `response_bar` as a first-class rendering/input surface.
3. Backend interaction copy still sounds like control-plane preflight instead of Forge continuation.
4. Preflight and post-execution interaction states are not modeled distinctly enough.
5. File/program interaction events still need full workspace integration.
6. Reminder leakage still needs a stronger source-to-surface containment pass.

## Required Product Decisions

Before implementation, the product contract should be frozen explicitly:

### Decision A. One integrated dock

The active interaction surface should live inside the same dock/composer region as the query bar, not as a detached panel.

### Decision B. Distinct modes

`I choose`

- show recommended controls populated
- show an explicit Forge recommendation CTA
- allow user edits before submit

`Forge chooses`

- auto-apply recommended state and continue immediately
- only pause if a hard approval boundary exists

### Decision C. Distinct phases

Preflight surface:

- only when boundary, approval, or manual steering is truly required before action

Post-execution response bar:

- default continuation surface after action
- previews, files, program actions, refinement toggles, next-step controls

### Decision D. No raw control-plane prose in normal turns

Terms like:

- Recommendation
- Route
- Confirm external action
- Forge paused at a boundary

should only appear when truly necessary and should be rewritten in Forge product voice.

## Remediation Program

### Phase 1. Integrate the interaction surface into the dock

Goal:

- eliminate the detached “external box” feel

Changes:

- move active interaction rendering from standalone card into the command dock
- make `QueryBar` accept and render a dock-level interaction/response-bar payload
- keep transcript focused on conversation, not on control chrome

Target files:

- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/QueryBar.tsx`
- `dev/frontend/src/components/workspace/ResponseInteractionView.tsx`

### Phase 2. Make `response_bar` the real first-class primitive

Goal:

- use the contract that already exists instead of treating it as metadata

Changes:

- render `response_bar` previews and refs directly in the dock
- distinguish response-bar content from full canvas control blocks
- let the dock host previews, file/program quick actions, and continuation affordances

Target files:

- `dev/frontend/src/components/workspace/QueryBar.tsx`
- `dev/frontend/src/types/interaction.ts`
- `dev/frontend/src/lib/api.ts`

### Phase 3. Split preflight from post-execution interaction

Goal:

- stop reusing the same generic canvas for everything

Changes:

- backend builder should emit explicit interaction phase metadata
- preflight should be minimal and only exist when required
- post-execution bar should be the default continuation surface

Target files:

- `dev/backend/services/agent_service.py`
- possibly `system/contracts/response_interaction_v1.py` if schema needs a small additive field

### Phase 4. Wire interactable previews to workspace actions

Goal:

- make file/program previews actually do something useful

Changes:

- add listeners for `ric:open-file` and `ric:run-program`
- connect them to workspace state, runtime files, and program execution surfaces

Target files:

- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/FilesPanel.tsx`
- `dev/frontend/src/components/workspace/ProgramsPanel.tsx`
- `dev/frontend/src/components/workspace/WorkspaceStateContext.tsx`

### Phase 5. Rewrite interaction copy in Forge voice

Goal:

- stop making the dock feel like a compliance widget

Changes:

- replace generic labels like `Recommendation`, `Route`, `Choose how Forge should approach this request`
- use language aligned with product intent and current turn state
- keep approval wording only when required by actual boundary class

Target files:

- `dev/backend/services/agent_service.py`

### Phase 6. Close reminder leakage comprehensively

Goal:

- no internal plan/reminder text in any user-visible surface

Changes:

- identify all engine-generated synthetic reminder text
- prevent persistence/render of those parts where possible
- keep frontend sanitization as defense-in-depth, not the only barrier

Target files:

- `dev/engine/src/session/prompt.ts`
- `dev/frontend/src/components/workspace/*`
- `system/kernel/visibility_firewall.py`

## Test Plan Required

### Backend regressions

1. `Forge chooses` auto-continues for safe turns.
2. `I choose` waits with recommended state prefilled.
3. Approval-required turns still pause correctly.
4. Post-execution preview turns emit response-bar data without forcing old preflight labels.
5. Saved name memory survives into later meta queries.

### Frontend regressions

1. Active interaction renders inside dock/composer region, not detached card.
2. `Proceed with agent recommendations` uses recommended state and continues.
3. `Submit changes` only appears when user modifications or approval/manual mode require it.
4. File preview interaction opens the correct file surface.
5. Program preview interaction triggers the correct execution surface.
6. Hidden `<system-reminder>` and synthetic tool-trace text never render in transcript, follow-up bars, or interaction dock.

### Manual smoke cases

1. “let's make a website of java programming blog” in `Forge chooses`
Expected: Forge starts, and if it pauses, it does so inside the integrated dock surface only.

2. Same prompt in `I choose`
Expected: integrated dock shows recommended route/settings already selected, user can tweak and submit.

3. “I am Jeshwanth” then “do you know my name Forge?”
Expected: Forge answers from session memory.

4. Any plan-mode/follow-up path
Expected: no raw `<system-reminder>` or synthetic tool-call narration visible.

## Highest-Leverage Fix Order

1. Integrate active interaction into the dock/composer region.
2. Make `response_bar` real in the frontend.
3. Split preflight vs post-execution interaction in backend builder.
4. Wire file/program interaction events.
5. Rewrite interaction copy in Forge voice.
6. Finish reminder leak containment.

## Final Diagnosis

Forge is failing here because the repo has the right primitives but the wrong live surface. The product has been talking about a response bar, but the runtime still mostly delivers a preflight canvas. Until the active interaction is absorbed into the dock and `response_bar` becomes the actual continuation primitive, Forge will continue to feel like it is speaking through an external governance widget instead of through its own interface.
