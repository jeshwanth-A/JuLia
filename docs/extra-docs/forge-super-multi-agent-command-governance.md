# Forge Super Multi Agent Command Governance Contract

Status: Phase 23 contract freeze
Date: 2026-05-13
Plan: `extra/docs/theplan.md`
Depends on: Phase 22 Multi Agent gate
Next phase: Phase 24 Super Multi Agent runtime implementation

---

## 1. Contract Purpose

This document defines the command-governance protocol for Forge Super Multi
Agent.

Phase 23 is a contract-only phase. It does not implement recursive runtime
services, command ledgers, backend routes, frontend graph UI, scheduling,
provider calls, or command enforcement.

The contract target is:

```text
recursive owner agents
governed command identity
scoped authority inheritance
leased command execution
conflict detection and rejection
auditable overrides
bounded budgets and stop propagation
Nonstop-compatible checkpoints
```

Super Multi Agent is not "more agents" as a vague product label. It is a
recursive owner topology where owner agents can create bounded sub-owner lanes,
and every lane is controlled by a command ledger that proves who asked for what,
under which authority, for how long, with which budget, and why it was accepted,
blocked, rejected, expired, or overridden.

---

## 2. Product Law

Super Multi Agent means:

```text
owner agents may recursively create governed owner/worker/reviewer lanes
```

Rules:

- There are exactly three visible agent modes: `Single Agent`, `Multi Agent`,
  and `Super Multi Agent`.
- `super_multi_agent` is the recursive mode. `multi_agent` remains one owner
  with non-recursive child/reviewer nodes.
- The root owner remains responsible for the user-visible result, action truth,
  final response controls, and continuation state.
- Sub-owners can plan and command within their inherited envelope, but cannot
  widen scope, budget, capability, memory, access, model authority, tool
  authority, or confirmation policy.
- Worker/reviewer lanes cannot spawn descendants unless promoted to an owner
  through an accepted command.
- Every command must have identity, issuer, target, authority scope, priority,
  lease/expiry, idempotency key, budget reservation, and audit state.
- Recursion must stop at explicit limits. Unbounded owner spawning is invalid.
- User pause/stop/deny decisions outrank every owner command.

---

## 3. Non-Goals And Forbidden Shortcuts

Phase 23 and Phase 24 must not introduce:

- A fourth agent mode.
- Hidden recursive children that only return chat summaries.
- Owner commands that bypass `AgentService`, `ToolManager`, confirmation
  policy, action truth, persistence, memory scope, response envelopes, or
  project/session scope.
- Implicit command authority from natural-language instructions alone.
- Child lanes that borrow credentials, files, memory, tools, package authority,
  or budget outside their inherited envelope.
- Unleased long-running work.
- Best-effort conflict handling that silently lets two lanes mutate the same
  target.
- Success claims after a command was rejected, expired, budget-limited,
  blocked, or unverified.
- Nonstop iterations that continue after a Super graph is paused, stopped, or
  irrecoverably failed.

---

## 4. Runtime Topology

Schema name:

```text
super_multi_agent_run_graph_v1
```

Canonical shape:

```text
{
  "schema": "super_multi_agent_run_graph_v1",
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "turn_id": str | null,
  "nonstop_run_id": str | null,
  "taskation_mode": "super_multi_agent",
  "status": SuperRunStatus,
  "root_owner_id": str,
  "owner_nodes": [SuperOwnerNode],
  "worker_nodes": [SuperWorkerNode],
  "reviewer_nodes": [SuperWorkerNode],
  "command_ledger": [SuperCommand],
  "leases": [SuperCommandLease],
  "conflicts": [SuperCommandConflict],
  "authority_scopes": [SuperAuthorityScope],
  "runtime_limits": SuperRuntimeLimits,
  "budget": SuperBudget,
  "capability_selection": [CapabilityFlag],
  "continuation_mode": ContinuationMode,
  "control_policy": ControlPolicy,
  "memory_scope": MemoryScope,
  "access_scope": AccessScope,
  "synthesis": SuperSynthesis | null,
  "verification": SuperVerificationSummary | null,
  "action_truth": ActionTruthRecord | null,
  "response_resources": [ResponseResource],
  "created_at": str,
  "updated_at": str
}
```

Status values:

```text
pending
active
commanding
waiting_for_leases
waiting_for_lanes
resolving_conflicts
synthesizing
verifying
complete
failed
blocked
cancelled
budget_exhausted
policy_stopped
```

Status rules:

- `commanding` means an owner is issuing or adjudicating commands.
- `waiting_for_leases` means accepted commands exist but have not acquired or
  renewed valid execution leases.
- `resolving_conflicts` means at least one command conflicts with another
  active or proposed command.
- `policy_stopped` means safety, confirmation, user stop, or governance policy
  stopped the graph before normal completion.

---

## 5. Owner Recursion Model

Schema name:

```text
super_multi_agent_owner_node_v1
```

Canonical shape:

```text
{
  "agent_id": str,
  "run_id": str,
  "parent_agent_id": str | null,
  "owner_path": [str],
  "spawn_depth": int,
  "heading": str,
  "objective": str,
  "assignment_reason": str,
  "model_token": str,
  "model_selection_source": "selected_default" | "owner_choice" | "guild_preset" | "fallback",
  "status": SuperNodeStatus,
  "authority_scope_id": str,
  "active_command_ids": [str],
  "child_agent_ids": [str],
  "budget_slice": SuperBudgetSlice,
  "action_truth": ActionTruthRecord | null,
  "started_at": str | null,
  "finished_at": str | null
}
```

Recursion rules:

- `root_owner_id` has `parent_agent_id = null`, `owner_path = [root_owner_id]`,
  and `spawn_depth = 0`.
- A sub-owner must have exactly one parent owner and one accepted `spawn_owner`
  command.
- `owner_path` must be acyclic. A repeated owner id or parent loop rejects the
  command.
- `spawn_depth` must be less than or equal to `runtime_limits.max_owner_depth`.
- Sub-owners may create workers, reviewers, or deeper sub-owners only when their
  inherited scope permits it and budget remains reserved.
- Parent owners may stop, pause, retry, or synthesize their descendant lanes, but
  all such actions must be commands in the ledger.

Worker/reviewer nodes may reuse the existing Multi Agent child/result shapes
where possible. Super adds recursive ownership and command governance around
those lanes; it does not replace the Phase 20 child-result contract.

---

## 6. Authority Scopes

Schema name:

```text
super_multi_agent_authority_scope_v1
```

Canonical shape:

```text
{
  "scope_id": str,
  "run_id": str,
  "agent_id": str,
  "parent_scope_id": str | null,
  "user_id": str,
  "project_id": str,
  "session_id": str,
  "turn_id": str | null,
  "nonstop_run_id": str | null,
  "owner_path": [str],
  "spawn_depth": int,
  "capability_selection": [CapabilityFlag],
  "allowed_tool_ids": [str],
  "memory_scope": MemoryScope,
  "access_scope": AccessScope,
  "control_policy": ControlPolicy,
  "resource_read_refs": [ResourceRef],
  "resource_write_refs": [ResourceRef],
  "package_refs": [ResourceRef],
  "budget_slice": SuperBudgetSlice,
  "confirmation_required": bool,
  "expires_at": str | null,
  "created_at": str
}
```

Inheritance rules:

- Child authority must be a subset of parent authority.
- A child can receive fewer capabilities, fewer tools, narrower memory/access,
  fewer resources, lower budget, stricter confirmation, and shorter expiry.
- A child cannot receive a capability that the parent lacks.
- A child cannot write a resource unless that resource is included in
  `resource_write_refs` or a parent command explicitly grants a scoped write
  target.
- Store/package authority remains user/project scoped and approval governed.
- Generated tool creation/testing remains governed by `create_tools` and must
  record registered/tested/visible truth before any descendant treats the tool as
  usable.
- Empty `capability_selection` means text-only/analysis-only for that lane.

Scope expansion requests are not auto-approved. They become blocked commands
with a visible reason and response-control options.

---

## 7. Command Identity

Schema name:

```text
super_multi_agent_command_v1
```

Canonical shape:

```text
{
  "command_id": str,
  "run_id": str,
  "root_command_id": str | null,
  "parent_command_id": str | null,
  "issuer_agent_id": str,
  "target_agent_id": str | null,
  "target_scope_id": str | null,
  "kind": SuperCommandKind,
  "status": SuperCommandStatus,
  "priority": int,
  "objective": str,
  "rationale": str,
  "expected_output": ChildExpectedOutput | SuperExpectedOutput,
  "required_capabilities": [CapabilityFlag],
  "required_tool_ids": [str],
  "resource_read_refs": [ResourceRef],
  "resource_write_refs": [ResourceRef],
  "budget_reservation": SuperBudgetSlice,
  "lease_id": str | null,
  "idempotency_key": str,
  "conflict_group": str | null,
  "rejection": SuperCommandRejection | null,
  "override": SuperCommandOverride | null,
  "created_at": str,
  "accepted_at": str | null,
  "started_at": str | null,
  "expires_at": str | null,
  "finished_at": str | null
}
```

Command kinds:

```text
spawn_owner
spawn_worker
spawn_reviewer
delegate_task
inspect_resource
mutate_resource
create_tool
use_tool
use_store
verify
synthesize
pause_lane
stop_lane
retry_lane
recover_lane
ask_user
adjust_budget
adjust_capabilities
```

Command statuses:

```text
proposed
queued
accepted
leased
running
complete
blocked
failed
rejected
expired
cancelled
superseded
overridden
```

Identity rules:

- `command_id` is globally unique within the run and stable after creation.
- `idempotency_key` is derived from run id, issuer, kind, target, objective
  hash, budget reservation, and a client/owner command nonce.
- `issuer_agent_id` must be an active owner in the same graph.
- `target_agent_id` must belong to the same graph when present.
- `root_command_id` traces the first command in a cascade.
- `parent_command_id` traces local command ancestry.
- A repeated idempotency key returns the existing command state. It must not
  execute the command twice.

---

## 8. Priority

Priority is a scheduling and conflict input, not authority expansion.

Recommended scale:

```text
0-19   background / optional
20-39  low
40-59  normal
60-79  high
80-99  urgent
100    user or safety control
```

Priority rules:

- User pause, user stop, explicit deny, safety stop, and policy stop have
  effective priority `100`.
- Root-owner commands outrank descendant-owner commands only when scopes and
  budgets are otherwise valid.
- A higher-priority command cannot bypass confirmation, capability selection,
  resource locks, budget limits, or project/session scope.
- When priorities tie, earlier accepted command leases win unless a policy rule
  says otherwise.
- Priority changes are commands and must be audited.

---

## 9. Leases And Expiry

Schema name:

```text
super_multi_agent_command_lease_v1
```

Canonical shape:

```text
{
  "lease_id": str,
  "command_id": str,
  "run_id": str,
  "agent_id": str,
  "scope_id": str,
  "status": "active" | "released" | "expired" | "revoked",
  "resource_locks": [SuperResourceLock],
  "budget_reserved": SuperBudgetSlice,
  "heartbeat_at": str | null,
  "expires_at": str,
  "created_at": str,
  "released_at": str | null
}
```

Lease rules:

- Mutating, tool-using, store-using, long-running, or child-spawning commands
  must acquire a lease before execution.
- Read-only analysis may run without a resource write lease, but still needs a
  command identity and budget accounting.
- Lease expiry turns the command into `expired` unless a recover command can
  prove idempotent continuation is safe.
- Heartbeats update only lease liveness; they do not prove progress.
- Released leases must include terminal command state and action truth.
- Revoked leases stop execution at the nearest governed interruption point.
- A backend restart must rebuild active/expired lease state from persistence
  before scheduling more work.

---

## 10. Conflict Detection

Schema name:

```text
super_multi_agent_command_conflict_v1
```

Canonical shape:

```text
{
  "conflict_id": str,
  "run_id": str,
  "kind": SuperConflictKind,
  "command_ids": [str],
  "resource_refs": [ResourceRef],
  "severity": "info" | "warning" | "blocking",
  "resolution": "unresolved" | "allow_parallel" | "serialize" | "reject_lower_priority" | "ask_user" | "override",
  "reason": str,
  "resolved_by_command_id": str | null,
  "created_at": str,
  "resolved_at": str | null
}
```

Conflict kinds:

```text
same_resource_write
read_after_write_risk
tool_mutation_overlap
store_install_overlap
budget_overcommit
capability_mismatch
scope_mismatch
duplicate_objective
recursive_loop
lease_overlap
nonstop_stop_conflict
```

Conflict rules:

- Two active write commands for the same durable resource are blocking unless
  the resource explicitly supports merge-safe parallel writes.
- Tool creation/update/delete/test commands conflict when they target the same
  tool id or reserved name.
- Store/package install/use conflicts are project scoped and cannot run hidden
  global installs.
- Budget reservations must be checked before command acceptance, not after
  execution.
- Duplicate objectives may be serialized, merged, or rejected, but cannot be
  executed twice without an audit reason.
- A conflict resolver can choose safe serialization. It cannot silently discard
  a lower-priority command without recording rejection or supersession.

---

## 11. Command Rejection Rules

Schema name:

```text
super_multi_agent_command_rejection_v1
```

Canonical shape:

```text
{
  "code": SuperCommandRejectionCode,
  "message": str,
  "safe_to_show": bool,
  "recoverable": bool,
  "required_user_action": str | null,
  "created_at": str
}
```

Rejection codes:

```text
invalid_identity
invalid_target
scope_expansion
capability_not_selected
tool_not_allowed
resource_not_in_scope
confirmation_required
budget_exhausted
budget_overcommit
lease_unavailable
lease_expired
conflict_blocked
recursive_depth_exceeded
recursive_loop
nonstop_paused
nonstop_stopped
project_or_session_unavailable
provider_unavailable
store_unavailable
policy_blocked
unsafe_payload
idempotency_conflict
unsupported_command
```

Reject when:

- The issuer is not an active owner in the graph.
- The target is outside the graph, project, session, user, or authority scope.
- The command asks for broader capabilities, memory, access, tools, resources,
  model authority, package authority, or budget than the issuer has.
- The command requires confirmation and confirmation has not been granted.
- A blocking conflict cannot be resolved by safe serialization.
- The command would exceed owner depth, active-owner count, command count,
  model-call, tool-call, wall-clock, cost, or no-progress limits.
- The command repeats an idempotency key with different material inputs.
- Nonstop, user, or policy stop has already closed the execution lane.

Rejected commands are terminal unless a later command explicitly changes the
blocking condition and records that change.

---

## 12. Override And Audit Rules

Schema name:

```text
super_multi_agent_command_override_v1
```

Canonical shape:

```text
{
  "override_id": str,
  "run_id": str,
  "command_id": str,
  "actor_type": "user" | "root_owner" | "parent_owner" | "policy" | "system_recovery",
  "actor_id": str,
  "kind": "approve" | "deny" | "pause" | "stop" | "retry" | "recover" | "raise_priority" | "lower_priority" | "replace" | "force_synthesize",
  "reason": str,
  "previous_status": str,
  "new_status": str,
  "action_truth": ActionTruthRecord,
  "created_at": str
}
```

Audit rules:

- Every accepted, rejected, expired, overridden, superseded, or failed command
  writes command audit state and graph action truth.
- User decisions are first-class overrides and must be visible in response
  controls/history.
- Parent owners may override descendant commands only inside inherited
  authority.
- Root owner replacement of a child plan must record which outputs were kept,
  rejected, or unverified.
- Policy/system overrides must be safe to show and must not include secrets,
  private tool arguments, raw tokens, or sensitive payloads.
- Override does not erase the original command. It appends a new audit record
  and terminal state transition.

---

## 13. Capability Envelope Inheritance

Super Multi Agent uses the same final capability axis as the rest of Forge:

```text
Use Existing Tools
Create Tools
Use Store
```

Inheritance matrix:

| Parent selection | Child may receive | Child may not receive |
| --- | --- | --- |
| `use_existing_tools` | Existing allowed Forge/project tools | Dynamic builder or store authority |
| `create_tools` | Governed create/update/test tool authority | Store/package authority unless also selected |
| `use_store` | Scoped store/package search/install/use | Tool creation unless also selected |
| Empty selection | Text-only analysis, ask, verify supplied context, no-op/stop | Any tool, store, package, or mutation claim |

Rules:

- Descendant capabilities are copied by value at command acceptance time.
- Later parent capability changes do not silently mutate already running
  descendant envelopes; they require an explicit adjust command.
- Capability Availability Resolver output can inform a command, but cannot
  grant authority that the selected modes do not permit.
- Missing capability under `I Choose` blocks for user decision before material
  work. Missing capability under `Forge Chooses` may only proceed if the
  selected modes authorize a safe use/create/store path.
- Risky/destructive/network/secret commands still honor confirmation policy.

---

## 14. Budget And Stop Policy

Schema name:

```text
super_multi_agent_runtime_limits_v1
```

Canonical shape:

```text
{
  "max_owner_depth": int,
  "max_owner_nodes_total": int,
  "max_owner_nodes_active": int,
  "max_worker_nodes_total": int,
  "max_worker_nodes_active": int,
  "max_commands_total": int,
  "max_active_leases": int,
  "max_graph_iterations": int,
  "max_wall_time_seconds": int | null,
  "max_model_calls": int | null,
  "max_tool_calls": int | null,
  "max_cost_usd": float | null,
  "max_consecutive_failures": int,
  "max_no_progress_commands": int
}
```

Budget rules:

- Defaults must be conservative in local dev and tests.
- Every accepted command reserves budget before execution.
- Unused reservations are released on terminal command state.
- Parent owners can subdivide but not exceed their budget slice.
- Budget exhaustion sets graph or lane status to `budget_exhausted` and writes
  action truth.
- Partial synthesis is allowed after budget exhaustion only when it clearly
  labels what is verified, failed, blocked, and unverified.

Stop policy:

- User stop propagates to root owner, all descendant owners, all active
  commands, and all active leases.
- Pause stops scheduling new commands and asks active leases to reach a governed
  interruption point.
- Policy stop is terminal unless a user or recovery flow explicitly creates a
  new run.
- A lane that reaches no useful next step must synthesize, ask, or stop; it must
  not spawn more owners to avoid admitting no progress.

---

## 15. Super + Nonstop Rules

Super Multi Agent may run inside Nonstop after Phase 24 implements runtime
support.

Rules:

- A Nonstop iteration may contain at most one active Super graph unless a later
  contract expands the lane model.
- The iteration is not complete until the Super graph is terminal or blocked in
  a way that requires user/policy input.
- Nonstop pause/stop propagates into the Super graph as priority-100 commands.
- Nonstop retry/recover must rebuild graph state, command ledger, leases,
  conflicts, budget reservations, latest synthesis, and action truth before
  scheduling any new command.
- Nonstop checkpoints store the command ledger summary, active/expired leases,
  conflicts, owner/worker terminal summaries, parent synthesis, resources,
  latest action truth, and next intent.
- The next Nonstop intent is written by the root owner after reading descendant
  terminal states. A child lane cannot directly set the Nonstop next intent.
- If a command is blocked by approval, budget, scope, provider, store,
  capability, or conflict, the Nonstop run becomes `blocked` or `paused` rather
  than continuing hidden work.
- If the graph reaches no useful next step, the Nonstop no-useful-next-step
  policy applies.

---

## 16. Response Controls And Resources

Phase 25 owns final UI implementation, but Phase 24 must expose enough data for
the UI to be truthful.

Response controls may include:

- inspect Super graph,
- inspect owner lane,
- inspect command,
- approve/reject command,
- edit command scope,
- retry/recover command,
- pause/stop lane,
- resolve conflict,
- release/renew lease,
- force synthesis,
- adjust budget,
- adjust capabilities,
- open Files,
- open Programs,
- open Tools,
- open Options.

Response resources may point to:

- command ledger snapshots,
- conflict records,
- lease records,
- owner lane summaries,
- worker/reviewer outputs,
- generated/tested tools,
- store/package resources,
- verification artifacts,
- parent/root synthesis.

The UI may render nested owners or command timelines. The contract requires
source data; Phase 25 owns presentation.

---

## 17. Persistence And Idempotency

Phase 24 should implement a Forge-owned governance service and store rather than
scattering command state across controllers.

Recommended service boundary:

```text
SuperMultiAgentGovernanceService
- create_graph(...)
- create_owner(...)
- propose_command(...)
- accept_command(...)
- reject_command(...)
- acquire_lease(...)
- heartbeat_lease(...)
- release_lease(...)
- detect_conflicts(...)
- resolve_conflict(...)
- record_command_result(...)
- synthesize_lane(...)
- synthesize_graph(...)
- pause_graph(...)
- stop_graph(...)
- retry_command(...)
- recover_graph(...)
```

Recommended persistence store:

```text
SuperMultiAgentRunStore
- graph records
- owner/worker/reviewer nodes
- command ledger records
- authority scopes
- lease records
- conflict records
- budget reservations
- override/audit records
- synthesis and verification records
- action truth
- idempotency keys
```

Idempotency rules:

- Command creation uses `command_id` plus `idempotency_key`.
- Lease acquisition is idempotent by command id and material lock set.
- Retrying a command must inspect prior action truth before replaying a
  non-idempotent mutation.
- Recovery reads persisted graph, command ledger, leases, conflicts, budget, and
  terminal lane states before scheduling more work.
- Parent synthesis is recomputable from persisted terminal descendant results
  and command outcomes.

---

## 18. Phase 24 Implementation Boundary

Phase 24 should implement the runtime minimum:

- `super_multi_agent_run_graph_v1` typed contract helpers or equivalent shape.
- A Forge-owned governance service/store for recursive owner graphs.
- Command ledger identity, idempotency, status transitions, and audit records.
- Authority-scope inheritance and subset validation.
- Conservative runtime limits and budget reservations.
- Lease acquisition/expiry/recovery behavior.
- Conflict detection/rejection for resource writes, tool mutation, budget,
  scope, capability, duplicate objective, recursive loop, and Nonstop stop.
- Recursive owner dispatch through the normal governed Forge runtime path.
- Worker/reviewer results compatible with existing Multi Agent child-result
  truth.
- Root/parent synthesis that preserves failed, blocked, expired, rejected, and
  unverified command truth.
- Super + Nonstop runtime support.
- Backend tests proving the command-governance matrix below.

Phase 24 should not implement:

- Phase 25 workspace nested graph UI.
- A new fourth agent mode.
- Unbounded recursion.
- Hidden command/state transport outside Forge persistence and action truth.

---

## 19. Phase 24 Acceptance Tests

Minimum backend test matrix:

| Test | Required proof |
| --- | --- |
| Recursive owner creation | Root owner can create a bounded sub-owner with valid owner path and spawn depth. |
| Scope inheritance | Child owner receives only subset capability, memory, access, tools, resources, and budget. |
| Scope expansion rejection | Command asking for broader authority is rejected with safe reason and action truth. |
| Command identity/idempotency | Repeated command idempotency key returns existing command without duplicate execution. |
| Lease expiry | Expired lease turns command terminal or recoverable without hidden continuation. |
| Resource conflict | Two write commands for the same resource serialize or reject lower-priority work. |
| Tool mutation conflict | Concurrent create/update/test/delete for same tool id is blocked or serialized. |
| Priority control | User stop/pause outranks owner commands; priority never bypasses policy. |
| Override audit | User/root/parent/policy override appends audit state and preserves original command. |
| Budget exhaustion | Budget reservation prevents overcommit and triggers honest partial synthesis. |
| Recursive loop prevention | Owner path cycles and excessive depth are rejected. |
| Nonstop propagation | Nonstop pause/stop/retry/recover propagates through graph commands and leases. |
| Parent synthesis | Root synthesis distinguishes verified, failed, blocked, expired, rejected, and unverified work. |
| Normal path preservation | Recursive owner/worker execution re-enters governed Forge runtime rather than bypassing tools or memory policy. |

Browser proof is Phase 25 work unless Phase 24 changes visible behavior.

---

## 20. Handoff

Phase 23 freezes Super Multi Agent as recursive command-governed orchestration.
The next phase may implement the runtime from this contract.

Proceed to:

```text
Phase 24 - Super Multi Agent runtime implementation
```
