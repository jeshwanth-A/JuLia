# Forge Multi Agent Runtime Contract

Status: Phase 19 contract freeze
Date: 2026-05-12
Plan: `extra/docs/theplan.md`
Depends on: Phase 18 Single Agent gate
Next phase: Phase 20 Multi Agent runtime implementation

---

## 1. Contract Purpose

This document defines the final Multi Agent runtime topology for Forge.

Phase 19 is a contract-only phase. It does not implement runtime services,
frontend graph UI, child-agent scheduling, or Super Multi Agent recursion.

The contract target is:

```text
one owner agent
dynamic child allocation
inspectable child work
parent synthesis
governed verification
durable action truth
```

Multi Agent is not a set of fixed roles. It is not a decorative transcript
summary. It is a governed owner/child topology where the owner decides whether
delegation is useful, assigns bounded child work, receives inspectable outputs,
and synthesizes those outputs into the final response or next continuation
state.

---

## 2. Product Law

Multi Agent means:

```text
one owner agent dynamically allocates child agents
```

The owner may allocate zero, one, or many children within budget/runtime limits.
The child count is not fixed by product copy, guild presets, or hardcoded roles.
The owner remains responsible for the user-visible answer, action truth, and
continuation state.

Rules:

- There is exactly one owner agent for a Multi Agent run graph.
- Children are workers or reviewers, not second owner agents.
- Children cannot spawn other children in Multi Agent mode.
- Recursive ownership belongs only to Super Multi Agent.
- A child must return inspectable work or an explicit terminal reason.
- Parent synthesis must distinguish verified facts, failed work, blocked work,
  and unverified child claims.
- Budget, capability, memory, access, and confirmation policy flow downward from
  the owner. Children cannot expand authority.

---

## 3. Non-Goals And Forbidden Shortcuts

Phase 19 and Phase 20 must not introduce:

- A fourth agent mode.
- Public `Advanced Multi Agent` behavior.
- Fixed "researcher / coder / reviewer" theater as the runtime model.
- Hidden children whose only output is a chat summary.
- Child agents that bypass `AgentService`, `ToolManager`, confirmation policy,
  action truth, memory scope, response envelopes, or project/session scope.
- Super Multi Agent recursion, sub-owners, command leases, or command conflict
  handling.
- A separate workflow/template system outside the tool/capability model.
- Parent success claims when child verification failed, was skipped, or was
  blocked.

Guild presets may suggest headings, models, and guidance. They do not create a
fixed team and do not require the owner to spawn those children.

---

## 4. Runtime Graph

Schema name:

```text
multi_agent_run_graph_v1
```

Canonical shape:

```text
{
  "schema": "multi_agent_run_graph_v1",
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "turn_id": str | null,
  "nonstop_run_id": str | null,
  "taskation_mode": "multi_agent",
  "status": MultiAgentRunStatus,
  "owner_agent": MultiAgentNode,
  "children": [MultiAgentNode],
  "guild_presets": [GuildPreset],
  "runtime_limits": MultiAgentRuntimeLimits,
  "budget": MultiAgentBudget,
  "capability_selection": [CapabilityFlag],
  "continuation_mode": ContinuationMode,
  "control_policy": ControlPolicy,
  "memory_scope": MemoryScope,
  "access_scope": AccessScope,
  "synthesis": ParentSynthesis | null,
  "verification": MultiAgentVerificationSummary | null,
  "action_truth": ActionTruthRecord | null,
  "response_resources": [ResponseResource],
  "created_at": str,
  "updated_at": str
}
```

The graph is project/session scoped. It is attached to the turn that created it
and may also attach to a `nonstop_run_id` when Multi Agent runs inside Nonstop.

### 4.1 Status

```text
pending
active
allocating
waiting_for_children
synthesizing
verifying
complete
failed
blocked
cancelled
budget_exhausted
```

Status meanings:

| Status | Meaning |
| --- | --- |
| `pending` | Graph exists but no owner work has started. |
| `active` | Owner is inspecting context, planning, or executing direct work. |
| `allocating` | Owner is deciding or creating child task envelopes. |
| `waiting_for_children` | One or more child nodes are non-terminal. |
| `synthesizing` | Owner is combining terminal child outputs. |
| `verifying` | Owner or reviewer child is checking claims/artifacts. |
| `complete` | Parent synthesis is done and terminal truth is recorded. |
| `failed` | The graph cannot produce a valid synthesis because of a real failure. |
| `blocked` | Progress waits on user input, approval, credentials, capability, or scope. |
| `cancelled` | User stopped/cancelled this graph. |
| `budget_exhausted` | Child/runtime/tool/model budget was exhausted. |

---

## 5. Agent Nodes

Schema name:

```text
multi_agent_node_v1
```

Canonical shape:

```text
{
  "agent_id": str,
  "parent_run_id": str,
  "parent_agent_id": str | null,
  "role": "owner" | "child" | "reviewer",
  "heading": str,
  "task": str,
  "assignment_reason": str,
  "model_token": str,
  "model_selection_source": "selected_default" | "owner_choice" | "guild_preset" | "fallback",
  "guild_preset_id": str | null,
  "status": MultiAgentNodeStatus,
  "input": ChildTaskEnvelope | null,
  "output": ChildResult | null,
  "budget_slice": ChildBudgetSlice,
  "capability_selection": [CapabilityFlag],
  "memory_scope": MemoryScope,
  "access_scope": AccessScope,
  "control_policy": ControlPolicy,
  "action_truth": ActionTruthRecord | null,
  "started_at": str | null,
  "finished_at": str | null
}
```

Node role rules:

- `owner` appears exactly once.
- `child` performs delegated work.
- `reviewer` is an optional child whose task is verification/review.
- A reviewer is still a child-level node and cannot spawn descendants.

### 5.1 Node Status

```text
pending
active
complete
failed
blocked
cancelled
noop
```

`noop` is a valid terminal state only when the child explicitly explains why no
useful work was possible or needed. Silent no-ops are not valid.

---

## 6. Dynamic Child Allocation

The owner decides child allocation at runtime from:

- user objective,
- selected project/session context,
- selected files/tools/programs/resources,
- selected `capability_selection`,
- selected `continuation_mode`,
- selected `control_policy`,
- available models/providers,
- guild preset hints,
- current budget/runtime limits,
- current action truth and verification needs.

Allocation algorithm:

```text
1. Owner inspects objective and current context.
2. Owner decides whether delegation would materially improve the work.
3. Owner identifies bounded child tasks with inspectable expected outputs.
4. Owner chooses a model for each child from available configured models.
5. Owner assigns each child a budget slice and authority envelope.
6. Owner dispatches children through the governed Forge runtime path.
7. Owner waits for terminal child results, budget cutoff, or blockers.
8. Owner synthesizes child outputs and records verification truth.
```

Hard rules:

- Delegation is optional. If one owner can do the work better, spawn no child.
- Child tasks must be parallelizable or separable enough to justify delegation.
- Child tasks must have an expected output contract before execution.
- Child tasks must not be open-ended replicas of the original user prompt.
- The owner must record why each child was spawned.
- The owner must not spawn children just because `taskation_mode = multi_agent`.

---

## 7. Guild Presets

Guild presets are optional user/project hints for dynamic child allocation.

Schema name:

```text
multi_agent_guild_preset_v1
```

Canonical shape:

```text
{
  "preset_id": str,
  "heading": str,
  "model_token": str | null,
  "guidance": str | null,
  "enabled": bool,
  "priority": int | null
}
```

Rules:

- `heading` is a short human label, such as `Frontend Specialist`.
- `model_token` is a preferred child model, not an authority expansion.
- `guidance` is advisory prompt context, not system-level instruction authority.
- Disabled presets are ignored.
- The owner may use, ignore, combine, or override presets when action truth
  explains why.
- Presets never force a fixed child count or fixed role list.

If no guild preset fits, the owner still may spawn children with generated
headings and recorded assignment reasons.

---

## 8. Child Task Envelope

Schema name:

```text
multi_agent_child_task_envelope_v1
```

Canonical shape:

```text
{
  "child_task_id": str,
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "nonstop_run_id": str | null,
  "objective": str,
  "bounded_task": str,
  "context_summary": str,
  "input_resources": [ResponseResource],
  "expected_output": ChildExpectedOutput,
  "acceptance_check": str | null,
  "capability_selection": [CapabilityFlag],
  "allowed_tool_ids": [str],
  "memory_scope": MemoryScope,
  "access_scope": AccessScope,
  "control_policy": ControlPolicy,
  "model_token": str,
  "guild_preset_id": str | null,
  "budget_slice": ChildBudgetSlice,
  "idempotency_key": str,
  "created_at": str
}
```

Expected output shape:

```text
{
  "kind": "artifact" | "patch" | "report" | "verification" | "tool_output" | "analysis" | "noop",
  "description": str,
  "required_refs": [str],
  "must_verify": bool
}
```

The child receives only the context needed for its bounded task. It does not
receive broad memory, unrelated project files, provider credentials, or tool
authority outside inherited scope.

---

## 9. Child Result Contract

Schema name:

```text
multi_agent_child_result_v1
```

Canonical shape:

```text
{
  "child_task_id": str,
  "agent_id": str,
  "status": "complete" | "failed" | "blocked" | "cancelled" | "noop",
  "summary": str,
  "artifacts": [ResponseResource],
  "patches": [ResponseResource],
  "reports": [ResponseResource],
  "verification_results": [VerificationRef],
  "tool_outputs": [ToolOutputRef],
  "action_truth": ActionTruthRecord,
  "blocked_reason": str | null,
  "failed_reason": str | null,
  "noop_reasoning": str | null,
  "next_recommendation": str | null,
  "completed_at": str
}
```

A valid child result must include at least one of:

- an artifact reference,
- a patch reference,
- a report reference,
- a verification result,
- a tool output reference,
- a blocked reason,
- a failed reason,
- explicit no-op reasoning.

Plain prose without an inspectable result or explicit terminal reason does not
satisfy the contract.

---

## 10. Parent Synthesis

Schema name:

```text
multi_agent_parent_synthesis_v1
```

Canonical shape:

```text
{
  "summary": str,
  "child_result_refs": [str],
  "accepted_outputs": [str],
  "rejected_outputs": [str],
  "unverified_claims": [str],
  "blocked_paths": [str],
  "failed_paths": [str],
  "user_visible_result": str,
  "next_recommendation": str | null,
  "requires_user_choice": bool
}
```

Parent synthesis rules:

- The owner must read child terminal results before synthesizing.
- The owner must cite which child outputs informed the synthesis.
- Failed or blocked child work must be surfaced, not hidden.
- Unverified child claims stay marked as unverified.
- If verification fails, the parent output is `failed` or `blocked`, not
  "complete with caveats" unless useful verified work remains and the limits are
  explicit.
- The owner may produce a partial synthesis when budget/time limits are reached,
  but action truth must state that the graph ended by limit.

---

## 11. Verification And Review

Verification is a first-class graph behavior, not a cosmetic status.

The owner may verify directly when the check is simple. The owner may spawn a
reviewer child when independent review materially improves confidence.

Reviewer rules:

- Reviewer nodes inherit the same capability, memory, access, and budget limits.
- Reviewer nodes cannot mutate artifacts unless the owner explicitly assigns a
  repair task under selected capabilities and confirmation policy.
- Reviewer output must identify the claims/artifacts checked and the method.
- Reviewer failure or uncertainty must be reflected in parent synthesis.

Verification result shape:

```text
{
  "verification_id": str,
  "target_ref": str,
  "method": str,
  "result": "passed" | "failed" | "inconclusive" | "blocked",
  "evidence": [ResponseResource],
  "notes": str | null
}
```

`verified` action truth requires a concrete method and result. A child saying
"looks good" is not verification.

---

## 12. Budget And Runtime Limits

Child limits are runtime controls, not product roles.

Schema name:

```text
multi_agent_runtime_limits_v1
```

Canonical shape:

```text
{
  "max_children_total": int,
  "max_children_active": int,
  "max_reviewer_children": int,
  "max_spawn_depth": 1,
  "max_graph_iterations": int,
  "max_wall_time_seconds": int | null,
  "max_model_calls": int | null,
  "max_tool_calls": int | null,
  "max_cost_usd": float | null
}
```

Rules:

- `max_spawn_depth` is always `1` in Multi Agent.
- Active child execution must respect `max_children_active`.
- Reviewer count is bounded separately so review cannot consume all budget by
  accident.
- If limits are reached, the graph records `budget_exhausted`, synthesizes what
  is known, and exposes a continue/adjust-budget control when useful.
- Budget slices must be recorded per child and included in action truth.

Phase 20 may choose conservative local defaults for tests. Those defaults are
not a fixed product team size.

---

## 13. Capability Selection Interaction

The selected `capability_selection` applies to owner and children.

| Capability | Multi Agent behavior |
| --- | --- |
| `use_existing_tools` | Owner and children may use allowed existing Forge/project tools under normal tool authority. |
| `create_tools` | Owner or child may propose/create/update/test generated project tools only through governed tool creation and verification. |
| `use_store` | Owner or child may search/use/install store/package capabilities where routes and approvals allow. |
| Empty selection | Text-only Multi Agent: children may reason, inspect supplied context, write analysis, ask, or stop, but cannot claim tool execution. |

Capability rules:

- Children cannot receive a capability that the owner did not receive.
- The Capability Availability Resolver runs before delegation when missing
  capability is likely.
- Resolver output may become a child task only if the selected capability permits
  that path.
- Tool creation by a child must satisfy `registered + tested + visible result =
  usable`.
- Risky/network/secret/destructive tool use still requires approval unless an
  explicit trusted dev profile boundary permits it.
- Store/package installs are user/project scoped and must not become hidden
  global child authority.

---

## 14. Control Policy Interaction

### 14.1 Forge Chooses

When `control_policy = forge_chooses`, the owner may spawn safe child work within
budget and capability limits without pausing for every child, as long as:

- the child task is reversible or non-destructive,
- no approval boundary is crossed,
- cost/budget limits are respected,
- action truth records the allocation,
- the user can pause/stop from response controls.

If a child needs risky authority, missing credentials, broad access, external
writes, or budget expansion, the graph becomes `blocked` and surfaces controls.

### 14.2 I Choose

When `control_policy = i_choose`, the owner may prepare a delegation proposal but
must wait before material child execution when delegation changes cost, tools,
files, store state, generated tools, or long-running behavior.

The response-control surface should expose:

- proposed child heading,
- proposed model,
- bounded task,
- expected output,
- capability/budget needs,
- approve/edit/skip actions.

---

## 15. Nonstop Interaction

Multi Agent can run inside Nonstop after Phase 20 implements the runtime.

Rules:

- A Nonstop iteration may contain one Multi Agent graph.
- The iteration is not terminal until the owner synthesis is terminal or the
  graph is blocked/failed/budget-limited.
- Pause/stop propagates from Nonstop to the graph and all active children.
- Nonstop checkpoints store graph status, child terminal summaries, parent
  synthesis, action truth, resources, and next intent.
- Retry/recover must use persisted graph/action-truth state and idempotency keys.
- The next Nonstop intent is written by the owner, not by a child directly.
- If a child is blocked, the owner decides whether to synthesize partial work,
  ask the user, adjust the plan, or stop.

Multi Agent + Nonstop remains non-recursive. Super Multi Agent is required before
children can become owner agents.

---

## 16. Memory And Scope

Memory is context, not authority.

Rules:

- The owner receives memory according to the selected memory scope.
- Children receive bounded memory summaries relevant to their task.
- Children cannot expand memory scope or request all-project context unless the
  owner already has that scope and the child task requires it.
- Child outputs may become memory candidates only after parent synthesis or a
  governed extraction step.
- Failed, blocked, or unverified child work must not be saved as durable truth
  without its status.
- Project/session/user identifiers must be persisted on every node and result.

---

## 17. Persistence And Idempotency

Phase 20 should implement a Forge-owned graph service rather than scattering
child state across controllers.

Recommended service boundary:

```text
MultiAgentRunService
- create_graph(...)
- allocate_children(...)
- start_child(...)
- record_child_result(...)
- synthesize_graph(...)
- verify_graph(...)
- pause_graph(...)
- stop_graph(...)
- retry_child(...)
- recover_graph(...)
```

Recommended persistence store:

```text
MultiAgentRunStore
- project/session scoped graph records
- node records
- child task envelopes
- child results
- parent synthesis
- verification results
- action truth
- idempotency keys
```

Idempotency rules:

- Child task creation uses `child_task_id` plus `idempotency_key`.
- Retrying a child must not replay non-idempotent tool mutations without checking
  previous action truth.
- Parent synthesis is recomputable from persisted terminal child results.
- Recover reads graph state, last child results, parent synthesis, and action
  truth before scheduling more work.

---

## 18. Response Controls And Resources

Multi Agent response controls may include:

- inspect graph,
- inspect child,
- approve child plan,
- edit child task,
- retry child,
- skip child,
- verify result,
- synthesize now,
- continue,
- pause,
- stop,
- adjust budget,
- adjust capabilities,
- adjust guild preset,
- open Files,
- open Programs,
- open Tools,
- open Options.

Response resources may point to:

- child reports,
- child-created files,
- child tool outputs,
- generated/tested tools,
- store/package capabilities,
- verification artifacts,
- parent synthesis.

The UI may render a nested thread or graph. The contract requires the data shape;
Phase 21 owns final workspace rendering.

---

## 19. Phase 20 Implementation Boundary

Phase 20 should implement the runtime minimum:

- `multi_agent_run_graph_v1` contract helpers or equivalent typed shape.
- A Forge-owned service/store for graph lifecycle.
- Owner allocation through the existing agent/runtime path.
- Child task envelopes with model assignment and inherited scope.
- Child execution that preserves Forge governance.
- Child result persistence.
- Parent synthesis.
- Verification/reviewer child support.
- Action truth per child and parent.
- Capability/continuation/memory scoping.
- Backend tests proving dynamic allocation and synthesis.

Phase 20 should not implement:

- Phase 21 workspace graph UI polish.
- Super Multi Agent recursive owner agents.
- Command-governance leases/conflicts.
- A fourth agent mode.

---

## 20. Phase 20 Acceptance Tests

Minimum backend test matrix:

| Test | Required proof |
| --- | --- |
| Dynamic allocation | Owner can choose zero, one, or multiple children based on task shape and limits. |
| Child model assignment | Child nodes record model token and selection source. |
| Guild preset hint | Enabled preset can guide heading/model/guidance without forcing a child. |
| Scope inheritance | Child task inherits project/session/user, memory, access, capability, and control policy. |
| Capability gating | Child cannot use/create/store tools outside selected capabilities. |
| Child result contract | Complete/failed/blocked/noop children return inspectable terminal records. |
| Parent synthesis | Owner synthesizes terminal child outputs and preserves failed/blocked/unverified truth. |
| Reviewer child | Optional reviewer verifies a target and records concrete evidence/result. |
| Budget limits | Child count/active/cost/tool limits block or stop cleanly with action truth. |
| Nonstop handoff | A Multi Agent graph can attach to a Nonstop iteration without completing the iteration early. |
| No recursion | Multi Agent children cannot spawn children or become owner agents. |

Browser proof is Phase 21 work unless Phase 20 changes visible behavior.

---

## 21. Handoff

Phase 19 freezes Multi Agent as model-driven dynamic delegation. The next phase
may implement runtime orchestration from this contract.

Proceed to:

```text
Phase 20 - Multi Agent runtime implementation
```

