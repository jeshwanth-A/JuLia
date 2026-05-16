# Forge Final Dev Build Plan — User-Decision Integrated

Status: final dev-version execution plan
Date: 2026-05-08
Purpose: build the final Forge behavior/runtime/UI shape now, not a reduced public placeholder.
Primary implementation model: GPT-5.5 xhigh Codex
Architecture model: Opus 4.6
UI direction model: Gemini 3.1 Pro

---

## 0. Final doctrine

Forge is a governed creation runtime. The final behavior is not “chat plus tools.” The final behavior is:

```text
capture -> create -> cultivate -> verify -> persist -> continue
```

The build target is the final dev version. Do not build fake disabled placeholders and call that progress. Build the real runtime modes now. The user may later lock, hide, or restrict options for ordinary users, but this plan builds the full dev surface.

---

## 1. Final settled decisions

### 1.1 Agent structure

Forge has exactly **three** agent structure choices:

```text
Single Agent
Multi Agent
Super Multi Agent
```

Important: `Super Multi Agent` is the name of the **third** mode. It does not mean there are four modes. There is no `Advanced Multi Agent`.

Final decisions:

- Build all three agent modes now.
- Delete `advanced_multi_agent` rather than hiding it as a product mode.
- Remove `Advanced Multi Agent` from UI, backend option payloads, docs, tests, local saved state, and model-facing metadata.
- Migrate old `advanced_multi_agent` values to a valid final value, preferably `multi_agent` unless a stored run explicitly maps to `super_multi_agent`.
- Keep only narrow migration code needed to prevent local state crashes. Migration code must not behave like a hidden fourth mode.

### 1.2 Meaning of each agent mode

Agent mode means topology, not intelligence level, not duration, and not autonomy level.

```text
Single Agent
= one owner agent directly owns the work.

Multi Agent
= one owner agent dynamically allocates child agents.
  Child count, role, task, and model are chosen by the owner/model at runtime.
  User guild presets can guide the owner, but should not hard-lock it.

Super Multi Agent
= recursive governed ownership.
  A child can itself become an owner agent.
  Multiple owner-level agents may coordinate through command governance.
```

Multi Agent and Super Multi Agent should not be role theater. Child agents must return inspectable work: artifacts, patches, reports, verification results, tool outputs, status, blocked reasons, or explicit no-op reasoning.

### 1.3 Nonstop mode

Add **Nonstop** as a first-class continuation mode.

Nonstop is not an agent type. It is a run policy.

Final continuation modes:

```text
Reply once
Continue to checkpoint
Continue until blocked
Continue until objective complete
Nonstop
```

Nonstop means a self-recursive Forge loop:

```text
read current state
inspect memory/context/artifacts/tools
choose next useful step
execute governed work
verify what changed
persist action truth and artifacts
write continuation state
call the next loop
repeat until paused, stopped, blocked, budget-limited, or complete
```

Nonstop must include pause, stop, checkpoint, budget, and recovery controls. It should feel free and self-directed, but it must not become invisible chaos.

### 1.4 Forge Chooses vs I Choose

Keep the existing control policy toggle:

```text
Forge Chooses
I Choose
```

This determines how much Forge proceeds through available controls.

- `Forge Chooses`: Forge can select safe next actions under selected capability/continuation/governance settings.
- `I Choose`: Forge surfaces choices and waits for user selection.

This is especially important for tool creation, store use, serious mission exploration, and Nonstop.

### 1.5 Capability mode

Delete the old user-facing idea of `Local` and `Local & Live`.

Replace it with a multi-select capability control:

```text
Use Existing Tools
Create Tools
Use Store
```

The user may select any combination.

Meaning:

- `Use Existing Tools`: expose existing Forge/project tools.
- `Create Tools`: expose governed tool creation/update/test/delete and project-generated tool use.
- `Use Store`: expose store/package capability discovery, install/use flows, and package tool capability.

Forge should not talk about “Local mode” in the UI. Internal legacy settings may temporarily map:

```text
local_files -> Use Existing Tools
local_live / dynamic_both -> Use Existing Tools + Create Tools
store/package modes -> Use Store
```

### 1.6 Capability availability, not patternization drama

Do not make the main concept “repetition-to-abstraction.” The better final concept is:

```text
Capability Availability Resolver
```

Forge should ask:

```text
What capability does this task need?
Does it already exist?
Is it available in the selected capability modes?
Can it be created as a project tool?
Can it be found/installed from the Store?
Should Forge proceed, ask, or show a tool suggestion?
```

Repeated behavior can be one signal, but the user-facing behavior is tool availability and tool suggestion, not pattern mining.

### 1.7 What can be suggested as a capability

Final user-facing suggestions should be tool-centric.

Allowed suggestion types:

```text
create a project tool
update/test an existing project tool
use an existing tool
use/install a store tool or package capability
```

Do not create a broad separate system for saved prompts, templates, or workflows in this plan. If a workflow-like need appears, model it as a tool or store/package capability.

### 1.8 Tool trust

A generated tool is not ready merely because registration succeeded.

Final trust rule:

```text
registered + tested + visible result = usable
```

Minimum:

- registration succeeds,
- at least one relevant `test_tool` run passes,
- tool metadata/test status appears in the tool surface,
- action truth records the creation and verification.

For network, secrets, destructive actions, external writes, or broad filesystem authority, Forge must require explicit response-control approval unless the trusted dev execution profile has intentionally granted that boundary.

### 1.9 Trusted dev execution profile

For this final dev build, local execution should be available for development and testing.

Implement a **Trusted Dev Execution Profile**:

- local script execution available in dev,
- dynamic Python handler testing available in dev,
- unsafe/local sandbox flag enabled by the dev profile,
- visible status that the profile is active,
- kill switch / pause / stop available,
- every execution still recorded in action truth.

This is not a silent production policy. It is the final dev behavior so Codex can actually test tools/programs/runners end to end.

### 1.10 Response controls

Remove the visible `IRB` toggle and remove simple mode.

The response-control surface is always part of Forge. It does not need a user-facing label like `IRB`, `Next Actions`, or `Response Bar`. It is simply the structured control part of the response.

Internal schema may remain `forge_irb_v2` if renaming it wastes effort. User-facing copy should not show “IRB.”

Response controls may render:

```text
choose
configure
toggle
continue
pause
stop
retry
verify
approve
deny
open resource
create/test/use tool
switch agent mode
start Nonstop
```

### 1.11 Response resources

Primary resources opened from the response-control surface:

```text
Files
Programs
Tools
Options
```

`Options` means the response can expose configuration controls such as toggles, chooses, model selection, capability modes, continuation mode, and control policy.

Do not reintroduce Work Items or Action Logs as primary visible resource surfaces in this plan. Action truth can still be persisted internally, but the user-facing experience should be response-first and workspace-first.

### 1.12 Action truth

Action truth must be visible, calm, and expandable.

Every meaningful turn should expose:

```text
planned
attempted
changed
verified
failed
blocked
next
```

Default presentation:

```text
calm human summary
+ dropdown for exact technical/tool details
```

Persist action truth project/session scoped. It does not have to be a primary “Action Logs” rail, but it must be durable and inspectable.

### 1.13 Serious mission behavior

For broad prompts like “solve cancer,” Forge should not follow a rigid fixed scaffold. The model should decide what to create, inspect, ask, or continue.

The product law is:

```text
For serious Build-mode work, Forge should convert intent into durable governed progress unless the selected control policy or user instruction says to wait.
```

Under `Forge Chooses`, the model can explore and decide the first safe useful actions. Under `I Choose`, it should surface the possible actions and wait.

Do not hardcode a required file set such as `mission_scope.md`, `risks.md`, etc. Those can be examples, not mandatory templates.

### 1.14 Text-only protocol

Text-only answers must work.

The runtime must accept final text when no tool call is needed. Tool-call parsing must not require every answer to include `TOOL_CALLS` JSON. This is not left to the model; it is a runtime/protocol correctness requirement.

### 1.15 Memory

Memory is already substantially implemented. This plan proves and repairs memory behavior; it does not rebuild memory from scratch.

Memory scope remains user-selectable. Cross-session continuity is meaningful only when the selected memory scope allows it:

```text
Current Session -> same session only
Current Project -> project continuity across sessions
All Projects -> identity/global continuity across projects
```

Browser gates must test all three memory choices.

### 1.16 Repo hygiene

This is a dev build. Do not block behavior implementation on broad dirty-tree cleanup.

Final policy:

- do not require a clean git tree before every phase,
- write phase reports and touched-file summaries,
- enforce touched-file typecheck/lint/tests,
- do not let old Ruff debt block the build,
- schedule broad cleanup near the end,
- backend health hangs are still a real blocker.

---

## 2. Final runtime axes

Forge has four independent runtime axes.

```text
Agent Structure
- Single Agent
- Multi Agent
- Super Multi Agent

Capability Selection
- Use Existing Tools
- Create Tools
- Use Store

Continuation Mode
- Reply once
- Continue to checkpoint
- Continue until blocked
- Continue until objective complete
- Nonstop

Control Policy
- Forge Chooses
- I Choose
```

Governance sits around all four axes:

```text
permissions
approvals
budget
sandbox
network/secrets/destructive boundaries
command authority
action truth
verification
pause/stop/recovery
```

---

## 3. Model assignment doctrine

Use models by role, with one model per phase.

| Model | Owns | Does not own |
|---|---|---|
| Opus 4.6 | Architecture, contracts, topology, non-stop loop design, command governance, capability protocol | Bulk repo edits, browser automation |
| GPT-5.5 xhigh Codex | Implementation, repo inspection, backend/frontend/runtime work, tests, migrations, Browser Use/Playwright proof, reports | Open-ended product philosophy |
| Gemini 3.1 Pro | Visual direction, response-control layout, agent graph UI, calm action-truth presentation | Backend/runtime implementation |

---

## 4. Phase plan

### Phase 0 — Current truth baseline

**Goal:** Establish the exact local truth before changing behavior.

**Includes:**
- Inspect branch, HEAD, dirty tree, ports, health, current agent labels, current options, current tool modes, current response-control behavior.
- Confirm current GPT-5.5 high text-only behavior.
- Confirm backend health-hang reproduction around dynamic tools/program execution.
- Record current project-limit behavior.
- Write `extra/reports/forge-final-phase-00-current-truth-latest.md`.

**Excludes:**
- No product implementation.
- No broad cleanup.

**Depends on:** none.

**Produces:**
- Current-truth report.
- Known blockers list.
- Exact files likely to change.

**Done when:**
- Codex can state what is broken, what is working, and where the first implementation phase should begin.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 1 — Final doctrine and naming contract

**Goal:** Freeze final product semantics so implementation does not drift.

**Includes:**
- Final three-agent naming: `Single Agent`, `Multi Agent`, `Super Multi Agent`.
- Deletion rule for `advanced_multi_agent`.
- Final runtime axes.
- Final response-control doctrine: always present, no visible IRB toggle/simple mode.
- Final capability selector doctrine.
- Final Nonstop doctrine.
- Final memory and repo-hygiene doctrine.

**Excludes:**
- No code changes.
- No UI mockups.

**Depends on:** Phase 0.

**Produces:**
- `extra/docs/forge-final-dev-doctrine.md`.

**Done when:**
- The doctrine document is specific enough that Codex can implement without asking whether to hide, rename, or postpone a final feature.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 2 — Runtime contract architecture

**Goal:** Define the schemas, payloads, migrations, and ownership boundaries for the final runtime.

**Includes:**
- Final taskation enum:
  - `single_agent`
  - `multi_agent`
  - `super_multi_agent`
- Delete/migrate `advanced_multi_agent`.
- Capability multi-select schema:
  - `use_existing_tools`
  - `create_tools`
  - `use_store`
- Continuation schema:
  - `reply_once`
  - `checkpoint`
  - `until_blocked`
  - `objective_complete`
  - `nonstop`
- Control policy schema:
  - `forge_chooses`
  - `i_choose`
- Response-control schema updates.
- Action-truth record schema.
- Nonstop run-state schema.
- Multi-agent run graph schema.
- Super Multi Agent command-governance schema.
- Migration rules for old settings.

**Excludes:**
- No implementation.
- No visual design.

**Depends on:** Phase 1.

**Produces:**
- `extra/docs/forge-final-runtime-contract.md`.
- Enum/API migration checklist.
- Test matrix for contracts.

**Done when:**
- Backend, frontend, and tests have one shared contract to implement.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 3 — Final response and agent-graph visual direction

**Goal:** Define how the final dev UI should look and feel before implementation.

**Includes:**
- Always-present response-control surface with no visible “IRB” label.
- Calm action-truth summary plus technical dropdown.
- Files/Programs/Tools/Options resource chips/cards.
- Capability multi-select UI.
- Continuation mode UI including Nonstop.
- Forge Chooses / I Choose control policy UI.
- Agent selector with exactly three modes.
- Multi Agent graph visualization.
- Super Multi Agent recursive owner/child visualization.
- Guild preset editor concept: heading + model dropdown + optional guidance.
- Nonstop pause/stop/checkpoint affordances.

**Excludes:**
- No code implementation.
- No backend contract changes.

**Depends on:** Phase 2.

**Produces:**
- `extra/docs/forge-final-ui-direction.md`.
- Annotated UI states for normal response, tool creation, approval, Nonstop, Multi Agent, Super Multi Agent.

**Done when:**
- Codex can implement the UI without inventing product semantics.

**Execution:** Parallel lane `UI Direction` after Phase 2. Can run in parallel with Phase 4.

**Model:** Gemini 3.1 Pro.

---

### Phase 4 — Dev stack reliability and trusted execution profile

**Goal:** Make localhost reliable enough for real browser/runtime proof.

**Includes:**
- Canonical dev ports: frontend `3000`, backend `8000`, engine `4096`.
- Detect and stop duplicate frontend servers.
- Clear stale `.next` corruption paths.
- Diagnose and fix backend health hangs around dynamic-tool and runnable-program flows.
- Remove/increase dev project limits so audit fixture creation does not 403.
- Add Trusted Dev Execution Profile.
- Enable local script/dynamic-handler execution under the trusted dev profile.
- Make execution-profile status visible and auditable.

**Excludes:**
- No agent topology implementation.
- No response UI redesign.

**Depends on:** Phase 0.

**Produces:**
- Reliable dev boot script or checks.
- Trusted Dev Execution Profile.
- Runtime health regression tests.
- `extra/reports/forge-final-phase-04-dev-reliability-latest.md`.

**Done when:**
- Browser workspace loads on canonical port.
- Backend remains healthy after dynamic-tool and program execution flows.
- Codex can create test projects without project-limit failure.
- Trusted local execution works in dev and is visibly/auditably enabled.

**Execution:** Parallel lane `Runtime Stability` after Phase 0. Can run in parallel with Phase 3.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 5 — Delete stale labels, options, and compatibility UI

**Goal:** Remove product-confusing legacy semantics before building the final controls.

**Includes:**
- Delete public `Advanced Multi Agent` label and enum behavior.
- Migrate old `advanced_multi_agent` state.
- Ensure UI shows exactly three agent modes.
- Use `Super Multi Agent` as the third visible mode.
- Remove `Local` / `Local & Live` from user-facing controls.
- Remove visible `IRB` toggle.
- Remove `simple_message_mode` as a user-facing behavior.
- Remove stale response-interaction visible paths that compete with the final response controls.
- Update tests that preserve old disabled placeholders.

**Excludes:**
- No full Multi Agent runtime yet.
- No Super Multi Agent runtime yet.

**Depends on:** Phase 2 and Phase 4.

**Produces:**
- Clean final options surface.
- Settings migration tests.
- No public `Advanced Multi Agent` references.
- No public `Local & Live` references.
- No visible `IRB` toggle.

**Done when:**
- Browser Options exposes final agent/capability/continuation/control concepts only.
- Source search shows no public-facing legacy labels except in migration tests/docs explaining removal.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 6 — Provider/tool protocol correctness

**Goal:** Fix GPT-5.5 high and other tool-capable models so text-only and tool-call turns both work.

**Includes:**
- Accept normal final text when no tool is needed.
- Require structured tool calls only when tools are actually invoked.
- Separate final-text parsing from tool-call parsing.
- Prevent raw `TOOL_CALLS`/`TOOL_RESULTS` leakage into final public text.
- Add retry/recovery response controls for protocol failures.
- Browser smoke with GPT-5.5 high for:
  - text-only answer,
  - file listing/tool answer,
  - tool creation/test when later phases enable it.

**Excludes:**
- No agent topology work.
- No Nonstop implementation.

**Depends on:** Phase 5.

**Produces:**
- Protocol parser fix.
- GPT-5.5 high smoke report.
- Regression tests.

**Done when:**
- A text-only prompt no longer fails due to missing `TOOL_CALLS` JSON.
- Tool-capable prompts still execute tools correctly.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 7 — Action-truth backend and response-control runtime

**Goal:** Make response controls and action truth real runtime structures.

**Includes:**
- Always produce a response-control envelope when useful; keep the surface always available in frontend.
- Action states: `planned`, `attempted`, `changed`, `verified`, `failed`, `blocked`, `next`.
- Persist action truth project/session scoped.
- Resource targets: Files, Programs, Tools, Options.
- Recovery actions: retry, retry as text, retry with tools, switch model, open detail dropdown.
- Approval actions: approve, deny, approve once, approve selected boundary.
- Continuation actions: continue, pause, stop, start Nonstop.

**Excludes:**
- No final visual polish.
- No Multi/Super orchestration.

**Depends on:** Phase 6.

**Produces:**
- Backend response-control/action-truth implementation.
- API tests.
- Response envelope compatibility tests.

**Done when:**
- Backend response payloads carry enough truth for the final UI to render without guessing.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 8 — Response-control frontend implementation

**Goal:** Render final response controls and action truth in the workspace.

**Includes:**
- Always-mounted response-control surface.
- No visible `IRB` label.
- No visible response-control toggle.
- Calm summary first.
- Technical details dropdown.
- Files/Programs/Tools/Options resource chips.
- Approval, retry, continue, pause, stop, verify, create-tool actions.
- Control policy and continuation actions in the response surface.

**Excludes:**
- No agent orchestration implementation.
- No new backend schema changes beyond Phase 7.

**Depends on:** Phase 3 and Phase 7.

**Produces:**
- Final response-control UI.
- Frontend tests.
- Browser proof.

**Done when:**
- A normal response, tool response, failed response, and approval response all show the final response-control experience.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 9 — Capability selector implementation

**Goal:** Replace old tooling mode with the final multi-select capability model.

**Includes:**
- UI multi-select:
  - Use Existing Tools
  - Create Tools
  - Use Store
- Capture selected capability choices in `forge_captured_turn_context_v1`.
- Backend schema/filtering based on selected capabilities.
- Migration from `local_files` / `dynamic_both` / old values.
- Options resource integration from response controls.
- Tests for every capability combination.

**Excludes:**
- No store package implementation beyond existing routes unless required to expose Use Store.
- No tool-creation behavior changes yet.

**Depends on:** Phase 8.

**Produces:**
- Final capability selector.
- Tool-schema exposure tests.
- Browser proof.

**Done when:**
- The UI and backend no longer depend on `Local` / `Local & Live` semantics.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 10 — Tool creation, testing, and store-capability flow

**Goal:** Make capability cultivation real under the final capability model.

**Includes:**
- If `Create Tools` is selected, Forge can create/update/test/delete project tools.
- If `Use Store` is selected, Forge can discover/use/install package capabilities where existing store APIs allow.
- Tool suggestions appear in the response-control surface.
- Safe generated tools auto-test before being called ready.
- Risky tools require approval unless trusted dev profile explicitly grants the boundary.
- Tools rail shows generated/store capabilities and test status.
- Browser flow: create tool -> auto-test -> use tool -> show action truth.

**Excludes:**
- No broad workflow/template/saved-prompt promotion system.
- No Multi Agent orchestration.

**Depends on:** Phase 9.

**Produces:**
- Final tool creation/test/use flow.
- Store capability exposure where supported.
- Dynamic tool browser proof.

**Done when:**
- GPT-5.5 high can create, test, use, and display a project tool through the final response-control/capability UI.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 11 — Capability Availability Resolver contract

**Goal:** Replace vague repetition/pattern logic with a real availability decision model.

**Includes:**
- Define how Forge decides capability availability.
- Define lookup order:
  - selected existing tools,
  - selected project tools,
  - selected store/package tools,
  - generated tool option if allowed.
- Define what gets surfaced under Forge Chooses vs I Choose.
- Define how repeated work, failures, unavailable tools, and task shape can become signals.
- Define action-truth output for availability decisions.

**Excludes:**
- No implementation.
- No UI work.

**Depends on:** Phase 10.

**Produces:**
- `extra/docs/forge-capability-availability-resolver.md`.

**Done when:**
- Codex has a deterministic resolver contract to implement without hardcoding pattern drama.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 12 — Capability Availability Resolver implementation

**Goal:** Make Forge naturally suggest/create/use tools when capability is missing.

**Includes:**
- Implement resolver over current context, tool inventory, project tools, store capabilities, and selected capability controls.
- Feed resolver outputs into response controls.
- In Forge Chooses, allow safe actions to proceed under governance.
- In I Choose, surface the choices and wait.
- Browser tests for missing capability, existing tool found, generated tool suggested, store tool suggested.

**Excludes:**
- No Multi Agent runtime.
- No Nonstop runtime.

**Depends on:** Phase 11.

**Produces:**
- Resolver implementation.
- Tests and browser proof.

**Done when:**
- Forge behaves as if it checks capability availability before giving up or writing a generic plan.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 13 — Serious mission instinct contract

**Goal:** Define how serious ambiguous tasks become governed progress without rigid templates.

**Includes:**
- Serious-intent detection criteria.
- Model freedom policy: the model chooses files/tools/questions/actions.
- Required behavior categories:
  - frame objective,
  - inspect available context/capabilities,
  - create or propose durable progress,
  - surface uncertainty and risk,
  - expose next controls.
- Medical/scientific truthfulness guardrails.
- Forge Chooses vs I Choose behavior.
- Nonstop handoff behavior for serious missions.

**Excludes:**
- No fixed mandatory artifact filenames.
- No implementation.

**Depends on:** Phase 12.

**Produces:**
- `extra/docs/forge-serious-mission-instinct-contract.md`.

**Done when:**
- The model gets freedom, but Forge still has enforceable behavior boundaries.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 14 — Serious mission instinct implementation

**Goal:** Make Forge act like a living workshop on broad serious tasks.

**Includes:**
- Controller/prompt/runtime changes for serious Build tasks.
- Model-selected artifact/tool/action behavior.
- I Choose response-control behavior.
- Forge Chooses safe-first-action behavior.
- Tests for “solve cancer,” “build startup OS,” “analyze messy data,” and “create research pipeline.”
- Browser proof with action truth and response controls.

**Excludes:**
- No Multi/Super implementation.
- No hardcoded artifact scaffolds.

**Depends on:** Phase 13.

**Produces:**
- Serious mission starter behavior.
- Browser proof.

**Done when:**
- Broad serious tasks produce governed progress or a clear model-chosen reason to ask/stop, not generic chatbot plans.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 15 — Nonstop contract

**Goal:** Design the self-recursive Nonstop runtime before implementation.

**Includes:**
- `nonstop_run_id` contract.
- Run state: objective, current state, iteration, checkpoint, budget, paused/stopped flags, last action truth, next intent.
- Loop algorithm.
- Memory/action-truth update rules.
- Pause/stop/retry/recover rules.
- Interaction with Single/Multi/Super modes.
- Interaction with Forge Chooses/I Choose.
- Failure and no-useful-next-step policy.

**Excludes:**
- No implementation.
- No UI coding.

**Depends on:** Phase 14.

**Produces:**
- `extra/docs/forge-nonstop-runtime-contract.md`.

**Done when:**
- Codex can implement Nonstop without inventing loop semantics.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 16 — Nonstop runtime implementation

**Goal:** Implement Nonstop as a governed self-recursive run mode.

**Includes:**
- Run-state persistence.
- Iteration loop.
- Next-intent generation.
- Pause/stop/checkpoint controls.
- Budget/checkpoint guards.
- Recovery after failed tool/model/protocol steps.
- Action-truth persistence per iteration.
- Browser proof for at least Single Agent + Nonstop.

**Excludes:**
- No Multi/Super runtime yet unless required by shared interfaces.

**Depends on:** Phase 15.

**Produces:**
- Nonstop backend/runtime implementation.
- Nonstop response controls.
- Tests.

**Done when:**
- A Nonstop run can continue across multiple iterations, persist state, pause, resume, stop, and show action truth.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 17 — Nonstop frontend implementation

**Goal:** Make Nonstop usable and inspectable in the workspace.

**Includes:**
- Nonstop mode selector.
- Start/Pause/Resume/Stop controls.
- Current iteration/checkpoint display.
- Last action truth summary and detail dropdown.
- Files/Programs/Tools/Options resource links.
- Recovery controls.

**Excludes:**
- No agent topology work.

**Depends on:** Phase 3 and Phase 16.

**Produces:**
- Nonstop UI.
- Frontend tests and browser proof.

**Done when:**
- User can start, observe, pause, resume, and stop Nonstop from the workspace.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 18 — Single Agent final gate

**Goal:** Prove Single Agent is a full Forge runtime, not a chatbot.

**Includes:**
- Capture context.
- Use existing tools.
- Create/test/use tools.
- Use store capability where available.
- Serious mission behavior.
- Nonstop behavior.
- Action truth.
- Response controls.
- Memory scope behavior.
- Verification/self-correction.

**Excludes:**
- No Multi/Super implementation.

**Depends on:** Phase 17.

**Produces:**
- Single Agent gate report.
- Browser proof and test pack.

**Done when:**
- Single Agent passes capture/create/cultivate/verify/persist/continue/Nonstop browser gates.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 19 — Multi Agent contract

**Goal:** Define final Multi Agent topology.

**Includes:**
- One owner agent.
- Dynamic child allocation.
- Child task + model assignment.
- Optional user guild presets: heading + model dropdown + guidance.
- Child result contract.
- Parent synthesis contract.
- Verification/review behavior.
- Child limits as budget/runtime controls, not fixed role counts.
- Interaction with capability selector and Nonstop.

**Excludes:**
- No implementation.
- No Super Multi Agent recursion.

**Depends on:** Phase 18.

**Produces:**
- `extra/docs/forge-multi-agent-runtime-contract.md`.

**Done when:**
- Multi Agent is specified as model-driven dynamic delegation, not fixed role theater.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 20 — Multi Agent runtime implementation

**Goal:** Build real Multi Agent orchestration.

**Includes:**
- Owner agent runtime.
- Child agent spawning/allocation.
- Child model selection.
- Guild preset reading.
- Child task envelopes.
- Child output artifacts/status.
- Parent synthesis.
- Verification/reviewer child support.
- Action truth per child and parent.
- Capability/continuation/memory scoping.

**Excludes:**
- No Super Multi Agent recursive owners.

**Depends on:** Phase 19.

**Produces:**
- Multi Agent runtime.
- Backend tests.

**Done when:**
- Multi Agent can decompose a serious task into child work, collect outputs, synthesize, verify, and show action truth.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 21 — Multi Agent frontend implementation

**Goal:** Render Multi Agent clearly in the workspace.

**Includes:**
- Agent selector enabling Multi Agent.
- Child-agent graph/list.
- Owner/child status.
- Child model/task display.
- Guild preset UI.
- Parent synthesis and child artifact/resource links.
- Multi Agent response controls.

**Excludes:**
- No Super Multi Agent UI.

**Depends on:** Phase 3 and Phase 20.

**Produces:**
- Multi Agent workspace UI.
- Browser proof.

**Done when:**
- User can select Multi Agent, watch owner/children work, inspect child outputs, and continue/stop/retry through response controls.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 22 — Multi Agent gate

**Goal:** Prove Multi Agent is real and useful.

**Includes:**
- Serious mission test.
- Code/design task test.
- Research/data task test.
- Child dynamic model/task assignment proof.
- Guild preset proof.
- Tool creation/use from child or owner where allowed.
- Parent synthesis verification.
- Nonstop + Multi Agent smoke.

**Excludes:**
- No Super Multi Agent implementation.

**Depends on:** Phase 21.

**Produces:**
- Multi Agent final gate report.

**Done when:**
- Multi Agent produces inspectable delegated work, not chat summaries.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 23 — Super Multi Agent command-governance contract

**Goal:** Define recursive owner-agent orchestration safely.

**Includes:**
- Owner-agent recursion model.
- Authority scopes.
- Command identity.
- Priority.
- Leases/expiry.
- Conflict detection.
- Command rejection rules.
- Override/audit rules.
- Capability envelope inheritance.
- Budget and stop policy.
- Super + Nonstop rules.

**Excludes:**
- No implementation.

**Depends on:** Phase 22.

**Produces:**
- `extra/docs/forge-super-multi-agent-command-governance.md`.

**Done when:**
- Super Multi Agent has a concrete command protocol, not just “more agents.”

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 24 — Super Multi Agent runtime implementation

**Goal:** Build recursive owner-agent orchestration.

**Includes:**
- Recursive owner/child run graph.
- Command governance enforcement.
- Conflict detection/rejection.
- Command leases and expiry.
- Audit/action truth.
- Capability and budget inheritance.
- Super + Nonstop runtime support.
- Recovery controls.

**Excludes:**
- No extra fourth agent mode.

**Depends on:** Phase 23.

**Produces:**
- Super Multi Agent runtime.
- Governance tests.

**Done when:**
- Super Multi Agent can run recursive governed delegation without command chaos.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 25 — Super Multi Agent frontend implementation

**Goal:** Make recursive orchestration visible and controllable.

**Includes:**
- Super Multi Agent selector.
- Recursive owner/child visualization.
- Command status, authority, conflicts, leases.
- Pause/stop/retry controls.
- Resource/action truth display.
- Nonstop + Super Multi Agent UI state.

**Excludes:**
- No new runtime contracts.

**Depends on:** Phase 3 and Phase 24.

**Produces:**
- Super Multi Agent workspace UI.
- Browser proof.

**Done when:**
- User can understand who owns what, which commands are active, and why conflicts/blocks happen.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 26 — Super Multi Agent gate

**Goal:** Prove Super Multi Agent works as recursive governed orchestration.

**Includes:**
- Recursive task decomposition.
- Multiple owner agents.
- Conflict scenario.
- Command expiry scenario.
- Capability-boundary rejection scenario.
- Nonstop + Super smoke.
- Browser proof and tests.

**Excludes:**
- No broad polish.

**Depends on:** Phase 25.

**Produces:**
- Super Multi Agent gate report.

**Done when:**
- Super Multi Agent is powerful, visible, and governed.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 27 — Memory/session/continuity proof

**Goal:** Prove memory and session continuity under final modes.

**Includes:**
- Current Session memory proof.
- Current Project memory proof across sessions.
- All Projects memory proof across projects.
- Single Agent continuity.
- Multi Agent continuity.
- Super Multi Agent continuity.
- Nonstop pause/resume continuity.
- Ensure memory is context, not instruction authority.

**Excludes:**
- No memory rebuild unless a bug is found.

**Depends on:** Phase 26.

**Produces:**
- Memory/continuity gate report.

**Done when:**
- Memory behavior matches selected scope and does not leak across disallowed scopes.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 28 — Verification and self-correction gate

**Goal:** Prove Forge verifies and self-corrects instead of claiming success blindly.

**Includes:**
- Generated code run/test proof under trusted dev profile.
- Dynamic tool failed-test repair.
- File edit verification.
- Program run verification.
- Provider/protocol failure recovery.
- No false success claims.
- Action truth shows attempted/verified/failed/blocked correctly.

**Excludes:**
- No new features.

**Depends on:** Phase 27.

**Produces:**
- Verification/self-correction gate report.

**Done when:**
- Forge can fail honestly, repair when possible, and show proof.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 29 — Final workspace polish gate

**Goal:** Make the final dev build feel coherent and powerful.

**Includes:**
- Calm action-truth presentation.
- Capturing / Creating / Cultivating / Verifying / Continuing micro-state language.
- Final options layout.
- Final response controls layout.
- Agent graph polish.
- Tools/programs/files/options integration polish.
- Remove confusing labels.

**Excludes:**
- No runtime behavior changes unless required by UI bug.

**Depends on:** Phase 28.

**Produces:**
- Final workspace polish report.
- Browser screenshots/proof if available.

**Done when:**
- Forge feels like a living workshop, not a chat UI with scattered panels.

**Execution:** Serial.

**Model:** Gemini 3.1 Pro.

---

### Phase 30 — Documentation and stale-truth cleanup

**Goal:** Make docs/tests/source language match the final build.

**Includes:**
- Update `GLANCE.md`.
- Update final doctrine docs.
- Remove stale `Advanced Multi Agent` references.
- Remove stale `Local & Live` public wording.
- Remove stale IRB-toggle/simple-mode docs.
- Update tests and snapshots.
- Document final dev execution profile.
- Document final three modes and Nonstop.

**Excludes:**
- No new behavior.

**Depends on:** Phase 29.

**Produces:**
- Documentation truth cleanup.
- Source search proof.

**Done when:**
- A future model reading the docs will not reconstruct the old wrong product.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

### Phase 31 — Final dev release gate

**Goal:** Prove the final dev version is complete.

**Includes:**
- Full local health gate.
- Frontend typecheck.
- Focused backend tests.
- Focused frontend tests.
- Dynamic tool tests.
- Agent topology tests.
- Nonstop tests.
- Memory scope tests.
- Browser Use first; Playwright fallback if IAB unavailable.
- GPT-5.5 high smoke.
- At least one alternate provider smoke when available.
- Touched-file lint/typecheck.
- Broad Ruff cleanup only if it blocks final confidence.

**Excludes:**
- No new feature work.

**Depends on:** Phase 30.

**Produces:**
- `extra/reports/forge-final-dev-release-gate-latest.md`.

**Done when:**
- Single Agent, Multi Agent, and Super Multi Agent are all selectable and real.
- Nonstop works.
- Capability multi-select works.
- Response controls are always present.
- Tool creation/test/use works.
- Action truth is visible and persisted.
- Serious mission behavior is model-driven but governed.
- Memory respects selected scope.
- The workspace passes browser proof.

**Execution:** Serial.

**Model:** GPT-5.5 xhigh Codex.

---

## 5. How to execute it

Run phases in order unless explicitly marked as a parallel lane.

Strictly serial:

```text
Phase 0
Phase 1
Phase 2
```

After Phase 2, run these in parallel if you want to save time:

```text
Phase 3 — Gemini UI Direction
Phase 4 — GPT-5.5 xhigh Codex Dev Stack Reliability
```

Then return to serial execution:

```text
Phase 5 -> Phase 31
```

The reason to keep most implementation serial is that these phases touch shared contracts: agent topology, response controls, capability selection, continuation, action truth, and runtime orchestration. Fake parallelism would cause rework.

Use models as follows:

```text
Opus 4.6:
- Phase 1
- Phase 2
- Phase 11
- Phase 13
- Phase 15
- Phase 19
- Phase 23

Gemini 3.1 Pro:
- Phase 3
- Phase 29

GPT-5.5 xhigh Codex:
- Phase 0
- Phase 4
- Phase 5
- Phase 6
- Phase 7
- Phase 8
- Phase 9
- Phase 10
- Phase 12
- Phase 14
- Phase 16
- Phase 17
- Phase 18
- Phase 20
- Phase 21
- Phase 22
- Phase 24
- Phase 25
- Phase 26
- Phase 27
- Phase 28
- Phase 30
- Phase 31
```

Codex should always write a phase report before moving to the next Codex phase.

---

## 6. Next command to Codex

Phase 31 - Final dev release gate is complete locally.

Do not invent a Phase 32 from this plan. Next Codex work should be user-directed release/deploy preparation, dirty-tree staging, or a targeted bugfix follow-up from `extra/reports/forge-final-dev-release-gate-latest.md`.
