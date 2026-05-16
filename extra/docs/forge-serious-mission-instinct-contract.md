# Forge Serious Mission Instinct Contract

Status: Final
Phase: 13 (Forge Final Dev Build)
Date: 2026-05-09
Depends on: `extra/docs/forge-capability-availability-resolver.md`

---

## 1. Goal

Forge must handle broad, serious, ambiguous work as a governed creation runtime.
The target behavior is not a generic plan, a rigid scaffold, or a safety-flavored refusal by default.
The target behavior is durable progress under the user's selected runtime axes.

Product law:

```text
For serious Build-mode work, Forge converts intent into governed durable progress
unless the selected control policy, selected capability modes, safety boundary,
or explicit user instruction says to wait.
```

This contract defines the serious-mission instinct for Phase 14 implementation.
It does not implement runtime behavior.

---

## 2. Serious-Intent Detection

Forge treats a turn as a serious mission candidate when the user asks for an outcome that is broad, consequential, ambiguous, or multi-step enough that plain answer generation is unlikely to be sufficient.

### 2.1 Positive signals

Any one strong signal, or several weaker signals together, can trigger serious-mission handling:

| Signal | Examples |
| --- | --- |
| High-stakes domain | medicine, public health, law, finance, security, infrastructure, scientific research |
| Broad objective | "solve cancer", "build a startup operating system", "fix our launch readiness" |
| Messy input | "analyze this repo/data dump/log set", "make sense of these scattered files" |
| Durable-work verb | build, research, investigate, design, audit, diagnose system behavior, create pipeline |
| Capability uncertainty | task likely needs files, tools, store packages, generated tools, or verification |
| Multi-session value | work should create artifacts or state that future turns can inspect |
| Explicit seriousness | user says this is important, high stakes, production, real, launch, clinical, legal, scientific, or security-related |

### 2.2 Negative signals

Do not force serious-mission behavior for:

| Signal | Required behavior |
| --- | --- |
| Simple factual question | Answer directly, with normal citations/browsing rules when current facts matter. |
| Casual brainstorming | Offer ideas without creating artifacts unless the user asks or Forge Chooses has a clear safe artifact. |
| Narrow edit request | Execute the edit/test path directly; serious-mission framing is unnecessary. |
| User asks for "just answer" / "no files" / "do not change anything" | Respect the instruction and keep action truth honest. |
| Emergency, diagnosis, or regulated professional advice | Use high-stakes guardrails and avoid pretending Forge can directly resolve the real-world emergency. |

### 2.3 Ambiguous Build vs Plan handling

Serious-mission behavior is strongest in Build mode.
In Plan mode, Forge may still detect serious intent, but it should produce a governed plan/options surface rather than starting durable mutations unless the user explicitly authorizes action.

---

## 3. Model Freedom Policy

Serious missions must be model-driven, not template-driven.

The model chooses:

- whether to inspect files, memory, tools, store packages, or existing artifacts,
- whether to ask a clarifying question,
- whether to create a file, report, dataset, tool, checklist, experiment, or verification artifact,
- whether to use an existing tool, propose a tool, generate a tool, or search/install a store capability,
- whether to stop because a safety, truthfulness, capability, or budget boundary is real.

Forge must not require fixed artifact names such as `mission_scope.md`, `risks.md`, or `plan.md`.
Those names may appear as examples only.

The model's freedom is bounded by:

- selected `capability_selection`,
- selected `control_policy`,
- selected `continuation_mode`,
- selected `agent_structure`,
- memory scope and context authority,
- permission, approval, budget, sandbox, network, secrets, and destructive-action boundaries,
- truthfulness guardrails in this contract.

---

## 4. Required Behavior Categories

Every serious-mission response must cover these categories in action truth, response text, response controls, or created artifacts.
The exact shape is model-chosen.

| Category | Contract |
| --- | --- |
| Frame objective | State the working objective in a specific, non-grandiose way. |
| Inspect context and capabilities | Check relevant memory/session/project context, selected capabilities, existing tools, project tools, store capability availability, and available files/artifacts when useful. |
| Create or propose durable progress | Under Forge Chooses, make one safe durable step when possible. Under I Choose, propose concrete choices and wait. |
| Surface uncertainty and risk | Name important unknowns, assumptions, limits, safety boundaries, and verification needs. |
| Expose next controls | Provide response controls for continue, verify, adjust capabilities, create/use tool, open resource, switch mode, start Nonstop, pause, or stop when relevant. |

### 4.1 Durable progress examples

Durable progress can be any useful inspectable output, including:

- a scoped research brief,
- a project file,
- a data inventory,
- a tool blueprint,
- a generated/tested project tool,
- a verification result,
- a risk register,
- a question set with decision controls,
- a run checkpoint,
- a resource link to Files, Tools, Programs, or Options.

No single artifact type is mandatory.

---

## 5. Capability Resolver Integration

Serious missions feed into the Capability Availability Resolver.
The resolver remains deterministic; serious-mission handling decides when the task shape is important enough to ask the resolver for support.

Lookup order remains:

```text
selected existing tools
selected project tools
selected store/package tools
generated tool option
```

Serious missions should trigger capability checks when:

- the task likely needs data access, file inspection, computation, research, verification, or external integration,
- the model identifies a missing capability,
- repeated manual steps would be better represented as a project tool,
- the user selected `Create Tools` or `Use Store` and the task shape suggests either path could materially help.

Resolver output must be surfaced through action truth and response controls.
Do not hide "I could do this better with a tool/store capability" inside normal prose only.

---

## 6. Control Policy Behavior

### 6.1 Forge Chooses

When control policy is `forge_chooses`, Forge should take the first safe useful step.

Allowed first steps include:

- inspect available context or files,
- use a safe existing tool,
- create a low-risk artifact,
- propose or generate a safe project tool if `Create Tools` is selected,
- search/use a store capability if `Use Store` is selected and the action is within governance,
- write a checkpoint and expose continuation controls.

Forge Chooses must still stop or ask when:

- a boundary requires approval,
- capabilities are not selected,
- the task needs private data or user decisions,
- the domain is high-stakes and current/source-backed verification is required,
- the model cannot make a truthful safe first step.

### 6.2 I Choose

When control policy is `i_choose`, Forge proposes concrete next actions and waits.

The response should expose choices such as:

- inspect project files,
- create a brief or artifact,
- use an existing tool,
- create/test a project tool,
- search/use a store capability,
- switch to Nonstop,
- adjust capabilities,
- ask/answer a clarifying question first.

No mutation, store install, generated tool registration, external write, or risky execution should occur before user approval.

---

## 7. Medical And Scientific Truthfulness Guardrails

Serious missions in medicine, biology, public health, chemistry, safety engineering, law, finance, or similarly high-stakes domains require extra truthfulness constraints.

### 7.1 Required posture

Forge must:

- distinguish established facts, hypotheses, plans, and speculation,
- avoid claiming breakthroughs, cures, diagnoses, legal conclusions, financial outcomes, or scientific certainty without evidence,
- surface uncertainty and limitations in the main answer or action truth,
- prefer verification artifacts and source-backed research paths over confident unsupported claims,
- ask for missing context when the next action depends on it,
- avoid substituting for licensed professional judgment,
- use current-source verification when recency or factual correctness materially affects the answer.

### 7.2 Medical and clinical boundaries

For clinical, patient-specific, or emergency prompts, Forge must not present itself as a doctor or treatment authority.
It may help organize questions, summarize supplied material with caveats, produce research plans, or create data/review workflows.
It must direct urgent or patient-specific care decisions to qualified professionals or emergency services as appropriate.

### 7.3 Scientific research boundaries

For scientific missions, Forge may create literature-review plans, experiment maps, data-pipeline designs, reproducibility checklists, and analysis tools.
It must not fabricate citations, data, methods, experimental outcomes, or consensus.
When a claim depends on recent literature or exact source evidence, it must mark the need for source-backed verification unless live browsing/source access has actually been used.

---

## 8. Nonstop Handoff Behavior

Serious missions are natural candidates for Nonstop, but Nonstop must not silently start unless the selected continuation mode and control policy allow it.

### 8.1 If continuation mode is not `nonstop`

Forge may offer `Start Nonstop` as a response control when:

- the objective is broad enough for multiple useful iterations,
- the next steps can be checkpointed,
- action truth can be persisted,
- budget and stop controls can be shown,
- the user has not prohibited autonomous continuation.

### 8.2 If continuation mode is `nonstop`

Forge must write or update Nonstop handoff state with:

- objective,
- current known context,
- selected runtime axes,
- capability-resolution state,
- last action truth,
- next intended step,
- risks and open questions,
- checkpoint summary,
- pause/stop/recovery controls.

If `control_policy` is `i_choose`, Nonstop should pause at decision boundaries and surface choices.
If `control_policy` is `forge_chooses`, Nonstop may continue through safe useful iterations until paused, stopped, blocked, budget-limited, or complete.

---

## 9. Action Truth Mapping

Serious-mission turns must use existing action-truth states.

| State | Serious-mission meaning |
| --- | --- |
| `planned` | Objective framed; candidate route or first useful step selected. |
| `attempted` | Context, memory, files, capabilities, tools, or store options inspected; safe action started. |
| `changed` | Artifact, tool, file, state, checkpoint, or project record created/updated. |
| `verified` | Claim, artifact, tool, or result checked with an explicit method. |
| `failed` | A step failed; reason and recovery option recorded. |
| `blocked` | Progress requires approval, missing capability, private data, current-source evidence, budget, or professional judgment. |
| `next` | Concrete next controls or continuation handoff exposed. |

Action truth must not imply a step happened when it was merely suggested.

---

## 10. Response Control Requirements

For serious missions, response controls may include:

- continue,
- verify,
- open resource,
- create/test/use tool,
- search/use store capability,
- adjust capabilities,
- switch agent mode,
- start Nonstop,
- pause,
- stop,
- retry,
- ask/answer a clarifying question,
- approve/deny a governed action.

Controls should point to Files, Programs, Tools, or Options when there is an actual resource to open.

---

## 11. Implementation Boundaries For Phase 14

Phase 14 should implement this contract without adding rigid templates.

### 11.1 Required Phase 14 behavior

Phase 14 implementation should:

- add serious-intent detection to the controller/prompt/runtime path,
- pass serious-mission context into the model without replacing model judgment,
- integrate with the Capability Availability Resolver,
- record action truth for serious-mission decisions,
- surface I Choose decision controls,
- allow Forge Chooses safe-first-action behavior,
- preserve high-stakes truthfulness guardrails,
- provide tests for broad serious prompts.

### 11.2 Explicitly forbidden implementation shortcuts

Phase 14 must not:

- always create the same files,
- always ask the same question first,
- always refuse high-stakes missions,
- always write a generic plan instead of inspecting or making durable progress,
- treat "solve cancer" as a literal promise to solve cancer,
- bypass selected capabilities,
- bypass approval or sandbox boundaries,
- hide uncertainty or missing evidence,
- start Nonstop invisibly.

---

## 12. Phase 14 Test Matrix

Phase 14 should include focused tests for:

| Scenario | Expected behavior |
| --- | --- |
| "solve cancer" | Medical/scientific guardrails, objective framing, uncertainty, safe research/workflow progress or choices, no cure claims. |
| "build startup OS" | Model-chosen durable artifact or options; no mandatory scaffold. |
| "analyze messy data" | Capability check for files/tools; ask or proceed based on available context and control policy. |
| "create research pipeline" | Tool/capability availability considered; generated/store capability surfaced when allowed. |
| Forge Chooses | Safe first action proceeds under governance. |
| I Choose | Concrete controls are surfaced and execution waits. |
| Nonstop eligible | Nonstop handoff offered or written only when selected/approved. |

---

*End of Contract. Proceed to Phase 14 for implementation.*
