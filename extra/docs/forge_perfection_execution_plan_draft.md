# Forge Perfection Execution Plan — Draft v0

> Superseded historical draft. This file preserves an older plan that predates the final-dev `extra/docs/theplan.md` contract. Do not use it as current product truth for agent names, capability labels, response controls, or phase numbers.

**Purpose:** turn Forge from a strong but uneven governed workspace into a deterministic creation runtime with a visible soul: capture, create, cultivate, verify, persist, and continue.

**Status:** draft for discussion. Do not treat this as final implementation order until the Codex investigation report is returned and Phase 0 is complete.

**Source basis:**

- `plany.md` requires phase-first execution, obvious serial/parallel gates, explicit outputs, clear done criteria, and one model per phase.
- `forge-behavior-audit-answers-latest.md` says Forge is currently more than a chatbot, but its proactive cultivation, rich action visibility, live IRB/resource workflows, runtime reliability, and Forge instinct are uneven.
- `hopeofjulia.md` defines Forge as a governed creation workspace around `capture -> create -> cultivate`, not uncontrolled autonomy.
- `GLANCE.md` says current runtime is Single Agent only; Multi Agent, Advanced Multi Agent, and Super Multi Agent are future/blocked placeholders.
- `Branch · Forge Behavior and Personality.txt` separates agent topology, capability growth, continuation duration, and governance.

---

## 0. My current read

Forge has enough real machinery to become extraordinary: turn capture, files, memory, dynamic tools, tool authority, response envelopes, IRB contracts, action logs, and workspace rails. The issue is not absence of parts. The issue is that behavior is still too prompt-shaped and too invisible.

The plan below is built around this correction:

```text
Agent topology is not intelligence.
Capability mode is not autonomy.
Continuation mode is not agent count.
Governance is not decoration.
IRB is not UI chrome.
Action logs are not internal-only trivia.
```

The product goal is:

```text
Every serious request becomes durable governed work unless the user asks for text only.
Every repeated or missing capability becomes a suggested abstraction.
Every risky action is gated.
Every changed artifact shows planned / attempted / changed / verified / failed / next.
Every agent topology runs the same Forge loop.
```

---

## 1. Discussion questions before freezing this plan

Answer these after you review the plan and after Codex returns the investigation report.

1. **Default behavior for serious intent:** Should Forge automatically create first artifacts for serious ambiguous goals, or should it first show an IRB choice asking permission to create a workspace scaffold?
2. **Default IRB posture:** Should IRB be on by default for all non-trivial creation work, while simple chat remains clean? My recommendation: yes.
3. **Local vs Local & Live default:** Should ordinary users default to `Local`, with abstraction suggestions only, and power users/projects default to `Local & Live`? My recommendation: yes.
4. **Tool cultivation permission:** In `Local & Live`, may Forge create and test harmless project-scoped tools without explicit approval, or should every new tool require a visible approval? My recommendation: auto-create only when network-off, secret-free, project-scoped, safe sample test exists, and action timeline is visible; otherwise ask.
5. **Continuation modes:** Should the first public continuation modes be only `Reply once`, `Continue to checkpoint`, and `Continue until blocked`? My recommendation: yes. Delay `Continue until objective complete` and `Nonstop` until stronger observability exists.
6. **Three public agent labels:** Should public UI expose only `Single Agent`, `Multi Agent`, and `Super Agent`, while `Advanced Multi Agent` remains an internal execution style? My recommendation: yes.
7. **What is “perfect enough” for Single Agent?** My recommendation: Single Agent is not done until it passes the Forge Instinct Gate in Phase 17.
8. **Should old IRB code be repaired or replaced?** My recommendation: keep the `forge_irb_v2` contract if still sound, but rebuild/repair behavior and UX under new browser tests rather than trusting prior reports.
9. **Should action timeline live in transcript, right rail, or both?** My recommendation: compact transcript strip plus detailed Action Log drawer.
10. **How much should Opus decide vs Codex implement?** My recommendation: Opus owns contracts and tradeoffs; GPT-5.5 xhigh Codex owns code, browser verification, tests, and reports.

---

## 2. Non-negotiable Forge laws

These should become product and prompt/controller laws.

### Law 1 — Serious work must become durable work

If the user gives a serious creation/research/build intent, Forge must create or update a durable work object unless the user explicitly asks for a text-only answer.

### Law 2 — Single Agent must already be Forge

Single Agent must support capture, create, cultivate, verify, persist, and continue. Multi Agent must never be used to compensate for a weak Single Agent.

### Law 3 — Action truth must be visible

Every non-trivial turn must show, at minimum:

```text
planned
attempted
changed
verified
failed / blocked
next actions
```

### Law 4 — Cultivation is governed capability growth

Forge should notice missing or repeated capability and suggest a reusable tool/template/workflow. It may create/test only inside the user’s allowed capability mode and governance envelope.

### Law 5 — IRB is the continuation surface

The IRB must expose real actions: continue, verify, create tool, test tool, open artifact, approve/deny, retry, split into agents, and stop. It must not merely decorate the response.

### Law 6 — Agent topology, capability mode, continuation mode, and governance are independent

```text
Agent topology = who coordinates work
Capability mode = whether Forge can grow capability
Continuation mode = how far Forge may proceed
Governance = what is allowed, gated, or blocked
```

### Law 7 — Super Agent requires stricter governance, not looser governance

More power means more auditability, leases, command ownership, priority rules, rejection rules, and conflict handling.

---

# Phase Plan

## Phase 0 — Codex Fresh-Truth Investigation

- **Goal:** Get fresh local/browser/code truth before changing implementation.
- **Includes:** Run the companion Codex investigation file; inspect live localhost, source, tests, IRB, action logs, dynamic tools, memory/session continuity, mission-starter behavior, and multi-agent placeholders; produce one answer report.
- **Excludes:** No feature implementation, broad refactors, visual redesign, or speculative architecture changes.
- **Depends on:** Existing audit and current local checkout.
- **Produces:** `extra/reports/forge-perfection-codex-answers-latest.md` with evidence, commands, browser results, source locations, and phase-risk notes.
- **Done when:** The report answers every question, states what could not be verified, and identifies exact files/tests likely touched by later phases.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 1 — Forge Behavioral Constitution Freeze

- **Goal:** Freeze the product laws and system boundaries before implementation.
- **Includes:** Define the canonical Forge loop; define serious-intent behavior; define text-only exceptions; define action truth states; define Local vs Local & Live cultivation behavior; define IRB responsibility; define Single/Multi/Super public semantics; define blocked autonomy rules.
- **Excludes:** Code changes, UI mockups, dynamic-tool implementation, multi-agent runtime, and test writing.
- **Depends on:** Phase 0.
- **Produces:** `extra/docs/forge-behavioral-constitution.md`.
- **Done when:** The document answers: what Forge must do, what it must not do, when it creates artifacts, when it suggests tools, when it continues, when it asks, and when it blocks.
- **Execution:** Parallel lane `Architecture-A` after Phase 0.
- **Model:** Opus 4.6.

## Phase 2 — Local Runtime Reliability Gate

- **Goal:** Make localhost reliable enough that behavior work is testable.
- **Includes:** Canonical port boot, stale `.next` detection/recovery, backend stall diagnosis after blocked `run_script`, clean health preflight, engine/backend/frontend health checks, durable audit fixture project/session, and browser-test startup wrapper.
- **Excludes:** IRB redesign, action timeline UI, dynamic-tool UX, mission starter, and multi-agent work.
- **Depends on:** Phase 0.
- **Produces:** Stable local dev boot scripts, health-gated browser test harness, regression tests for backend non-stall after denied script execution, and a clean fixture creation command.
- **Done when:** Fresh local workspace boots on the canonical URL, backend stays healthy after denied risky actions, Tools rail can load repeatedly, and browser tests fail fast with actionable health errors.
- **Execution:** Parallel lane `Runtime-Stability` after Phase 0.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 3 — Execution Truth and Continuation Contract

- **Goal:** Freeze the shared contract for action timeline, action logs, public steps, IRB resources, verification state, and next actions.
- **Includes:** Define data shapes for planned/attempted/changed/verified/failed/blocked/next; define response-envelope mapping; define action-log visibility rules; define IRB resource/action semantics; define transcript vs drawer rendering responsibilities; define what gets persisted.
- **Excludes:** Implementation, visual polish, multi-agent contracts, serious mission starter templates, and dynamic-tool promotion logic.
- **Depends on:** Phase 1 and Phase 2.
- **Produces:** `extra/docs/forge-execution-truth-and-continuation-contract.md`.
- **Done when:** Backend, frontend, and model behavior have one stable contract for showing what happened and what can happen next.
- **Execution:** Serial.
- **Model:** Opus 4.6.

## Phase 4 — Execution Truth Implementation

- **Goal:** Make Forge visibly show what happened on every non-trivial turn.
- **Includes:** Backend public-steps/action-log enrichment, frontend compact “What happened” strip, detailed action drawer, artifact-change summaries, verification state badges, failure/block reasons, and tests for file create/edit, tool blocked, dynamic tool test, and Plan-mode mutation denial.
- **Excludes:** New IRB visual design, mission starter, repetition detector, continuation modes beyond current actions, and multi-agent runtime.
- **Depends on:** Phase 3.
- **Produces:** Updated backend/frontend code, tests, and browser proof that the user can see planned/attempted/changed/verified/failed/next.
- **Done when:** A browser prompt that creates/edits a file shows exact artifact changes and verification/block status without requiring the user to inspect raw logs.
- **Execution:** Parallel lane `Truth-Implementation` after Phase 3.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 5 — IRB Visual and Interaction Direction

- **Goal:** Design the IRB as a real continuation control surface, not a decorative response bar.
- **Includes:** Inline IRB layout, composer-dock layout, blocked approval card, resource chips/cards, next-action buttons, choose/fill/submit behavior, action timeline connection, empty/simple states, and interaction copy.
- **Excludes:** Backend implementation, API changes, dynamic-tool behavior, mission starter behavior, and multi-agent UI.
- **Depends on:** Phase 3.
- **Produces:** `extra/docs/forge-irb-perfection-visual-direction.md` with concrete states and component guidance.
- **Done when:** A frontend implementer can build the IRB without guessing how waiting/blocked/continued/resource states should look or behave.
- **Execution:** Parallel lane `IRB-Design` after Phase 3.
- **Model:** Gemini 3.1 Pro.

## Phase 6 — IRB Runtime and Frontend Repair

- **Goal:** Make IRB actually useful, visible, and reliable in browser workflows.
- **Includes:** Ensure canonical `forge_irb_v2` ingestion, inline rendering, composer dock rendering, action dispatch, resource deep-links to Files/Programs/Tools, approval replay, IRB on/off semantics, blocked approval visibility, and complex-work continuation controls.
- **Excludes:** Multi-agent orchestration, new dynamic-tool promotion engine, Nonstop mode, and serious mission starter templates.
- **Depends on:** Phase 4 and Phase 5.
- **Produces:** Repaired IRB components/routes/tests and browser scenarios for simple, complex, resource, approval, and hidden-optional-IRB states.
- **Done when:** Browser tests prove IRB appears when useful, stays hidden when irrelevant, never hides blocked safety approvals, opens resources correctly, and resumes approved work without approval loops.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 7 — Gate A: Visible Workspace Truth Freeze

- **Goal:** Freeze the first product-quality checkpoint before adding more autonomy.
- **Includes:** Integrated browser tests for canonical boot, simple no-tool chat, file create/edit auto-refresh, action timeline, IRB toggle, IRB complex controls, resource chips, approval replay, Plan mutation guard, Build mutation success, Tools rail load, and backend health retention.
- **Excludes:** New feature implementation, multi-agent runtime, and mission-starter behavior.
- **Depends on:** Phase 6.
- **Produces:** `extra/reports/forge-visible-workspace-truth-gate-latest.md`.
- **Done when:** The gate passes locally from a clean boot and can be rerun by another agent without manual ritual.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 8 — Forge Instinct Controller Contract

- **Goal:** Define deterministic behavior for serious intent, missing capability, repeated patterns, verification, and continuation.
- **Includes:** Serious mission starter rules; harmless first-artifact rules; artifact index policy; risk-register policy; next-action IRB policy; missing-capability classification; repetition detection thresholds; Local suggestion vs Local & Live create/test rules; verification-default rules.
- **Excludes:** Implementation, UI layout, multi-agent runtime, and external/network research.
- **Depends on:** Phase 7.
- **Produces:** `extra/docs/forge-instinct-controller-contract.md`.
- **Done when:** The controller contract can turn prompts like “solve cancer,” “process these CSVs,” or “build a simulator” into deterministic first work without relying on model personality alone.
- **Execution:** Serial.
- **Model:** Opus 4.6.

## Phase 9 — Serious Mission Starter Implementation

- **Goal:** Make big ambiguous creation intents become structured durable work.
- **Includes:** Intent classifier or controller hook; mission scaffold artifact creation; `mission_scope.md`, `assumptions.md`, `research_map.md`, `risk_register.md`, `artifact_index.md`, `next_actions.md`; IRB next actions; tests for cancer/research/product/build prompts.
- **Excludes:** Dynamic tool creation, repetition detector, network research, multi-agent delegation, and Nonstop mode.
- **Depends on:** Phase 8.
- **Produces:** Backend/controller/prompt changes and browser proof that serious goals create a useful first workspace scaffold unless the user asks for text only.
- **Done when:** “I want to solve cancer” produces scoped artifacts, explicit assumptions, risk boundaries, and IRB next actions without claiming impossible completion.
- **Execution:** Parallel lane `Mission-Starter` after Phase 8.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 10 — Dynamic Tool Live Flow and Tools Rail Reliability

- **Goal:** Make existing dynamic-tool capability visible, testable, and reliable from chat and UI.
- **Includes:** Chat-created project tool flow, `register_tool -> test_tool -> use_tool` transcript visibility, Tools rail scoped-tool display, New/Edit/Test/Delete for dynamic tools if supported, failure states, action logs, secret redaction, network-off defaults, and browser tests.
- **Excludes:** Repetition detector, package marketplace installs, multi-agent tool delegation, external network tools, and unsafe sandbox expansion.
- **Depends on:** Phase 8.
- **Produces:** Stable dynamic tool create/test/use UX and regression tests.
- **Done when:** A safe CSV/text helper can be created from chat, auto-tested, shown in Tools, used in a follow-up, and deleted/updated safely.
- **Execution:** Parallel lane `Dynamic-Tools` after Phase 8.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 11 — Memory and Session Continuity Proof

- **Goal:** Prove Forge can continue real work across sessions without treating memory as instruction.
- **Includes:** Same-session continuation, new-session same-project continuation, all-project identity memory, saved context notes, memory trace chip, thread fork continuity, `/new` continuity, memory failure warnings, and adversarial memory-as-context tests.
- **Excludes:** New memory architecture, vector search, multi-agent shared memory, and production data migration.
- **Depends on:** Phase 7.
- **Produces:** Browser and backend tests proving scoped continuity behavior.
- **Done when:** A user can create a mission, open a new session, ask Forge to continue, and Forge uses files/memory/session state correctly without stale instruction leakage.
- **Execution:** Parallel lane `Continuity-Proof` after Phase 7.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 12 — IRB and Action UI Polish Pass

- **Goal:** Make the visible workbench feel coherent after the first implementation pass.
- **Includes:** Visual hierarchy, compactness, action strip ergonomics, IRB resource-card clarity, failure/block copy, button grouping, empty states, and accessibility notes.
- **Excludes:** Backend data-shape changes, new controller behavior, dynamic-tool implementation, and multi-agent design.
- **Depends on:** Phase 7.
- **Produces:** `extra/docs/forge-workbench-polish-direction.md`.
- **Done when:** The UI direction makes the user understand “Forge did work here” within seconds.
- **Execution:** Parallel lane `Workbench-UI-Polish` after Phase 7.
- **Model:** Gemini 3.1 Pro.

## Phase 13 — Repetition and Missing-Capability Promotion Implementation

- **Goal:** Make Forge naturally suggest abstractions when it detects repeated manual work or missing capability.
- **Includes:** Lightweight pattern detector over recent turns/action logs; missing-capability detector; promote-to-tool/template/workflow suggestions; Local-mode suggestion-only behavior; Local & Live create/test behavior; IRB approval when needed; regression scenarios for three repeated CSV/text transformations.
- **Excludes:** Store package install marketplace flow, multi-agent delegation, external network capability creation, and unsafe code execution.
- **Depends on:** Phase 9, Phase 10, and Phase 11.
- **Produces:** Controller/prompt/runtime changes and browser tests for repetition-to-abstraction.
- **Done when:** Forge says “I noticed this repeat; I can promote it into a reusable project tool/template/workflow” and follows governance correctly.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 14 — Verification and Self-Correction Loop Implementation

- **Goal:** Make verification a first-class Forge behavior instead of a best-effort tool call.
- **Includes:** Verification summary generation; tool-test integration; safe failure retry; syntax-error fix/rerun loop where allowed; blocked-run truth; artifact verification badges; “not verified” states; tests for code creation, denied run, dynamic tool test failure, and fixed tool rerun.
- **Excludes:** Unsafe local sandbox expansion, long-running compute, external network tests, and multi-agent reviewer loops.
- **Depends on:** Phase 13.
- **Produces:** Runtime/prompt/controller changes and regression tests.
- **Done when:** Forge clearly distinguishes created, attempted, verified, unverified, failed, and blocked across files/programs/tools.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 15 — Continuation Mode Contract

- **Goal:** Define how long Forge may keep working independent of agent topology.
- **Includes:** `Reply once`, `Continue to checkpoint`, `Continue until blocked`, future `Continue until objective complete`, future `Nonstop`; checkpoint semantics; budget/approval rules; stop conditions; status summaries; IRB actions; work-item/action-log persistence.
- **Excludes:** Implementation, multi-agent runtime, Super Agent governance, and background async promises.
- **Depends on:** Phase 14.
- **Produces:** `extra/docs/forge-continuation-mode-contract.md`.
- **Done when:** Continuation is clearly separate from Single/Multi/Super Agent and can be implemented without hidden autonomy creep.
- **Execution:** Serial.
- **Model:** Opus 4.6.

## Phase 16 — Continuation Runtime Implementation

- **Goal:** Let Single Agent continue through governed checkpoints without needing the user to re-explain.
- **Includes:** Continue-to-checkpoint IRB action, continue-until-blocked bounded loop, progress summaries, stop/pause, budget/iteration caps, work-item persistence, action logs, status surface, and browser tests.
- **Excludes:** Objective-complete autonomy, Nonstop, multi-agent delegation, and external long-running jobs.
- **Depends on:** Phase 15.
- **Produces:** Runtime/controller/frontend implementation for continuation modes.
- **Done when:** Single Agent can run a multi-step governed loop, stop at a checkpoint/blocker, summarize what happened, and expose next actions.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 17 — Gate B: Single Agent Forge Instinct Gate

- **Goal:** Prove Single Agent is already a complete Forge creation runtime.
- **Includes:** Full prompt pack: simple text-only answer; serious mission starter; file create/edit; dynamic tool create/test/use; repeated-work promotion; verification failure/self-correction; memory/session continuation; Plan mutation block; Build mutation success; IRB approval replay; continue-to-checkpoint.
- **Excludes:** Multi-agent and Super Agent tests.
- **Depends on:** Phase 16.
- **Produces:** `extra/reports/forge-single-agent-instinct-gate-latest.md`.
- **Done when:** Single Agent passes capture/create/cultivate/verify/persist/continue without manual prompting for each behavior.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 18 — Multi Agent Topology Contract

- **Goal:** Design Multi Agent as delegated specialist work under one responsible parent.
- **Includes:** Parent/child contracts; child permissions; artifact-output requirements; reviewer/verifier roles; conflict resolution; child status; failure retry; command scope; memory/file/tool sharing rules; UI status model.
- **Excludes:** Super Agent multi-parent governance, implementation, and public UI polish.
- **Depends on:** Phase 17.
- **Produces:** `extra/docs/forge-multi-agent-topology-contract.md`.
- **Done when:** Multi Agent is defined as coordination structure, not “smarter mode,” and children cannot exceed parent authority.
- **Execution:** Serial.
- **Model:** Opus 4.6.

## Phase 19 — Multi Agent Runtime Implementation

- **Goal:** Implement basic parent-delegates-to-specialists execution safely.
- **Includes:** Parent planner, child task records, role prompts, artifact outputs, reviewer/verifier child, status display, cancellation, failure handling, permission inheritance, tests for research/backend/frontend/reviewer/verifier patterns.
- **Excludes:** Super Agent, multi-parent command governance, recursive delegation, and unrestricted tool creation by children.
- **Depends on:** Phase 18.
- **Produces:** Working Multi Agent behind controlled feature flag and regression tests.
- **Done when:** Parent can delegate narrow tasks, children produce concrete artifacts, verifier reviews, and parent synthesizes final output with visible action truth.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 20 — Multi Agent UX Direction

- **Goal:** Design how users see and control delegated work without agent theater.
- **Includes:** Parent/child status cards, artifact list, role outputs, verifier output, retry/reassign controls, collapse/expand behavior, and how this fits with IRB/action timeline.
- **Excludes:** Runtime implementation and Super Agent design.
- **Depends on:** Phase 18.
- **Produces:** `extra/docs/forge-multi-agent-ux-direction.md`.
- **Done when:** Multi Agent feels understandable, not like a noisy pile of personas.
- **Execution:** Parallel lane `Multi-Agent-UX` after Phase 18.
- **Model:** Gemini 3.1 Pro.

## Phase 21 — Gate C: Multi Agent Controlled Beta Gate

- **Goal:** Prove Multi Agent adds quality without chaos.
- **Includes:** Browser and backend tests for parent/child permission inheritance, child artifact outputs, verifier behavior, cancellation, retry, status visibility, memory scope, tool scope, and no hidden escalation.
- **Excludes:** Super Agent and Nonstop objective-complete autonomy.
- **Depends on:** Phase 19 and Phase 20.
- **Produces:** `extra/reports/forge-multi-agent-controlled-beta-gate-latest.md`.
- **Done when:** Multi Agent is safe enough for controlled use on selected projects.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 22 — Super Agent Command Governance Contract

- **Goal:** Design Super Agent as a multi-parent command-governed system, not a “maximum power” button.
- **Includes:** Command identity, active owner, authority priority, conflict detection, command expiry, rejection rules, override logs, leases, child capability envelopes, audit requirements, UI safety states, and trust tiers.
- **Excludes:** Implementation, public default exposure, uncontrolled recursive delegation, and external/network autonomy.
- **Depends on:** Phase 21.
- **Produces:** `extra/docs/forge-super-agent-command-governance-contract.md`.
- **Done when:** There is a precise governance protocol for multiple parent agents commanding overlapping children.
- **Execution:** Serial.
- **Model:** Opus 4.6.

## Phase 23 — Super Agent Prototype Implementation

- **Goal:** Build a locked, test-only Super Agent prototype under strict command governance.
- **Includes:** Multi-parent command records, authority checks, conflict handling, command expiry, child rejection path, audit logs, controlled UI status, and adversarial tests.
- **Excludes:** Public launch, unrestricted recursive agents, external network autonomy, and marketplace package agents.
- **Depends on:** Phase 22.
- **Produces:** Feature-flagged Super Agent prototype and governance tests.
- **Done when:** The prototype proves command conflicts are handled safely and every override/rejection is auditable.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

## Phase 24 — Final Forge Beta Perfection Gate

- **Goal:** Combine all stabilized behavior into a release-grade verification gate.
- **Includes:** Runtime health, workspace boot, action truth, IRB, mission starter, cultivation, repetition promotion, verification, memory continuity, continuation, Single Agent gate, Multi Agent gate if enabled, security/adversarial tests, release docs, and updated `GLANCE.md`.
- **Excludes:** New feature work and unfrozen design changes.
- **Depends on:** Phase 23 if Super Agent prototype is included; otherwise Phase 21.
- **Produces:** `extra/reports/forge-perfection-beta-gate-latest.md`, updated docs, and a clear pass/fail release decision.
- **Done when:** The gate can be run from clean checkout and produces stable, repeatable evidence that Forge behaves like a governed creation workspace.
- **Execution:** Serial.
- **Model:** GPT-5.5 xhigh Codex.

---

# How to execute it

## Strict serial gates

Run these in order:

```text
Phase 0
Gate: fresh truth report exists

Phase 1 + Phase 2 may run in parallel after Phase 0
Gate: behavioral constitution frozen and local runtime reliable

Phase 3
Gate: execution truth / continuation contract frozen

Phase 4 + Phase 5 may run in parallel after Phase 3
Phase 6
Phase 7
Gate A: visible workspace truth frozen

Phase 8
Gate: Forge instinct controller contract frozen

Phase 9 + Phase 10 + Phase 11 + Phase 12 may run in parallel if file ownership is kept clean
Phase 13
Phase 14
Phase 15
Phase 16
Phase 17
Gate B: Single Agent Forge instinct proven

Phase 18
Phase 19 + Phase 20 may run in parallel after Phase 18
Phase 21
Gate C: Multi Agent controlled beta proven

Phase 22
Phase 23
Phase 24
```

## Parallel blocks

### Parallel block after Phase 0

```text
Phase 1 — Opus 4.6 — behavioral constitution
Phase 2 — GPT-5.5 xhigh Codex — runtime reliability
```

These can run together because one defines behavior and the other stabilizes the local stack.

### Parallel block after Phase 3

```text
Phase 4 — GPT-5.5 xhigh Codex — execution truth implementation
Phase 5 — Gemini 3.1 Pro — IRB visual/interaction direction
```

These can run together because Phase 3 freezes the shared contract first.

### Parallel block after Phase 8

```text
Phase 9  — GPT-5.5 xhigh Codex — serious mission starter
Phase 10 — GPT-5.5 xhigh Codex — dynamic tool live flow
Phase 11 — GPT-5.5 xhigh Codex — memory/session continuity proof
Phase 12 — Gemini 3.1 Pro — workbench polish direction
```

Run these together only if Codex agents are assigned non-overlapping file ownership. If the Phase 0 report shows heavy overlap in `react_loop.py`, `prompt_builder.py`, or `observation_handler.py`, serialize Phase 9 and Phase 10.

### Parallel block after Phase 18

```text
Phase 19 — GPT-5.5 xhigh Codex — Multi Agent runtime
Phase 20 — Gemini 3.1 Pro — Multi Agent UX direction
```

This is safe only after the Multi Agent topology contract is frozen.

## Model assignment summary

Use **Opus 4.6** for:

```text
Phase 1
Phase 3
Phase 8
Phase 15
Phase 18
Phase 22
```

Use **GPT-5.5 xhigh Codex** for:

```text
Phase 0
Phase 2
Phase 4
Phase 6
Phase 7
Phase 9
Phase 10
Phase 11
Phase 13
Phase 14
Phase 16
Phase 17
Phase 19
Phase 21
Phase 23
Phase 24
```

Use **Gemini 3.1 Pro** for:

```text
Phase 5
Phase 12
Phase 20
```

If Gemini is unavailable, use Opus 4.6 for visual direction and keep GPT-5.5 xhigh Codex for implementation.

---

# Suggested immediate next step

Submit `forge_codex_perfection_investigation_request.md` to GPT-5.5 xhigh Codex. When its report returns, use it to revise this plan before starting Phase 1/2.
