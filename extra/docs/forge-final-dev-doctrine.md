# Forge Final Dev Build — Doctrine

Status: **Frozen**
Phase: 1 — Final Doctrine and Naming Contract
Date: 2026-05-08
Author: Opus 4.6 (Architecture)
Authority: This document is the binding product-semantic reference for all subsequent implementation phases.

---

## 0. How to read this document

Every statement in this document is a **settled decision**. There are no open questions, no maybes, no "consider later" items. If this document says something is deleted, it is deleted. If it says a name is final, that name is final.

An implementation model (Codex or equivalent) reading this document should be able to implement any phase without asking the user whether to hide, rename, postpone, or reinterpret a feature. If a decision appears to conflict with current source code, the source code is wrong and must be changed to match this doctrine.

---

## 1. Product identity

Forge is a **governed creation runtime**. The final behavior is not "chat plus tools." The final behavior is:

```text
capture → create → cultivate → verify → persist → continue
```

This build target is the **final dev version**. Build the full dev surface. Do not build fake disabled placeholders and call that progress. The user may later lock, hide, or restrict options for ordinary users, but this plan builds the real runtime modes now.

---

## 2. Agent structure

### 2.1 Exactly three agent modes

Forge has exactly **three** agent structure choices:

```text
Single Agent
Multi Agent
Super Multi Agent
```

There is no fourth mode. There is no `Advanced Multi Agent`. There is no `Super Agent` (the third mode is called `Super Multi Agent`).

### 2.2 Meaning of each agent mode

Agent mode means **topology**, not intelligence level, not duration, and not autonomy level.

| Mode | Meaning |
|---|---|
| **Single Agent** | One owner agent directly owns the work. |
| **Multi Agent** | One owner agent dynamically allocates child agents. Child count, role, task, and model are chosen by the owner/model at runtime. User guild presets can guide the owner but must not hard-lock it. |
| **Super Multi Agent** | Recursive governed ownership. A child can itself become an owner agent. Multiple owner-level agents may coordinate through command governance. |

Multi Agent and Super Multi Agent must not be role theater. Child agents must return inspectable work: artifacts, patches, reports, verification results, tool outputs, status, blocked reasons, or explicit no-op reasoning.

### 2.3 Deletion of `advanced_multi_agent`

| Rule | Detail |
|---|---|
| **Delete public label** | Remove `Advanced Multi Agent` from all user-facing UI, backend option payloads, documentation, and model-facing metadata. |
| **Do not hide** | Do not keep it as a disabled option in any dropdown, settings panel, or options surface. |
| **Do not preserve in tests** | Remove from test expectations except where a test explicitly documents legacy migration behavior. |
| **Migrate stored state** | Migrate any persisted `advanced_multi_agent` value to `multi_agent` unless a stored run explicitly maps to `super_multi_agent`. |
| **Narrow migration code** | Keep only the minimum migration code needed to prevent local state crashes. Migration code must not behave like a hidden fourth mode. It should be a simple value remap, not a branching runtime path. |
| **Source search after cleanup** | After Phase 5 cleanup, source search for `advanced_multi_agent` should return zero public-facing hits. Only migration code, migration tests, and removal documentation may contain the string. |

### 2.4 Build all modes now

Do not implement only Single Agent and leave Multi/Super as fake placeholders. The final gate (Phase 31) must prove:

```text
Single Agent works
Multi Agent works
Super Multi Agent works
```

---

## 3. Runtime axes

Forge has **four independent runtime axes**. They are orthogonal. Any valid combination of selections across all four axes must be a supported runtime state.

### Axis 1 — Agent Structure

```text
Single Agent
Multi Agent
Super Multi Agent
```

### Axis 2 — Capability Selection

```text
Use Existing Tools
Create Tools
Use Store
```

This is a **multi-select**. The user may select any combination, including none (text-only behavior) or all three.

### Axis 3 — Continuation Mode

```text
Reply once
Continue to checkpoint
Continue until blocked
Continue until objective complete
Nonstop
```

### Axis 4 — Control Policy

```text
Forge Chooses
I Choose
```

### Governance envelope

Governance sits **around** all four axes, not inside any single axis:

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

## 4. Capability selection

### 4.1 Final capability selector

The user-facing capability control is a **multi-select** with exactly three options:

```text
Use Existing Tools    — expose existing Forge/project tools
Create Tools          — expose governed tool creation/update/test/delete and project-generated tool use
Use Store             — expose store/package capability discovery, install/use flows, and package tool capability
```

### 4.2 Delete old tooling labels

Delete the user-facing labels `Local` and `Local & Live`. Forge must not talk about "Local mode" in any user-facing copy.

Internal legacy settings may temporarily map during migration:

```text
local_files       → Use Existing Tools
local_live        → Use Existing Tools + Create Tools
dynamic_both      → Use Existing Tools + Create Tools
store/package     → Use Store
```

After migration completes, old enum values must not appear in user-facing surfaces.

### 4.3 Capability availability resolver

Do not frame capability as "patternization" or "repetition-to-abstraction." The correct concept is:

```text
Capability Availability Resolver
```

Forge asks:

```text
What capability does this task need?
Does it already exist?
Is it available under the selected capability modes?
Can it be created as a project tool?
Can it be found/installed from the Store?
Should Forge proceed, ask, show a tool suggestion, or stop?
```

Repeated behavior can be one signal, but the user-facing behavior is **tool availability and tool suggestion**, not pattern mining.

### 4.4 Allowed suggestion types

User-facing capability suggestions must be tool-centric:

```text
create a project tool
update/test an existing project tool
use an existing tool
use/install a store tool or package capability
```

Do not create a separate system for saved prompts, templates, or workflows in this build. If a workflow-like need appears, model it as a tool or store/package capability.

---

## 5. Continuation modes

### 5.1 All continuation modes

```text
Reply once                         — single turn, single response
Continue to checkpoint             — continue until a natural checkpoint, then pause
Continue until blocked             — continue until something blocks progress
Continue until objective complete  — continue until the stated objective is met or cannot be met
Nonstop                            — self-recursive governed loop (see 5.2)
```

### 5.2 Nonstop doctrine

**Nonstop is not an agent mode.** It is a **run policy** available across all agent modes when governance allows it.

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

Nonstop **must** include:

| Control | Required |
|---|---|
| Pause | User can pause at any iteration boundary |
| Stop | User can stop immediately |
| Checkpoint | System checkpoints at natural boundaries |
| Budget | Token/cost/iteration budget enforcement |
| Recovery | Graceful recovery from failed tool/model/protocol steps |

Nonstop should feel free and self-directed, but it must not become invisible chaos. Every iteration must produce action truth.

---

## 6. Control policy

### 6.1 Final control policy labels

```text
Forge Chooses
I Choose
```

### 6.2 Meaning

| Policy | Behavior |
|---|---|
| **Forge Chooses** | Forge can select safe next actions under selected capability/continuation/governance settings. The model proceeds unless the action crosses a governance boundary that requires explicit approval. |
| **I Choose** | Forge surfaces choices and waits for user selection before executing. The model proposes but does not act. |

This toggle is especially important for:
- tool creation (should Forge create a tool or ask first?)
- store use (should Forge install a package or propose it?)
- serious mission exploration (should Forge start working or present options?)
- Nonstop (should Forge pick the next step or surface choices at each iteration?)

---

## 7. Response controls

### 7.1 Always present

The response-control surface is **always part of Forge**. It is not a feature the user toggles on or off.

### 7.2 No visible toggle or label

- Remove the visible `IRB` toggle.
- Remove `simple_message_mode` as a user-facing behavior.
- The response-control surface does not need a user-facing label like `IRB`, `Next Actions`, or `Response Bar`. It is simply the structured control part of the response.

Internal schema names like `forge_irb_v2` may remain if renaming wastes effort. **User-facing UI must not show "IRB."**

### 7.3 Response control actions

Response controls may render any subset of these actions as appropriate to the turn:

```text
choose              — select from options
configure           — change settings in context
toggle              — flip a control
continue            — proceed with current plan
pause               — pause Nonstop or long-running work
stop                — halt current work
retry               — retry failed step
verify              — run verification
approve             — approve a governed action
deny                — deny a governed action
open resource       — open file/program/tool/option
create/test/use tool — tool lifecycle actions
switch agent mode   — change agent structure
start Nonstop       — begin Nonstop loop
```

### 7.4 No simple mode

`simple_message_mode` is not a user-facing behavior. It must not appear in the UI as a toggle, checkbox, or option. Backend code may read the value during migration, but the user must not be able to set it.

---

## 8. Response resources

### 8.1 Primary response resources

Resources opened from the response-control surface:

```text
Files
Programs
Tools
Options
```

### 8.2 Options meaning

`Options` means the response can expose configuration controls: toggles, choose, model selection, capability modes, continuation mode, and control policy.

### 8.3 No Work Items or Action Logs as primary surfaces

Do not reintroduce Work Items or Action Logs as primary visible resource surfaces. Action truth can be persisted internally and must be visible via the response summary/details dropdown, but it is not a standalone navigation rail.

---

## 9. Action truth

### 9.1 Always recorded

Every meaningful turn must expose action truth. Action truth is not optional.

### 9.2 Action states

```text
planned    — what the model intends to do
attempted  — what the model started doing
changed    — what was actually modified
verified   — what was confirmed as correct
failed     — what failed and why
blocked    — what cannot proceed and why
next       — what the model plans to do next
```

### 9.3 Presentation

Default: **calm human summary**.
Expandable: **technical/tool detail dropdown**.

### 9.4 Persistence

Action truth is persisted project/session scoped. It does not have to be a primary "Action Logs" rail, but it must be **durable and inspectable**.

---

## 10. Tool trust

### 10.1 Trust rule

A generated tool is not ready merely because registration succeeded.

```text
registered + tested + visible result = usable
```

Minimum requirements before a generated tool is considered usable:

1. Registration succeeds.
2. At least one relevant `test_tool` run passes.
3. Tool metadata and test status appear in the tool surface.
4. Action truth records the creation and verification.

### 10.2 Dangerous action boundaries

For tools or actions involving:
- network access
- secrets
- destructive operations
- external writes
- broad filesystem authority

Forge must require **explicit response-control approval** unless the trusted dev execution profile has intentionally granted that boundary.

---

## 11. Trusted dev execution profile

### 11.1 Purpose

For this final dev build, local execution must be available for development and testing.

### 11.2 Profile requirements

| Requirement | Detail |
|---|---|
| Local script execution | Available in dev |
| Dynamic Python handler testing | Available in dev |
| Unsafe/local sandbox flag | Enabled by the dev profile |
| Visible status | The profile must visibly indicate it is active |
| Kill switch | Pause/stop/kill available at all times |
| Action truth | Every execution is still recorded in action truth |

### 11.3 Not a production policy

This is not a silent production policy. It is the final dev behavior so the implementation model can actually test tools, programs, and runners end to end.

---

## 12. Serious mission behavior

### 12.1 Product law

```text
For serious Build-mode work, Forge should convert intent into durable governed
progress unless the selected control policy or user instruction says to wait.
```

### 12.2 Model freedom

For broad prompts like "solve cancer," Forge must not follow a rigid fixed scaffold. The model decides what to create, inspect, ask, or continue.

### 12.3 Control policy interaction

| Policy | Behavior on serious mission |
|---|---|
| **Forge Chooses** | Model explores and decides the first safe useful actions. |
| **I Choose** | Model surfaces the possible actions and waits. |

### 12.4 No mandatory artifact templates

Do not hardcode a required file set such as `mission_scope.md`, `risks.md`, etc. Those can be examples in documentation, never mandatory templates enforced by code.

---

## 13. Text-only protocol

### 13.1 Binding rule

Text-only answers **must work**.

The runtime must accept final text when no tool call is needed. Tool-call parsing must not require every answer to include `TOOL_CALLS` JSON. This is a **runtime/protocol correctness requirement**, not a model preference.

### 13.2 Separation

Final-text parsing and tool-call parsing must be separate code paths. A response that contains only natural language text must not fail because a tool-call parser found no JSON.

---

## 14. Memory

### 14.1 Status

Memory is already substantially implemented. This plan proves and repairs memory behavior; it does not rebuild memory from scratch.

### 14.2 Memory scope

Memory scope remains user-selectable. Cross-session continuity is meaningful only when the selected memory scope allows it:

```text
Current Session   → same session only
Current Project   → project continuity across sessions
All Projects      → identity/global continuity across projects
```

### 14.3 Testing requirement

Browser gates must test all three memory choices to verify scope isolation and expected continuity.

---

## 15. Repo hygiene

### 15.1 This is a dev build

Do not block behavior implementation on broad dirty-tree cleanup.

### 15.2 Final policy

| Rule | Detail |
|---|---|
| **No clean-tree gate** | Do not require a clean git tree before every phase. |
| **Phase reports** | Write phase reports and touched-file summaries. |
| **Touched-file quality** | Enforce typecheck/lint/tests on touched files only. |
| **No Ruff debt blocking** | Do not let old Ruff debt block the build. |
| **Broad cleanup** | Schedule near the end (Phase 30). |
| **Backend health hangs** | These are still real blockers — fix them when encountered. |

---

## 16. Naming contract

This section is the authoritative naming reference. If any source file, test, UI label, API payload, documentation, or model-facing metadata uses a name not listed here, it is wrong.

### 16.1 Agent modes

| Internal enum value | User-facing label | Notes |
|---|---|---|
| `single_agent` | Single Agent | Default mode |
| `multi_agent` | Multi Agent | Dynamic child delegation |
| `super_multi_agent` | Super Multi Agent | Recursive governed ownership |

**Deleted**: `advanced_multi_agent` — no internal enum, no user label, no disabled option, no hidden flag.

### 16.2 Capability selection

| Internal enum value | User-facing label |
|---|---|
| `use_existing_tools` | Use Existing Tools |
| `create_tools` | Create Tools |
| `use_store` | Use Store |

**Deleted**: `local_files`, `dynamic_both`, `Local`, `Local & Live` — migrate and remove.

### 16.3 Continuation modes

| Internal enum value | User-facing label |
|---|---|
| `reply_once` | Reply once |
| `checkpoint` | Continue to checkpoint |
| `until_blocked` | Continue until blocked |
| `objective_complete` | Continue until objective complete |
| `nonstop` | Nonstop |

### 16.4 Control policy

| Internal enum value | User-facing label |
|---|---|
| `forge_chooses` | Forge Chooses |
| `i_choose` | I Choose |

**Note**: The existing `forge_choose` value (without trailing 's') must be migrated to `forge_chooses`.

### 16.5 Response controls

| Internal schema name | User-facing label |
|---|---|
| `forge_irb_v2` (may keep internally) | *No user-facing label* — response controls are unlabeled |

**Deleted from user-facing surfaces**: `IRB`, `Response Bar`, `Next Actions`, `simple_message_mode` toggle.

### 16.6 Response resources

| Internal value | User-facing label |
|---|---|
| `files` | Files |
| `programs` | Programs |
| `tools` | Tools |
| `options` | Options |

**Not reintroduced**: `Work Items`, `Action Logs` as primary visible surfaces.

---

## 17. Phase 0 current truth reference

The Phase 0 baseline report (`extra/reports/forge-final-phase-00-current-truth-latest.md`) confirmed the following current state that this doctrine overrides:

| Current truth | Doctrine override |
|---|---|
| UI shows `Advanced Multi Agent` as disabled option | Delete entirely. Show exactly three modes. |
| UI shows `Multi Agent` and `Super Multi Agent` as disabled | Enable as real agent modes by Phase 20/24. |
| Tooling shows `Local` / `Local & Live` | Replace with multi-select: Use Existing Tools, Create Tools, Use Store. |
| Visible `IRB` checkbox exists | Remove. Response controls are always present, no toggle. |
| `simple_message_mode` is user-settable | Remove from user-facing surfaces. |
| Backend taskation is Single Agent only | Extend to support all three modes. |
| `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` is unset | Enable via Trusted Dev Execution Profile. |
| Project limit blocks fixture creation | Remove/increase dev project limits. |
| `execution_mode: "dynamic_both"` | Migrate to multi-select capability values. |
| `query_mode: "forge_choose"` | Migrate to `forge_chooses`. |

---

## 18. Binding implementation rules

These rules are binding for all implementation phases.

### 18.1 Must do

1. Use the naming contract in Section 16 for all new code, labels, and payloads.
2. Delete `advanced_multi_agent` from all user-facing surfaces.
3. Build all three agent modes as real, functional topologies.
4. Add Nonstop as a first-class continuation mode with governance.
5. Replace tooling mode with multi-select capability selector.
6. Remove visible IRB toggle and simple mode.
7. Make response controls always present.
8. Persist action truth per turn.
9. Implement trusted dev execution profile for local dev.
10. Accept text-only responses without requiring tool-call JSON.
11. Respect memory scope settings.
12. Write phase reports for every phase.

### 18.2 Must not do

1. Do not preserve `Advanced Multi Agent` as a disabled, hidden, or compatibility mode.
2. Do not expose `Local` / `Local & Live` labels to users.
3. Do not show `IRB` as a user-facing label.
4. Do not show `simple_message_mode` as a user-facing toggle.
5. Do not hardcode mandatory artifact scaffolds for serious missions.
6. Do not frame capability suggestions as "patternization" or "pattern mining."
7. Do not create a separate system for saved prompts, templates, or workflows.
8. Do not require a clean git tree before every implementation phase.
9. Do not let old Ruff debt block behavior phases.
10. Do not claim success without verification.

### 18.3 Migration safety

1. Old stored values must be migrated to new enum values without crashing.
2. Migration code must be narrow — value remaps, not branching runtime paths.
3. Migration must be tested explicitly.
4. Old values must not appear in user-facing surfaces after migration runs.

---

## 19. Governance summary

```text
┌────────────────────────────────────────────┐
│              GOVERNANCE ENVELOPE            │
│                                             │
│  ┌─────────────┐  ┌──────────────────────┐  │
│  │ Agent       │  │ Capability Selection │  │
│  │ Structure   │  │                      │  │
│  │             │  │ ☐ Use Existing Tools │  │
│  │ ○ Single    │  │ ☐ Create Tools       │  │
│  │ ○ Multi     │  │ ☐ Use Store          │  │
│  │ ○ Super     │  │                      │  │
│  │   Multi     │  └──────────────────────┘  │
│  └─────────────┘                            │
│                                             │
│  ┌─────────────┐  ┌──────────────────────┐  │
│  │ Continuation│  │ Control Policy       │  │
│  │ Mode        │  │                      │  │
│  │             │  │ ○ Forge Chooses      │  │
│  │ ○ Reply once│  │ ○ I Choose           │  │
│  │ ○ Checkpoint│  │                      │  │
│  │ ○ Blocked   │  └──────────────────────┘  │
│  │ ○ Objective │                            │
│  │ ○ Nonstop   │  Response Controls         │
│  └─────────────┘  [always present, no label]│
│                                             │
│  Action Truth: planned → attempted →        │
│  changed → verified → failed → blocked →    │
│  next                                       │
│                                             │
│  Resources: Files | Programs | Tools |      │
│  Options                                    │
│                                             │
│  permissions · approvals · budget ·         │
│  sandbox · network · secrets ·              │
│  destructive · command authority ·          │
│  verification · pause/stop/recovery         │
└────────────────────────────────────────────┘
```

---

*End of doctrine. This document is frozen. Implementation phases reference this document. If a conflict arises between this doctrine and current source code, the source code must be changed to match.*
