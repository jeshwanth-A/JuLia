After reading the four files together, my read is: JuLia’s product contract is already mostly right, but the current runtime puts too much authority inside `ReactAgent.respond()` and too little in a platform-owned orchestration kernel. That mismatch is what produces the lossy inventory answers, weak follow-up continuity, advisory-only tool selection, planner leakage, and the lack of a real supervisor model.    

## 1. Diagnosis of the real architectural failures

### A. The controller lives inside one brain adapter instead of inside JuLia

The docs describe a clean authority split: JuLia owns state, persistence, permissions, execution, and truth; the brain decides what to do next and requests governed actions. The current React runtime collapses those layers into one monolithic per-turn loop that does prompt assembly, routing, tool execution, policy checks, memory updates, and response synthesis in the adapter itself. That means the “brain” is still acting like the control plane.   

### B. Cross-turn continuity is not authoritative state

`self.steps` is reset at the start of each `respond()`, prior tool observations are only injected through the prompt inside the same turn, text memory is appended as chat turns, and cross-turn reuse falls back to a special-case in-process `_last_inventory_results` cache. That is not durable memory; it is a mixture of ephemeral prompt state and adapter-local caching. It also is not brain-agnostic, so it breaks the multi-brain dream in practice even if the docs support it in theory.   

### C. Inventory truth is unsafe because the read contract is ambiguous

The failure report’s `list_tools` finding is not a small bug; it exposes a deeper contract failure. A tool that returns `count=73` while only returning the first 20 items is unsafe as a truth surface, because the controller can easily speak about the whole inventory while holding only a partial subset. That same ambiguity then infects follow-ups, grouping, and summaries. This is exactly the kind of thing a workspace-native operator must never do.  

### D. Tool selection is transport, not execution policy

`selected_tool_ids` is present in `AgentContext`, but in the runtime it is only serialized into prompt/runtime JSON and phrased as “prefer those tools when they fit the task.” There is no platform-enforced execution scope, no locked approval record, and no execution-time rejection of unapproved tools. So the system currently *mentions* user tool selection instead of *governing* tool execution with it.  

### E. The execution model is flat and serial, not orchestrated

The current runtime is a single-loop model/tool runner. Tool calls are extracted, then `_execute_tools()` iterates them sequentially. There is no task graph, no child-agent lifecycle, no parallel scheduling, no resource locking, no merge stage, and no durable execution scope beyond the current loop. That is why JuLia exposes CRUD and `spawn_agent` capability but does not *feel* like an orchestrator.  

### F. Internal/control-plane data is still on the user-plane path

The report shows `<system-reminder>` leakage, and the current runtime’s defense is post-hoc regex stripping. That is a patch, not a boundary. Worse, `AgentOutput.steps` includes raw `thought` strings, which means planner/internal reasoning is structurally present in a user-adjacent payload shape. A system that must never leak internal planner text cannot keep raw thought text in the same response envelope that powers the UI.  

### G. Intent handling is lexical because JuLia lacks a typed intent/discourse layer

The current inventory logic is driven by regex patterns and a narrow cached follow-up helper. That is why semantically similar prompts route differently. The real missing piece is not “better regexes”; it is a deterministic intent normalizer plus a discourse resolver that can map `them`, `per category`, and `how many per each` onto the same resource and operation.  

### The single-sentence diagnosis

JuLia’s docs define a **platform-owned operator**, but the current implementation still behaves like a **prompt-owned assistant loop**. That is the root cause.   

## 2. Target architecture for JuLia to behave more like OpenCode

What “more like OpenCode” should mean here is not copying a brand. It means adopting the architectural shape the report points toward: hard channel separation, a platform-owned execution kernel, typed observations, a real task graph, and brain adapters that *drive* the runtime instead of *being* the runtime.  

```text
User / Workspace UI
    ->
Turn Kernel (JuLia-owned)
    - intake + reference resolution
    - intent normalization + discourse resolution
    - inventory/truth query service
    - proposal / approval manager
    - task-graph planner
    - scheduler / executor
    - observation ledger + work-item updater
    - presentation composer
    ->
Brain Adapter (react / codex / opencode)
    - propose actions
    - decompose tasks
    - summarize results
    ->
Governed Executors
    - tool executor
    - child-agent executor
    - action log / truth writer
```

### Core rule

**Brains propose. JuLia decides scope and executes.**
That is already the philosophy in `hopeofjulia.md`; the runtime needs to be rebuilt so it is literally true at execution time, not just true in docs. 

### What should be platform-owned

Keep JuLia as the owner of:

* turn state
* observation history
* work item continuity
* permissions and confirmation boundaries
* selection locks
* action logs and truth payloads
* resource CRUD over files, visions, work items, views, tools, and agents

This already matches the architecture contract and governed resource model. The redesign should *reuse* those nouns instead of inventing a parallel abstraction layer.  

### What should be brain-owned

Reduce each brain adapter to three jobs:

* propose next steps
* decompose work into sub-tasks
* generate user-visible explanation from already-governed results

It should **not** own:

* persistence
* truth storage
* selection enforcement
* approval state
* raw user rendering rules
* authoritative continuity across turns

### Why this is OpenCode-like in the right way

The report’s OpenCode comparison is really about the separation of:

* controller state
* model reasoning state
* structured observations
* user-visible response

That should become JuLia’s kernel boundary, and then `react`, `codex`, and `opencode` can all plug into the same contract. The architecture contract already anticipates multi-brain attachment and keeps OpenCode as a separate engine surface, which is the right direction.   

## 3. Root-fix plan, not band-aids

The durable fix is:

1. **Promote JuLia’s truth surfaces from passive records to active control-plane state.**
   `work_item_record_v1`, `action_log_v1`, `action_truth_v1`, and the governed resource types should stop being “things we write after execution” and become the backbone of continuity and follow-up reuse. 

2. **Move orchestration out of `runtime_agent.py` and into a brain-agnostic Turn Kernel.**
   `ReactAgent.respond()` should stop being the place where persistence, routing, selection semantics, follow-up continuity, and execution policy are invented ad hoc. It should become an adapter entrypoint into platform services. 

3. **Replace prompt hints with enforced runtime scopes.**
   `selected_tool_ids`, confirmation policy, capability flags, and approved child-agent permissions must be execution-time constraints, not JSON shoved into the prompt.  

4. **Replace lexical follow-up handling with typed intent + referent resolution.**
   “Categorise them” should resolve through an explicit referent graph, not through regex luck or adapter-local caches. 

5. **Split internal trace from public output permanently.**
   Planner text, system reminders, developer traces, raw tool debug payloads, and user-visible response must become different channels with different storage and rendering rules.  

### What not to do

Do **not**:

* add more regexes to `_try_inventory_pre_route`
* add more prompt blocks to explain tool selection
* rely on `_strip_system_reminders()` as the fix
* keep growing `_last_inventory_results`
* expose `thought` fields and hope the UI never leaks them

Those are all patchwork on top of the wrong control-plane shape.  

## 4. Concrete changes

### 4.1 Observation / turn state

Introduce a platform-owned `TurnStateV1`, stored per session under the canonical session/state roots, not inside a brain instance. It should contain:

* `turn_id`, `session_id`, `parent_turn_id`
* raw user request
* normalized intent frames
* resolved references (`@file`, `#tool`, active view, active work item)
* execution scope
* proposal/approval state
* task graph reference
* observation references
* result references
* active `work_item_id`

`SummarizedMemory` can remain as a convenience summary for the brain, but it must be demoted to non-authoritative memory. The authoritative memory becomes `TurnState` plus observation/action truth.   

**Concrete runtime change:** replace the top of `respond()` with something like `turn = turn_kernel.start_turn(context, query)` and stop resetting the only meaningful execution state inside the adapter.

### 4.2 Tool-result persistence and follow-up reuse

Add an `ObservationRecordV1` or equivalent derived view over action logs. Every successful tool execution should persist:

* tool name and normalized args
* `action_log_id`
* `action_truth_v1`
* resource refs created/updated
* a reusable observation type (`inventory_snapshot`, `view_state`, `file_record`, etc.)
* freshness metadata
* a small public summary
* any aggregate facets computed from the result

Then follow-up reuse works by querying the observation ledger:

* “them” resolves to the last relevant observation
* if an observation is still fresh and complete, reuse it
* if incomplete or stale, refresh from the same tool contract

This makes follow-up continuity durable across refreshes, sessions, and even brain switches.   

**Example:** Turn 1 creates `tool_inventory_snapshot#abc` with `complete=true`, `total_count=73`, and aggregates by `category/tool_type/interaction_type`. Turn 2 “categorise them” resolves directly to that snapshot instead of reparsing the old prose response.

### 4.3 Inventory / list tool contracts

Split inventory into **enumeration** and **aggregation**.

**Enumeration contract**

* `list_tools_v2(cursor?, page_size?, filters?) -> {items, total_count, returned_count, next_cursor, complete, snapshot_id}`
* same pattern for agents/files/views/items/visions

**Aggregation contract**

* `summarize_tools(group_by="category" | "tool_type" | "interaction_type", filters?) -> {group_by, counts, total_count, snapshot_id}`

Rules:

* never return “count of all” with a silent partial subset
* if a page is partial, say `complete=false`
* aggregate queries should not require fetching all raw items client-side
* the contract should be generic across governed resource types, not tool-specific one-offs

This should replace the current unsafe count-plus-subset semantics.  

### 4.4 Tool selection / approval flow

Turn tool selection into a state machine:

`DISCOVER -> PROPOSE -> USER_LOCKED -> EXECUTING -> COMPLETE`

Add a platform `ExecutionScopeV1`:

* `allowed_tool_ids`
* `allowed_agent_ids`
* `approval_reason`
* `approved_by`
* `approval_source` (`user_selected`, `auto_safe`, `policy_required`)
* `expires_at` or turn scope

Then enforce it in the executor:

* if the brain calls an unapproved tool, reject it
* if the user already attached `#tool`, seed the proposal from that
* if multiple tools are viable, present a structured proposal before execution
* persist the locked selection so follow-ups know what tool family is in scope

Today `selected_tool_ids` is just prompt context; it needs to become a real execution contract.  

### 4.5 Multi-agent task allocation and parallel orchestration

Introduce a `TaskGraphV1` with node types such as:

* `inventory`
* `tool_call`
* `agent_task`
* `approval_wait`
* `merge`
* `work_item_update`

Child agents should receive:

* a narrowed execution scope
* input refs, not raw prompt soup
* a parent task id
* explicit output requirements

Parallelism should start conservatively:

* parallelize read-only inventory/analysis nodes first
* serialize or lock writes to shared resources
* merge through deterministic nodes that consume observation refs and output refs

Permission inheritance should be `child <= parent <= user-approved scope`. That matches the hope doc’s rule that child agents must not exceed parent permissions.  

### 4.6 Separation of internal system text vs user-visible output

Create explicit visibility tiers:

* `system_only`
* `brain_visible`
* `user_visible`

Then change payload shapes:

* raw planner trace goes to an internal trace store, never to `AgentOutput`
* tool results may contain `debug/internal` sections, but those never enter the public response envelope
* public response is composed from `user_visible` summaries plus refs to work items/action logs/resources
* keep regex stripping only as a last-ditch safety net, not as the architecture

Most importantly, remove raw `thought` from any public or frontend-default response structure. Replace it with a safe `ui_progress` or `public_step_summary`.  

### 4.7 Deterministic intent normalization for follow-up prompts

Add `IntentFrameV1`, for example:

* `resource = tool`
* `operation = aggregate`
* `group_by = category`
* `return_mode = counts`
* `referent = last(tool_inventory_snapshot)`
* `freshness = reusable`

Normalization examples:

* “categorise them” after tool inventory -> `tool / aggregate / group_by=category / return=keys_or_counts depending prior turn`
* “tools per category” -> `tool / aggregate / group_by=category / return=counts`
* “which tool categories are there” -> `tool / aggregate / group_by=category / return=keys`
* “group tools by type” -> `tool / aggregate / group_by=tool_type`
* “how many per each” after a category discussion -> inherit prior `group_by=category`

Important rule:

* `categorise/categories/category` => `category`
* `tool type/type` => `tool_type`
* `interaction` => `interaction_type`
* bare `type` without prior context should not silently drift between `tool_type` and `interaction_type`

This replaces the current regex lattice with a deterministic resource/operation/discourse model.  

## 5. Implementation sequence with phases

### Phase 0 — Freeze the new contracts and write the regression tests

Before major code changes, freeze the new read-model contracts and add regression tests from the failure report:

* no user-visible `<system-reminder>`
* exact tool inventory counts
* follow-up “categorise them” works after a prior count
* selected tools are enforced
* planner text is never present in public response payloads

### Phase 1 — Build the visibility firewall first

Do this first because leakage is a trust-killer.

* separate public response envelope from internal trace
* stop returning raw `thought`
* move system reminders out of renderable tool output paths
* keep sanitizer as fallback only

### Phase 2 — Add `TurnState` and observation dual-write

Keep the current runtime working, but dual-write:

* old `steps`
* new `TurnState`
* new `ObservationRecord` refs into action logs/truth payloads

Do not switch behavior yet; just start capturing authoritative continuity.

### Phase 3 — Replace inventory semantics and add the normalizer

* ship `list_*_v2` and aggregate inventory tools
* add deterministic intent normalization + discourse resolution
* route inventory/follow-up questions through the kernel, not through prompt heuristics

### Phase 4 — Introduce proposal/approval and execution scope

* proposal manager in backend/kernel
* UI for tool selection and approval
* executor enforcement of `ExecutionScopeV1`
* deprecate prompt-only `selected_tool_ids` behavior

### Phase 5 — Add task graph execution and child-agent orchestration

* task graph planner
* child-agent envelopes
* read-only parallelism
* merge nodes
* work item updates as the consolidation layer

### Phase 6 — Converge adapters onto the same kernel contract

Once the kernel exists, make `react`, `codex`, and `opencode` consume the same orchestration contract. Do not let each adapter reinvent turn continuity, approval semantics, or follow-up reuse. That is where the multi-brain story becomes real.  

## 6. Risks, migration strategy, and what to freeze as contracts first

### Main risks

* **Dual-state confusion during migration.** Old prompt-era behavior and new kernel behavior can diverge.
* **Stale observation reuse.** Follow-up reuse needs freshness rules and explicit snapshot completeness.
* **Storage growth.** Persisting observations and task graphs can bloat state unless summarized/compacted.
* **Concurrency conflicts.** Parallel child agents need locks or conflict detection for writes.
* **UI churn.** Proposal/approval UX can feel heavier if applied to every trivial action.

### Migration strategy

* dual-write first, switch read paths later
* shadow the new intent normalizer against live traffic before enforcing it
* migrate inventory/read-only flows before write flows
* keep compatibility aliases for old list endpoints temporarily, but mark them unsafe/deprecated
* roll out execution-scope enforcement behind a feature flag
* make React the reference migration path first, then converge Codex/OpenCode onto the same kernel

### Freeze these contracts first

Keep the existing frozen anchors:

* governed resource types
* `action_truth_v1`
* `brain_status_v1`
* `confirmation_policy_v1`
* work item / file / vision / saved view / action log contracts 

Add and freeze next:

* `turn_state_v1`
* `observation_record_v1`
* `inventory_page_v1`
* `inventory_aggregate_v1`
* `proposal_selection_v1`
* `execution_scope_v1`
* `response_envelope_v1`

### Do **not** freeze yet

* planner prompt text
* internal trace format
* merge heuristics
* scheduling strategy
* adapter-specific prompting details

Freeze the **interfaces** first, not the implementation tricks.

## Bottom line

JuLia does **not** need more prompt cleverness. It needs JuLia itself to become the orchestrator the docs already describe: platform-owned state, platform-owned truth, platform-owned approvals, platform-owned continuity, and brain adapters that operate *through* that kernel instead of simulating it inside a chat loop. The durable redesign is to demote `runtime_agent.py` from “the place where orchestration happens” to “one brain adapter over a real JuLia orchestration kernel.”    

Source files: [failure report](sandbox:/mnt/data/julia-current-state-failure-report-2026-03-20.md), [hopeofjulia](sandbox:/mnt/data/hopeofjulia.md), [runtime_agent.py](sandbox:/mnt/data/runtime_agent.py), [julia.md](sandbox:/mnt/data/julia.md)

