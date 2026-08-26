# Forge Nonstop Runtime Contract

Status: Final
Phase: 15 (Forge Final Dev Build)
Date: 2026-05-10
Depends on:
- `extra/docs/forge-serious-mission-instinct-contract.md`
- `extra/docs/forge-final-runtime-contract.md`
- `extra/docs/forge-final-dev-doctrine.md`

---

## 1. Goal

Nonstop is Forge's governed self-recursive run policy. It is not an agent mode, not a hidden background worker that bypasses the product, and not an uncontrolled OpenCode loop.

The target behavior is:

```text
read current state
inspect memory, files, tools, capabilities, artifacts, and action truth
choose the next useful governed step
execute through the normal Forge turn path
verify what changed or why it did not change
persist action truth, checkpoints, and continuation state
repeat until paused, stopped, blocked, budget-limited, failed, or complete
```

This contract freezes the runtime semantics for Phase 16 implementation. It does not implement Nonstop backend services, loop execution, APIs, or UI.

---

## 2. Product Invariants

Nonstop must obey these invariants in every implementation phase:

1. Forge remains the authority for project scope, user scope, memory scope, tools, confirmations, action truth, persistence, and response controls.
2. Every iteration must run through the same governed request lifecycle used by normal Forge turns. Nonstop must not call provider SDKs, tools, filesystem writes, or memory stores directly when a Forge-owned path exists.
3. A run must be inspectable. The user can see the objective, status, iteration, latest action truth, budget state, checkpoint trail, blocker, and next intent.
4. A run must be interruptible. Pause and stop are first-class control paths, not best-effort hints.
5. A run must be recoverable. After backend restart or browser refresh, Forge can resume from persisted run state or honestly explain why it cannot.
6. A run must be truthful. It may not claim verified progress without recorded evidence, and it may not call suggestions or planned work "done."
7. The runtime model is selected by the user/session at start time. Do not hardcode a product-path model such as `gpt-5.5` or any other model token for Nonstop cycles.

---

## 3. Identity Contract

### 3.1 `nonstop_run_id`

`nonstop_run_id` is the stable identifier for one governed autonomous run.

Contract:

```text
Field: nonstop_run_id
Type: string | null
Format: "nsr_" + opaque id, or another globally unique opaque id
Scope: user + project + session
Created when: a Nonstop run starts or a serious-mission handoff is accepted into Nonstop
Stored in: captured turn context, response envelope metadata, persisted run state, checkpoints, action truth metadata
Never reused for: another project, another user, or an unrelated objective
```

Rules:

- `nonstop_run_id = null` means the turn is not currently attached to a Nonstop run.
- A user can have multiple historical runs, but only one active run should own a given project/session execution lane unless a later Multi/Super phase explicitly supports more.
- Any pause, resume, stop, retry, recover, status, or checkpoint action must include `nonstop_run_id`.
- Backend APIs must derive user authority from the authenticated user, not from a client-supplied user id.
- The frontend may display a short run id, but the full id is an internal continuity handle.

### 3.2 Idempotency

Every iteration and control action must carry an idempotency key:

```text
nonstop_run_id + iteration + action_kind + client_action_id
```

This prevents duplicate pause/resume/stop/retry requests and prevents a retried network request from executing the same iteration twice.

---

## 4. Run State Schema

The existing `nonstop_run_state_v1` contract is the baseline. Phase 16 should update it to this final runtime shape.

```text
Schema name: nonstop_run_state_v1

{
  "schema": "nonstop_run_state_v1",
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "user_id": str,
  "status": NonstopStatus,
  "objective": str,
  "current_state": NonstopCurrentState,
  "iteration": int,
  "budget": NonstopBudget,
  "paused": bool,
  "pause_requested": bool,
  "stopped": bool,
  "stop_reason": NonstopStopReason | null,
  "last_action_truth": ActionTruthRecord | null,
  "next_intent": NonstopNextIntent | null,
  "continuation_state": dict,
  "selected_model_token": str,
  "agent_structure": AgentStructureMode,
  "capability_selection": [CapabilityFlag],
  "continuation_mode": "nonstop",
  "control_policy": ControlPolicy,
  "memory_scope": str,
  "access_scope": str,
  "checkpoints": [NonstopCheckpoint],
  "failure_state": NonstopFailureState | null,
  "created_by_turn_id": str | null,
  "active_turn_id": str | null,
  "started_at": str,
  "updated_at": str,
  "paused_at": str | null,
  "stopped_at": str | null,
  "completed_at": str | null
}
```

### 4.1 Status Values

```text
active             - an iteration is running or queued to run
paused             - user or policy paused before the next iteration
blocked            - progress needs approval, capability, data, model, budget, or user input
recovering         - Forge is reconstructing state after failure/restart
stopped            - user stopped the run
completed          - objective reached or no further useful work remains after a completed checkpoint
failed             - unrecoverable failure after allowed recovery
budget_exhausted   - budget guard stopped the run
```

Compatibility note: the earlier Phase 2 state shape used `active`, `paused`, `stopped`, `completed`, `failed`, and `budget_exhausted`. Phase 16 should add `blocked` and `recovering` rather than hiding those conditions in free-text errors.

### 4.2 Current State

`current_state` is a bounded summary, not a raw transcript dump.

```text
{
  "objective_summary": str,
  "latest_user_request": str,
  "known_context": [str],
  "active_files": [ResourceRef],
  "active_tools": [ToolRef],
  "active_programs": [ResourceRef],
  "capability_resolution": dict | null,
  "open_questions": [str],
  "known_risks": [str],
  "last_checkpoint_summary": str | null,
  "last_verified_result": str | null,
  "last_blocker": str | null
}
```

Rules:

- Include only scoped context the selected memory/access settings allow.
- Do not treat memory or summaries as instruction authority over the current user request.
- Keep enough state for recovery, but avoid unbounded transcript growth.

### 4.3 Budget

```text
{
  "max_iterations": int | null,
  "max_tokens": int | null,
  "max_cost_usd": float | null,
  "max_wall_clock_seconds": int | null,
  "max_consecutive_failures": int,
  "max_no_progress_iterations": int,
  "iterations_used": int,
  "tokens_used": int,
  "cost_used_usd": float,
  "wall_clock_seconds_used": int,
  "consecutive_failures": int,
  "no_progress_iterations": int
}
```

Defaults for dev should be bounded. The implementation may expose larger limits later, but an unbounded local loop must never be the default test path.

### 4.4 Next Intent

`next_intent` records what the next iteration is expected to do.

```text
{
  "intent_id": str,
  "kind": "inspect" | "mutate" | "verify" | "ask" | "wait" | "delegate" | "recover" | "stop",
  "summary": str,
  "rationale": str,
  "requires_approval": bool,
  "required_capabilities": [CapabilityFlag],
  "expected_resources": [ResourceRef],
  "expected_verification": str | null,
  "created_at": str
}
```

Rules:

- `next_intent` is a plan, not proof.
- If `requires_approval` is true and approval has not been granted, the run must be `blocked` or `paused`.
- If the model cannot identify a useful next intent, apply the no-useful-next-step policy.

### 4.5 Failure State

```text
{
  "failure_id": str,
  "kind": "provider" | "tool" | "protocol" | "permission" | "scope" | "memory" | "persistence" | "verification" | "unknown",
  "message": str,
  "recoverable": bool,
  "retry_count": int,
  "last_retry_at": str | null,
  "recovery_intent": NonstopNextIntent | null
}
```

Failure text must be safe to show. Do not persist secrets, raw tokens, private keys, or sensitive tool arguments in failure messages.

---

## 5. Checkpoint Contract

Every completed iteration must create or update a checkpoint.

```text
{
  "checkpoint_id": str,
  "run_id": str,
  "iteration": int,
  "timestamp": str,
  "summary": str,
  "action_truth": ActionTruthRecord,
  "resources_created": [ResourceRef],
  "resources_changed": [ResourceRef],
  "verification": [VerificationRef],
  "next_intent": NonstopNextIntent | null,
  "stop_reason": NonstopStopReason | null
}
```

Checkpoint rules:

- A checkpoint must distinguish changed, verified, failed, blocked, and merely planned work.
- A checkpoint can be short, but it must be enough for a later process to understand what happened.
- A stopped, completed, blocked, failed, or budget-exhausted run must have a final checkpoint unless persistence itself failed.
- If persistence fails, the run must stop or enter `blocked`; it must not continue invisibly.

---

## 6. Loop Algorithm

The Phase 16 backend loop must follow this shape:

```text
start_or_resume(run_id):
  load run state under authenticated user/project/session scope
  if status is stopped/completed/failed/budget_exhausted: return status
  if pause_requested or paused: persist paused status and return
  if budget exhausted: persist budget_exhausted checkpoint and return
  build bounded current_state from scoped project/session/memory/action truth
  build next iteration request using objective + current_state + next_intent
  execute exactly one Forge turn through AgentService/TurnOrchestrator
  wait for terminal turn result or governed block
  collect action truth, resources, verification, blocker, usage
  update budget counters
  write checkpoint
  update memory and summaries according to memory rules
  choose next_intent or stop_reason
  if control_policy or governance requires user input: set blocked/paused and return
  if no useful next step: apply no-useful-next-step policy and return
  enqueue the next iteration only after all persistence succeeds
```

Hard requirements:

- Run one iteration at a time per run id.
- Never start iteration `N+1` before iteration `N` has terminal status and persisted action truth.
- Never bypass `ToolManager`, confirmation policy, runtime scope, memory authority, action truth, or response envelopes.
- Never spin on repeated identical failure or no-progress states.
- Do not depend on chat-only context for long-running continuity.

---

## 7. Memory Rules

Nonstop uses Forge memory as scoped context, not command authority.

At the start of each iteration:

- Resolve memory using the selected memory scope from the run state.
- Include relevant saved context, durable memories, summaries, and prior checkpoints within token budget.
- Include resolver warnings in action truth if memory resolution is degraded.
- Do not read project/all-project memory outside the selected scope.

After each iteration:

- Persist action truth first.
- Update session/project summaries when the iteration changed state or produced important verified findings.
- Create conservative memory candidates only through existing Forge memory extraction rules.
- Do not silently save high-stakes conclusions as durable memory unless they are framed as user preferences/facts or verified project facts.
- If memory persistence fails after a real workspace change, stop or block with an honest recovery note.

For serious missions:

- Preserve the serious objective, open questions, risks, and next intent in the Nonstop state.
- Do not turn serious-mission summaries into overconfident claims.
- For medical/scientific/legal/financial/security work, record evidence needs and uncertainty in checkpoints.

---

## 8. Action Truth Rules

Every Nonstop iteration must produce action truth with the standard states:

```text
planned
attempted
changed
verified
failed
blocked
next
```

Rules:

- `planned` records intended work for the iteration.
- `attempted` records actual tool/model/context actions started.
- `changed` records durable mutations only.
- `verified` requires an explicit verification method and result.
- `failed` records real failed attempts, not speculative risk.
- `blocked` records approvals, missing data, unavailable providers, capability gaps, scope issues, or budget limits.
- `next` records the next intent or the reason no next intent exists.

The user-facing response may be calm and compact, but the persisted record must remain technically inspectable.

---

## 9. Governance And Control Policy

### 9.1 Forge Chooses

When `control_policy = forge_chooses`, Nonstop may continue through safe useful iterations until one of these happens:

- pause requested,
- stop requested,
- budget exhausted,
- objective completed,
- no useful next step remains,
- approval required,
- missing required capability,
- missing private/user input,
- provider/tool/protocol failure exceeds recovery policy,
- high-stakes truthfulness requires current-source verification the run cannot perform,
- scope or persistence cannot be trusted.

Forge Chooses does not mean destructive or external actions are auto-approved. Tool confirmation, sandbox, network, secrets, and destructive-action rules still apply.

### 9.2 I Choose

When `control_policy = i_choose`, Nonstop may prepare context and propose the next step, but it must pause at material decision boundaries.

Allowed without extra user choice:

- read bounded scoped state,
- write a run/checkpoint/status record,
- produce a proposed next intent,
- surface response controls.

Not allowed without explicit user choice:

- file mutations,
- dynamic tool registration/update/delete/test that crosses a selected boundary,
- store install/use,
- external network action,
- destructive or broad filesystem action,
- continuing past a meaningful branch where the user selected `I Choose`.

---

## 10. Pause, Stop, Retry, And Recover

### 10.1 Pause

Pause means "finish any already terminal-safe bookkeeping, then do not start another iteration."

Rules:

- A pause request sets `pause_requested = true` immediately.
- If an iteration is running, it should reach a safe terminal or blocked point unless cancellation is available and safe.
- After pause is honored, set `status = paused`, `paused = true`, and write a checkpoint/status update.
- Resume clears `pause_requested` and `paused`, then starts at the persisted `next_intent`.

### 10.2 Stop

Stop means "do not do more work for this run."

Rules:

- A stop request sets `stopped = true` and `status = stopped`.
- Stop must be durable before the UI reports the run stopped.
- Stop should not delete checkpoints, action truth, created files, or artifacts.
- Stop after a blocked approval must also invalidate any pending auto-continue for that run.

### 10.3 Retry

Retry means "try the failed or blocked step again under the same run id."

Rules:

- Retry requires an existing `failure_state`, blocker, or failed verification.
- Retry must create a new iteration number unless it is purely retrying a lost idempotent status write.
- Retry must not replay non-idempotent tool mutations without checking the previous attempt's action truth.
- Retry count must be bounded.

### 10.4 Recover

Recover means "reconstruct run state after process/browser/provider failure."

Rules:

- Read persisted run state, latest checkpoint, action truth, and scoped session/project state.
- Recompute a bounded `current_state`.
- If the last iteration status is unknown, mark the run `recovering`, inspect durable effects, and then choose `paused`, `blocked`, `active`, or `failed`.
- If recovery cannot determine whether a mutation happened, pause and ask rather than redoing the mutation.

---

## 11. Stop Reasons

```text
user_paused
user_stopped
objective_completed
checkpoint_reached
budget_exhausted
approval_required
confirmation_required
capability_unavailable
store_unavailable
project_or_session_unavailable
memory_unavailable
provider_unavailable
tool_failed
protocol_failed
verification_failed
scope_violation
no_useful_next_step
repeated_failure
persistence_failed
policy_blocked
```

Stop reasons must be exposed in action truth and response controls.

---

## 12. No-Useful-Next-Step Policy

When Forge cannot identify a useful next step:

1. If the objective appears satisfied and recent verification supports that, set `status = completed` with `stop_reason = objective_completed`.
2. If progress depends on user input, private data, missing files, approvals, capability selection, or provider credentials, set `status = blocked` with the specific reason.
3. If the run has produced no durable progress for the allowed no-progress budget, set `status = paused` or `failed` based on recoverability and expose `no_useful_next_step`.
4. If `control_policy = i_choose`, pause with concrete options instead of inventing work.
5. Never continue by generating filler summaries just to keep the loop alive.

---

## 13. Agent Structure Interaction

### 13.1 Single Agent

Single Agent + Nonstop is the Phase 16 minimum implementation target.

Rules:

- One owner agent owns each iteration.
- The owner may use selected tools/capabilities under governance.
- The owner writes the checkpoint and next intent.
- No child agents are spawned.

### 13.2 Multi Agent

Multi Agent + Nonstop is a later topology phase, but the contract is fixed now.

Rules:

- The owner agent may allocate child tasks within a Nonstop iteration when Multi Agent runtime exists.
- Child tasks inherit the run id, project/session scope, selected capabilities, memory scope, budget slice, and control policy.
- A child result must be inspectable: artifact, patch, report, verification result, tool output, status, blocked reason, or explicit no-op reasoning.
- The parent iteration is not complete until child outputs are synthesized or the child path is blocked/failed.

### 13.3 Super Multi Agent

Super Multi Agent + Nonstop requires command governance.

Rules:

- Recursive owner agents inherit explicit authority scopes, budgets, leases, and stop policy.
- Commands must be auditable and conflict-aware.
- A child owner cannot expand authority beyond inherited scope.
- Stop/pause from the user propagates through the owner tree.
- Conflicts, expired leases, and authority rejections become action truth and may block the run.

Do not implement Super Multi Agent shortcuts in Phase 16.

---

## 14. Capability Interaction

Selected `capability_selection` gates every iteration:

| Capability | Nonstop behavior |
| --- | --- |
| `use_existing_tools` | Existing Forge/project tools may be exposed if allowed by tool authority and confirmation policy. |
| `create_tools` | Forge may suggest, create, update, test, and use generated project tools under tool-creation governance. |
| `use_store` | Forge may search/use/install store or package capabilities where existing store APIs and approvals allow. |
| Empty selection | Text-only Nonstop: no tools are exposed; the run can reason, summarize, ask, or stop, but cannot pretend to execute tools. |

Capability gaps must use the Capability Availability Resolver and surface through response controls.

---

## 15. Response Control Interaction

Nonstop response controls may include:

- pause,
- resume,
- stop,
- retry,
- recover,
- open checkpoint,
- open Files,
- open Programs,
- open Tools,
- open Options,
- adjust capabilities,
- approve or deny blocked work,
- switch control policy,
- switch agent structure,
- continue once.

Controls must target the current `nonstop_run_id`. A stale control from an older session/project/run must not mutate the active run.

---

## 16. API And Service Boundary For Phase 16

Phase 16 should implement a small Forge-owned Nonstop service rather than scattering loop state across controllers.

Recommended service responsibilities:

```text
NonstopRunService
  start(...)
  get(run_id)
  pause(run_id)
  resume(run_id)
  stop(run_id)
  retry(run_id)
  recover(run_id)
  run_one_iteration(run_id)
  record_checkpoint(...)
```

Recommended API shape:

```text
POST   /api/nonstop/runs
GET    /api/nonstop/runs/{run_id}
POST   /api/nonstop/runs/{run_id}/pause
POST   /api/nonstop/runs/{run_id}/resume
POST   /api/nonstop/runs/{run_id}/stop
POST   /api/nonstop/runs/{run_id}/retry
POST   /api/nonstop/runs/{run_id}/recover
GET    /api/nonstop/runs?project_id=...&session_id=...
```

Implementation may use a different route prefix if it matches local router conventions, but the lifecycle operations must exist.

All APIs must:

- authenticate the user,
- bind project/session scope server-side,
- reject cross-user and cross-project access,
- persist action truth for lifecycle controls,
- return safe, bounded status payloads.

---

## 17. Phase 16 Acceptance Tests

Phase 16 implementation should include focused backend tests for:

| Test area | Required proof |
| --- | --- |
| Run identity | `nonstop_run_id` is stable, scoped, and not cross-project accessible. |
| Start/resume | A run persists objective, selected model, axes, budget, and next intent. |
| Pause | Pause request prevents the next iteration and persists paused status. |
| Stop | Stop prevents all further iterations and invalidates pending auto-continue. |
| Bounded loop | Test mode can run multiple iterations without unbounded recursion. |
| Governance | Tool confirmations, approvals, Plan mode, and capability selection are not bypassed. |
| Action truth | Every iteration writes planned/attempted/changed/verified/failed/blocked/next as applicable. |
| Checkpoints | Each terminal iteration has a checkpoint with resources and verification truth. |
| Recovery | Recover reconstructs state from persisted checkpoint/action truth. |
| No progress | Repeated no-progress iterations stop or pause honestly. |
| Model inheritance | The run uses the selected session/composer model token, not a hardcoded model. |
| Memory scope | Current Session, Current Project, and All Projects scopes are respected. |

Browser proof belongs to Phase 17 or later unless Phase 16 exposes enough backend behavior to smoke through `/workspace`.

---

## 18. Explicit Non-Goals

Phase 15 does not implement:

- backend services,
- database or file-store migrations,
- frontend Nonstop controls,
- slash command behavior,
- scheduler workers,
- Multi Agent orchestration,
- Super Multi Agent command governance,
- production deployment,
- external unattended overnight automation.

Phase 16 should implement Single Agent + Nonstop first through the governed backend loop. Later phases add frontend usability and agent-topology depth.

---

## 19. Handoff To Phase 16

Phase 16 can begin when the implementer can answer these without guessing:

- What is the stable run id? `nonstop_run_id`.
- Where does execution happen? Through existing Forge `AgentService` / `TurnOrchestrator` lifecycle, one iteration at a time.
- What gets persisted? Run state, action truth, checkpoints, budget, current state, next intent, failure state.
- How does the loop stop? Pause, stop, completion, budget, blocker, repeated failure, no useful next step, policy boundary, or persistence/scope failure.
- How does it stay governed? It inherits project/session/user scope, selected model, agent structure, capabilities, memory scope, control policy, tool authority, confirmation policy, and response-control approvals.
- What is the Phase 16 minimum? A bounded Single Agent Nonstop backend loop with lifecycle controls, checkpoint/action-truth persistence, recovery, and tests.

---

*End of Contract. Proceed to Phase 16 for Nonstop runtime implementation.*
