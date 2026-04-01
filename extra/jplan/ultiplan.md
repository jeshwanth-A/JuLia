# JuLia Unified Execution Plan

Status: Active source of truth
Owner: JuLia core team
Historical inputs:
- `extra/docs/julia.md`
- `extra/plans/gpt54-research-brief.md`
- `extra/plans/gptrespone.md`

Current repo state:

- Run `A` from the previous split has already been executed.
- Keep the useful parts of that work.
- Do not continue following the deleted split plans.
- Use this file from now on.

---

## 0) Mission

Turn JuLia into a workspace-native operator that can inspect, make, organize, explain, and safely persist work without being micromanaged.

JuLia is not a generic chatbot.
JuLia is a runtime where visions, work items, views, files, and tools collaborate.

The bigger picture remains intact:

- stronger JuLia identity
- better tool and vision collaboration
- trustworthy output contracts
- deeper autonomy later
- compute/store expansion later
- richer frontend/view system later

---

## 1) Final JuLia Object Model

These are the 5 primary JuLia object types.

### 1. Vision

The main JuLia data-bearing object.

A vision may be:

- text
- image
- video
- 3D model
- environment
- simulation
- interactive UI content
- structured mixed content

Notes:

- a vision is reusable and attachable
- a stored vision appears in the Visions area
- not every vision must be stored permanently in Visions
- a vision may be backed by one or more files

### 2. Work Item

The agent-written workspace/chat object.

A work item may:

- contain text
- contain or reference one or more visions
- reference files, tools, actions, clarifications, plans, controls, or results
- be temporary or session-scoped

Notes:

- chat output is not a first-class ontology object on its own
- the transport/envelope may still be a message in code, but the product object is a work item
- a work item is not automatically a stored vision
- a work item may later be promoted or snapshotted into a stored vision when needed

### 3. View

The full frontend/workspace presentation and state layer.

View includes:

- layout
- panels
- camera
- render mode
- selection/focus
- overlays
- viewport state
- session/sidebar visibility
- other frontend state affecting how the workspace is presented

Notes:

- preview overlays are part of the view system
- saved views are a persisted subtype of view
- view is broader than only camera state

### 4. File

A path-backed object on disk.

Examples:

- tool source files
- generated reports
- code files
- exports
- uploaded files
- config files

Notes:

- files can back visions, tools, and work items
- not every file is a vision

### 5. Tool

An executable capability/action surface.

Tools may be:

- system tools
- vision tools
- store-installed tools
- user-created tools

Notes:

- tools are visible, configurable, attachable, and favorite-able in the UI where appropriate
- tools may be backed by files

---

## 2) Core Relationship Rules

- A work item can contain or present visions.
- A work item is not automatically stored in the Visions section.
- A view presents visions, work items, tools, and files inside the frontend.
- A file may back a vision, a tool, or a work item.
- A tool may produce files, visions, work items, or view changes.
- A stored vision should have durable metadata and a stable identity.
- A saved view should have durable metadata and a stable identity.

---

## 3) Non-Negotiable Runtime Rules

- [x] Keep canonical roots from `extra/docs/julia.md`.
- [x] Keep compatibility with current `visions` storage during transition.
- [x] Permission, tool exposure, backend API exposure, UI exposure, and confirmation policy must remain separate layers.
- [x] JuLia may say `created`, `saved`, `imported`, `promoted`, or `updated` only after durable commit + machine-readable record.
- [x] Every important action must be traceable through an action log.
- [x] Work item / vision / file / tool / view vocabulary must stay distinct.
- [x] `view` means the workspace presentation/state layer, not only camera state.
- [x] Heavy frontend/view redesign is a separate phase from backend/runtime contract work.
- [x] Do not one-shot the whole transformation.

---

## 4) What Run A Already Did

Run `A` already improved:

- JuLia identity in prompts
- capability prompt structure
- initiative policy direction
- output-discipline direction

But Run `A` also introduced ontology drift:

- `asset` was pushed into the shared vocabulary
- `artifact` was used where JuLia wants a simpler work-surface concept
- `response` was treated too strongly as chat output only
- `view` was defined too narrowly
- UI copy started moving toward `Visions (Assets)`

So the next phase must correct and lock JuLia's actual ontology before deeper work continues.

---

## 5) Classification Defaults

Use these defaults unless a tool or user explicitly says otherwise.

### Vision by default

- generated images
- generated video
- generated 3D models
- environments
- simulations
- reusable reference captures
- rich interactive outputs intentionally meant to be reused as JuLia content

These may also have backing files.

### File by default

- PDFs
- reports
- exports
- code files
- config files
- generated documents
- tool source files

These may be promoted to visions later if needed.

### Work Item by default

- agent chat/workspace output
- intermediate plans
- clarifications
- action/result cards
- temporary structured interactive output

Work items may embed visions and reference files/tools/actions.

### View by default

- saved layout state
- saved camera state
- sidebar/session visibility state
- panel arrangement
- render/display state

### Important rules

- not every file becomes a vision
- not every work item becomes a stored vision
- explicit `promote_to_vision` must exist
- explicit attach semantics must exist for files and visions

---

## 6) User-Facing Shell Model

### Right side

User-facing shell may use `Files` as the simple outer label if desired.

Inside that resource area, the important resource groups are:

- `Visions`
- `Tools`

Requirements:

- both support favorites where appropriate
- both support right-click/context actions where appropriate
- both support drag/drop into the query bar
- both should feel visually consistent

### Settings and Store

`Settings` and `Store` should not permanently consume the main right resource strip.

Preferred model:

- open as overlays, drawers, or auxiliary surfaces

### Left side

The left side is part of the view system and should support:

- collapsible sidebar
- session/navigation improvements
- coherent layout behavior

---

## 7) Runtime Backbone Contracts To Add

These schema names are the ones to use from now on.

- `capability_matrix_v1`
- `confirmation_policy_v1`
- `work_item_record_v1`
- `vision_record_v1`
- `action_log_v1`
- `saved_view_v1`

Keep compatibility aliases shallow and temporary only if necessary.

---

## 8) Phase Order

Execute in this exact order:

1. `P0` - Post-Run-A ontology correction
2. `P1` - Runtime backbone: capability, confirmation, work item, vision, action log
3. `P2` - Files + visions + tools resource model
4. `P3` - View backend/state model + sync fixes
5. `P4` - Frontend view phase 1: right resource area
6. `P5` - Frontend view phase 2: left sidebar, work items, activity, layout polish
7. `P6` - Hardening, migration, tests, docs
8. `P7` - Optional compute/store/autonomy expansion

Do not skip `P0`.

---

## 9) Phase P0 - Post-Run-A Ontology Correction

Owner lane: GPT-5.4 xhigh
Risk: Low
Reason: Fix shared terms before deeper schemas spread

### Goals

- [ ] keep Run A prompt structure and identity improvements
- [ ] correct shared vocabulary to match JuLia's real model
- [ ] undo shallow copy changes that point the product in the wrong direction

### Required changes

- [ ] update `system/contracts.py`
- [ ] update prompt vocabulary in `agents/implementations/react/runtime_agent.py`
- [ ] update affected tests in `dev/tests/test_phase1_contracts.py`
- [ ] remove or undo `Visions (Assets)` wording in `dev/frontend/src/components/workspace/ContextPanel.tsx`

### Vocabulary lock after P0

- [ ] `vision` = primary JuLia content/data object
- [ ] `work_item` = agent-written workspace/chat object
- [ ] `view` = workspace presentation/state layer
- [ ] `file` = path-backed object
- [ ] `tool` = executable capability

### Exit criteria

- [ ] no shared runtime contract still uses `asset` as the preferred primary JuLia noun
- [ ] no shared runtime contract still uses `artifact` as the preferred work-surface noun
- [ ] view definition matches JuLia's broader meaning

---

## 10) Phase P1 - Runtime Backbone

Owner lane: GPT-5.4 xhigh
Risk: Medium
Reason: This is the trust foundation for everything else

### Goals

- [ ] add `capability_matrix_v1`
- [ ] add `confirmation_policy_v1`
- [ ] add `work_item_record_v1`
- [ ] add `vision_record_v1`
- [ ] add `action_log_v1`
- [ ] define `saved_view_v1` placeholder or base contract if full persistence lands later

### Mandatory separation

- [ ] permission
- [ ] tool exposure
- [ ] backend API exposure
- [ ] UI exposure
- [ ] confirmation/risk policy

These must be separate layers, not one blended flag system.

### Tool return discipline

Start with high-value built-ins:

- [ ] `write_file`
- [ ] `fetch_reference`
- [ ] `generate_image`
- [ ] `generate_model`
- [ ] `export_model`
- [ ] `run_script` must at least log the action even if no durable output is produced

### Output truth contract

JuLia may claim completion only if:

- [ ] durable write or durable metadata commit completed
- [ ] a machine-readable record exists
- [ ] storage reference is known
- [ ] output type is known
- [ ] action log entry exists

### API exposure

Add stable backend surfaces for:

- [ ] capability matrix read
- [ ] confirmation policy read
- [ ] action log read
- [ ] work item lookup/list as needed
- [ ] vision lookup/list as needed

### Exit criteria

- [ ] important actions are inspectable
- [ ] later frontend phases have stable truth to render
- [ ] JuLia can report exactly what happened and where it landed

---

## 11) Phase P2 - Files + Visions + Tools Resource Model

Owner lane: GPT-5.4 xhigh
Risk: Medium

### Goals

- [ ] add `user/profiles/local/files/` as the canonical durable file root
- [ ] keep compatibility with current storage during transition
- [ ] formalize file <-> vision <-> tool relationships
- [ ] complete the core vision lifecycle

### Vision lifecycle

Minimum required vision operations:

- [ ] create/import/generate
- [ ] list/read/inspect
- [ ] update metadata
- [ ] favorite/pin
- [ ] delete or soft delete
- [ ] `promote_to_vision`

### Vision metadata

At minimum support:

- [ ] title
- [ ] description/notes
- [ ] tags
- [ ] role
- [ ] preview/thumbnail reference
- [ ] favorite/pin state
- [ ] archive or retention status if implemented

### File model

- [ ] ordinary generated files have a defined landing rule
- [ ] reports/exports/code/docs remain file-first by default
- [ ] explicit promotion path from file -> vision exists
- [ ] files and visions can both be attached to the query bar

### Tool model

- [ ] tool metadata should support favorites/configure/right-click consistently with visions where sensible
- [ ] keep tool subtype separation (`vision`, `system`, etc.)
- [ ] define how tool attachments behave in query flow

### Attachment contract

- [ ] `@` attach semantics for files
- [ ] `@` attach semantics for visions
- [ ] drag/drop semantics for files
- [ ] drag/drop semantics for visions
- [ ] tool attachment/reference semantics

### Exit criteria

- [ ] files, visions, and tools have a coherent resource contract
- [ ] backend behavior supports the future right resource area cleanly

---

## 12) Phase P3 - View Backend / State Model / Sync Fixes

Owner lane: GPT-5.4 xhigh
Risk: Medium

### Goals

- [ ] make backend/state contracts match JuLia's broad meaning of `view`
- [ ] define what is live transient view state vs saved persistent view state
- [ ] add canonical source-of-truth for view-affecting settings

### View contract

- [ ] broaden beyond camera-only state
- [ ] include layout/panels/sidebar/viewport/render state where appropriate
- [ ] define persistence boundaries

### Saved views

- [ ] persist saved views under `user/profiles/local/state/views/`
- [ ] create/read/update/delete saved views
- [ ] restore/apply saved views
- [ ] expose view actions through backend and agent tools where appropriate

### State sync fixes

Bundle view/settings coherence bugs here, including:

- [ ] reasoning toggle changes should reflect in settings correctly
- [ ] view-affecting toggles should not drift from canonical settings state
- [ ] panel state should remain coherent across surfaces

### Exit criteria

- [ ] view means the right thing in JuLia at runtime
- [ ] sync bugs have a canonical source-of-truth model
- [ ] frontend redesign can rely on stable contracts

---

## 13) Phase P4 - Frontend View Phase 1: Right Resource Area

Owner lane: Gemini 3.1 Pro
Risk: Medium
Depends on: P1-P3 being stable enough to render from

### Goals

- [ ] redesign the right resource area
- [ ] keep the resource interaction model coherent

### Desired outcome

- [ ] user-facing outer shell may be `Files` for simplicity
- [ ] inside it, resources are clearly subdivided into `Visions` and `Tools`
- [ ] visions and tools support favorites consistently where appropriate
- [ ] visions and tools support right-click/context actions consistently where appropriate
- [ ] visions and tools support drag/drop into the query bar
- [ ] icons and interaction patterns feel consistent

### Settings and Store treatment

- [ ] `Settings` opens as an overlay/drawer/aux surface
- [ ] `Store` opens as an overlay/drawer/aux surface
- [ ] they do not permanently occupy the main right resource strip

### Exit criteria

- [ ] right side feels like one coherent resource system
- [ ] users can work with visions and tools without confusion

---

## 14) Phase P5 - Frontend View Phase 2: Left Sidebar, Work Items, Activity, Layout Polish

Owner lane: Gemini 3.1 Pro
Risk: Medium
Depends on: P1-P3

### Goals

- [ ] improve session/navigation flow
- [ ] improve work item rendering and activity visibility
- [ ] improve layout coherence

### Desired outcome

- [ ] collapsible left sidebar for sessions/navigation
- [ ] better session UX
- [ ] work items render clearly in the main workspace/chat surface
- [ ] result cards/activity surfaces reflect backend truth cleanly
- [ ] settings and active view controls stay in sync
- [ ] workspace layout feels intentional rather than patched together

### Activity and truth surfaces

- [ ] render action/status results clearly
- [ ] show what was created/updated and where it landed
- [ ] expose activity log UX without making raw terminal the primary UI

### Exit criteria

- [ ] left sidebar is collapsible and coherent
- [ ] work items feel first-class
- [ ] layout/view state feels unified
- [ ] settings and active controls stay in sync

---

## 15) Phase P6 - Hardening, Migration, Tests, Docs

Owner lane: GPT-5.4 xhigh
Risk: Medium

### Goals

- [ ] add migration sentinel(s)
- [ ] stabilize compatibility behavior
- [ ] add tests for the final ontology and flows
- [ ] update docs

### Required tests

- [ ] work item / vision / file / tool / view classification
- [ ] output truth contract
- [ ] confirmation boundaries
- [ ] file <-> vision promotion rules
- [ ] action log correctness
- [ ] saved view persistence
- [ ] state sync rules
- [ ] migration safety and idempotency
- [ ] attachment/drag-drop contract behavior where testable

### Docs

- [ ] update `README.md`
- [ ] update `extra/docs/julia.md`
- [ ] document the new runtime model if needed

### Exit criteria

- [ ] the model is documented
- [ ] migrations are safe
- [ ] key runtime flows are verified

---

## 16) Phase P7 - Optional Expansion

Owner lane: GPT-5.4 xhigh
Risk: High
Do this only after P0-P6 are stable.

### Goals

- [ ] compute-backed long-running work
- [ ] store-installed capability expansion
- [ ] richer autonomous loops
- [ ] simulations/environments that still land in the same vision/work_item/file/view/tool model

### Requirements

- [ ] stop/resume/cancel model
- [ ] budget/risk visibility
- [ ] human checkpoints for destructive or external work
- [ ] outputs still obey the same truth and logging contracts

---

## 17) Execution Rules

### Rule 1

Do not execute phases out of order.

### Rule 2

Do not let backend/runtime phases invent frontend-only models.

### Rule 3

Do not let frontend/view phases redefine backend truth.

### Rule 4

Do not start P4/P5 until P1-P3 contracts are stable enough.

### Rule 5

Do not silently apply outputs from any old background run that follow deleted plan vocabulary.
Review them against this file first.

---

## 18) How To Execute With AI Runs

### GPT-5.4 xhigh phases

Use GPT-5.4 xhigh for:

- `P0`
- `P1`
- `P2`
- `P3`
- `P6`
- `P7` later if desired

### Gemini 3.1 Pro phases

Use Gemini 3.1 Pro for:

- `P4`
- `P5`

### Prompt rule for every run

Tell the model to execute only one phase.

Required instructions for each run:

- execute only phase `<PHASE>` from `extra/plans/ultiplan.md`
- preserve the object model and rules in this plan
- do not start later phases
- keep compatibility unless this phase explicitly changes it
- at the end, report:
  - changed files
  - schema/API changes
  - migrations added
  - tests run
  - unresolved risks

### Recommended order to execute

1. `P0` with GPT-5.4 xhigh
2. review and merge
3. `P1` with GPT-5.4 xhigh
4. review and merge
5. `P2` with GPT-5.4 xhigh
6. review and merge
7. `P3` with GPT-5.4 xhigh
8. review and merge
9. `P4` with Gemini 3.1 Pro
10. review and merge
11. `P5` with Gemini 3.1 Pro
12. review and merge
13. `P6` with GPT-5.4 xhigh
14. review and merge
15. `P7` later if still wanted

If you want speed over safety, the only safe compression is:

- combine `P1` + `P2` only if the run keeps schema names frozen and does not spill into frontend work

Do not combine:

- `P0` with anything else
- `P3` with heavy frontend redesign
- `P6` with feature-building phases

---

## 19) Immediate Next Action

The next phase is:

- `P0` - Post-Run-A ontology correction

Do that before any deeper backend phase.

---

## 20) Short Recommendation

This is the one plan to follow now.

The core idea is simple:

- correct Run A's ontology drift
- build runtime truth first
- normalize files/visions/tools next
- fix view/backend state next
- do the heavy frontend/view work after backend truth is stable
- harden and test before pushing autonomy further
