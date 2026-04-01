Your diagnosis is **mostly correct**, with one important addition: JuLia is not missing the right pieces. It already has many of them. What it lacks is a single runtime spine that owns the turn in the right order. Right now the live path is still dominated by `ReactAgent.respond()` and a post-hoc `AgentService.query()` wrapper, while capability, interaction, proposal/scope, task graph, and public-response systems sit beside that loop instead of above it. That is why JuLia feels like it has capabilities but not yet a coherent operational “soul.” (`runtime_agent.py:781-898, 1151-1316`; `agent_service.py:289-325`; `response_interaction_v1.py:10-415`; `proposal_manager.py:52-192`; `task_graph_service.py:143-216, 422-476`; `presentation_composer.py:18-63`).      

## Section A - What JuLia is now

At the repository level, JuLia is already framed the right way. `README.md` describes a web-first CAD assistant stack whose runtime state is first-class and whose authority stays with JuLia over files, visions, work items, views, tools, and action logs. It also says the platform, not attached adapters, retains authority over state, tool execution, permissions, and audit. That is not a toy-assistant framing; it is a real workspace-runtime framing. (`README.md:3-18, 55-80`). 

But the live service path is still much thinner and more ad hoc than that architecture implies. `AgentService.query()` normalizes text, builds `AgentContext.from_legacy`, calls `runtime.agent_manager.respond(cleaned, agent_context)`, blindly does `asdict(output)`, mines IDs out of `steps`, and only then creates a work item from the returned payload. Also, `AgentService` has no constructor at all, which lines up directly with the reported `AgentService() takes no arguments` test drift. (`agent_service.py:83, 289-325`; prompt report at `julia-gpt54-master-planning-prompt.md:48-54`).  

Inside the main agent, the turn is still model-led. `ReactAgent.respond()` only does deterministic pre-routing for inventory/list-count style queries; otherwise it builds a large system prompt, injects capability matrix JSON, confirmation policy JSON, runtime state, project state, and output-discipline instructions, then asks the model what to do. If tool calls come back, policy is evaluated afterward and execution follows; if no tool calls come back, the model’s text becomes the answer. In other words, capability and policy are present, but mostly as prompt context and execution-time checks, not as the primary controller of action selection. (`runtime_agent.py:781-898, 1151-1316`). 

The strongest part of the current system is `ToolManager`. It already computes effective agent capabilities, exposes a structured confirmation policy, exposes a structured capability matrix with backend/UI surfaces, classifies tools into `choose/configure/toggle`, publishes full tool schemas, and owns audited execution with cost approval and runtime logging. That means the repo already has a serious execution substrate and authority boundary. The problem is not absence of capability governance; it is that the hot turn loop does not let that governance own the turn early enough. (`tool_manager.py:311-364, 532-685, 727-744, 1178-1261`). 

The same pattern shows up elsewhere. A rich `ResponseInteractionCanvas` exists, with typed blocks, typed actions, stored state, and explicit rehydrate behavior. `ProposalManager` can persist proposal selections, lock approved tools and agents into an `ExecutionScope`, and inherit scope across follow-up turns. `TaskGraphService` can create child-agent envelopes, enforce scope, batch governed execution, parallelize safe work, and merge outputs by observation refs. `PresentationComposer` can firewall and compose a public response envelope. Those are not hypothetical ideas; they are already in the code. But in the hot path you attached, they are not the layer that decides the turn. (`response_interaction_v1.py:10-415`; `proposal_manager.py:52-327`; `task_graph_service.py:143-216, 393-476, 478-560, 721-853`; `presentation_composer.py:18-63`).    

So JuLia today is best described as **a contract-rich workspace runtime wrapped around a ReAct-style model loop**. That is already a lot better than a generic chatbot, but it is not yet the capability-native workspace intelligence you want.

## Section B - What JuLia should become

JuLia should become a **capability-native turn kernel**.

That means the turn owner is no longer “whatever the model decides after reading a big system prompt.” The turn owner becomes a runtime orchestrator that first loads prior state, current capabilities, approved scope, and workspace facts; then classifies the user’s request into an action class; then either executes, proposes, delegates, or asks for steering; and only after that composes the user-facing reply.

In that target shape, the LLM is still important, but its role changes. It becomes a bounded reasoning component inside the kernel, not the sovereign authority over the turn. It can help resolve underspecified intent, fill parameters, generate plans, or narrate results, but it does not get to decide whether CRUD exists, whether scope is approved, whether a child agent may be spawned, whether parallel execution is safe, or whether internal thoughts become public.

The response itself should stop being mostly prose plus parsed markers. It should become a normal continuation surface. The standard result of a meaningful turn should be: a work item or other durable runtime object, a response interaction canvas, optional previews, and a public response envelope. The next turn should rehydrate from those objects, so the user can steer with “option 2,” “same thing but wider,” “rerun only the read-only checks,” or “apply this scope and continue,” rather than restating the whole task.

And parent-agent orchestration should stop looking like “tool use that happens to mention agents.” It should look like governed graph execution: parent owns user contract, scope, graph, locks, merge, and public answer; children own bounded subtasks only.

## Section C - Root gaps and failure modes

**1. Control-loop inversion.**
The current loop asks the model to choose actions first, then validates after. `ReactAgent.respond()` builds prompt state, calls the LLM, extracts tool calls, and only then evaluates policy. That is the opposite of the target architecture, where capability and scope must arbitrate the turn before the model gets broad initiative. (`runtime_agent.py:834-880, 1151-1223`). 

**2. Multi-tool governance is weaker than it looks.**
There is a subtle but important gap: policy is evaluated only against `tool_calls[0].name`, but `_execute_tools()` then iterates over every extracted tool call. So the turn-control layer classifies the first tool, while the executor may run the full batch. That is not the kind of governance you want if JuLia is going to feel like a serious runtime. (`runtime_agent.py:868-880, 1841-1870`). 

**3. Interaction contract drift.**
`response_interaction_v1.py` defines a real interaction canvas with blocks, actions, state, response-bar view, and rehydrate semantics. But `AgentOutput` has no `response_interaction` field, and `_build_output()` still parses legacy text sections like `CLARIFY`, `PROPOSE_TEST`, and `CUSTOM_TEST`. That means the repo has a contract-native interaction model, but the main agent is still speaking an older text-parsing dialect. (`response_interaction_v1.py:10-415`; `runtime_agent.py:358-367, 1269-1316, 1921-2034`).  

**4. Public/private boundary drift.**
`PresentationComposer` exists specifically to sanitize text, build public steps, summarize observations, and attach response interaction through a visibility firewall. But `AgentService.query()` returns raw `asdict(output)` and persists raw `steps`, while `_steps_to_dict()` includes the agent’s raw `"thought"` field. So the safe public envelope exists, but the attached hot path is not using it as the mandatory final gate. (`presentation_composer.py:18-63`; `runtime_agent.py:1951-1973`; `agent_service.py:289-325`).   

**5. Work-item inversion.**
JuLia’s own output-discipline prompt says the response/message is “transport only” and the work item is usually the product object. But the service path still creates the work item after the agent has already completed the turn. So the repository vocabulary wants work-item-centric operation, while the implementation still treats the work item as a wrapper added afterward. (`runtime_agent.py:1272-1290`; `agent_service.py:303-322`).  

**6. Proposal and scope are not yet the hot-path gate.**
`ProposalManager` already knows how to create proposals, lock approved selections into `ExecutionScope`, mark turns executing/complete, describe selection state, and inherit scope across turns. That is exactly the governance substrate you want. But in the files you attached, the live path does not use it before tool execution. (`proposal_manager.py:52-208, 237-327`; `agent_service.py:289-325`; `runtime_agent.py:781-898`).   

**7. Task graph is powerful, but not yet the owner of the turn.**
`TaskGraphService` can enforce child scope, build governed batches, run parallel work through `ThreadPoolExecutor`, compute read-only vs exclusive conflict policy, and merge outputs by observation refs. But one of its main entry points, `materialize_execution_graph()`, builds a graph from `raw_steps` and `observation_records`, which is a strong sign that the current graph layer is still at least partly retrospective—deriving structure from what the ReAct loop already did—instead of prospectively planning the turn up front. (`task_graph_service.py:143-216, 218-391, 422-560, 721-853`). 

**8. Child-agent delegation is still tool-shaped.**
`ToolManager` registers `spawn_agent` as a normal tool and `_handle_spawn_agent()` just registers a child agent through the controller. Meanwhile `TaskGraphService` already has the more correct pattern: a child envelope with an enforced subset scope and an `observation_refs_only` output contract. So delegation currently exists in two conceptual forms, and the less-governed/tool-shaped one is the one closer to normal execution. (`tool_manager.py:1869-1891, 3665-3687`; `task_graph_service.py:143-216, 393-420`).  

**9. API/output contract brittleness is real, not hypothetical.**
The prompt reports two failing-test signals: `AgentService() takes no arguments` and `asdict() should be called on dataclass instances`. Both are directly consistent with the attached code: `AgentService` has no constructor, and `query()` unconditionally does `asdict(output)`. The separate `RouteCandidateRecord` export issue was reported in the prompt, but I cannot verify it from the attached implementation files alone. (`agent_service.py:83, 289-300`; prompt report at `julia-gpt54-master-planning-prompt.md:48-54`).  

The short version of all of this is: **the repo has most of the right systems, but the wrong layer is still in charge.**

## Section D - Target turn state machine

Here is the turn sequence I would make canonical.

1. **Observe request or continuation event.**
   Accept either a fresh user message or a continuation action from a prior response-interaction canvas.

2. **Rehydrate prior context.**
   Load current turn, prior work item, prior response interaction canvas, current proposal selection, current execution scope, relevant observation refs, and active agent/runtime settings.

3. **Open the turn anchor early.**
   Create or attach the work item at turn start, not at turn end. The work item becomes the turn’s durable anchor from the beginning.

4. **Build a capability and authority snapshot.**
   Ask the runtime for: effective capability envelope, enabled tools, CRUD surfaces, confirmation policy, current availability, and inherited scope. This is where `ToolManager.get_capability_matrix()` and `ProposalManager.get_current_execution_scope()` become first-class inputs.

5. **Resolve intent into action candidates.**
   Normalize the request into one of a small number of action classes:

   * chat-only explanation
   * inspect/inventory
   * first-party CRUD
   * executable tool
   * proposal-required
   * child-agent task
   * governed task graph
   * continuation-only state patch

6. **Arbitrate action class before free-form model initiative.**
   This is the key inversion. The runtime decides the class first. The model may assist only if the arbiter cannot deterministically decide, or if parameters/plan details need reasoning.

7. **Decide interaction timing.**
   Decide whether interaction is needed:

   * **before action** when scope, option selection, or missing configuration is required
   * **after first move** when JuLia can safely inspect or produce previews before asking the user to steer
   * **not at all** for safe, routine, single-path execution

8. **Create or update proposal/scope if required.**
   If the chosen action needs approved tools, approved child agents, or a bounded multi-step plan, create a proposal and either:

   * lock the approved selection into an execution scope, or
   * return an interaction canvas that captures the selection without execution yet.

9. **Plan the execution graph.**
   Build a task graph prospectively, not from raw post-hoc steps. Represent inventory, CRUD/tool calls, child-agent tasks, approval waits, merge, and work-item update as explicit nodes with locks and dependency edges.

10. **Execute under governance.**
    Run serially by default. Allow parallel execution only when nodes are read-only or have disjoint exclusive locks. Child-agent nodes always receive a derived child envelope with narrower scope than the parent.

11. **Merge and persist.**
    Merge by observation refs, update the work item, record observations, update proposal state, update graph state, and persist continuation anchors.

12. **Build the response interaction canvas.**
    Emit the next-step steering surface: choices, toggles, config form, previews, continuation actions, and rehydrate metadata.

13. **Compose the public response envelope.**
    Run the final payload through `PresentationComposer` and the visibility firewall. Public output is composed last, not returned raw from the agent.

14. **Mark the turn as complete, waiting, or continuable.**
    A turn can end in complete, waiting-for-selection, waiting-for-approval, or ready-for-follow-up. Continuation is a normal state, not a special case.

That is the operational spine JuLia is missing.

## Section E - Target architecture

### E1. Core runtime spine

I would introduce a new central orchestrator in the kernel layer, something like `system/kernel/turn_orchestrator.py`.

Its job is to own the sequence above. `AgentService.query()` becomes thin: validate input, build a request object, call the orchestrator, return the public envelope plus any compatibility fields still needed during migration.

The orchestrator should depend on existing repo pieces rather than replacing them:

* `ToolManager` remains the authority for capability exposure, tool schemas, confirmation policy, and execution truth.
* `ProposalManager` remains the authority for proposal selection and execution scope.
* `TaskGraphService` remains the authority for governed graph execution and merge semantics.
* `PresentationComposer` remains the authority for public response composition.
* `ReactAgent` is demoted from turn owner to bounded reasoning adapter. It can help with parameter filling, option generation, plan drafting, or narrative synthesis inside a chosen action class. (`tool_manager.py:532-685, 1178-1261`; `proposal_manager.py:52-327`; `task_graph_service.py:143-560`; `presentation_composer.py:18-63`).    

### E2. Capability-driven action selection and CRUD vs tool arbitration

The runtime needs a deterministic `ActionArbiter`.

Its rule should be:

* If the request targets a JuLia-owned entity and maps to an existing first-party surface, prefer **CRUD**.
* If the request targets an executable capability, prefer **tool execution**.
* If the request needs approved breadth or branching, prefer **proposal/scope**.
* If the request naturally decomposes into independent bounded subproblems, prefer **task graph**.
* If the request is purely explanatory or blocked, prefer **chat**.

This matters because today the model is being asked to infer too much of JuLia’s own ontology. But `ToolManager.get_capability_matrix()` already exposes backend APIs, UI surfaces, enabled tools, and capability toggles, and the repo README already asserts JuLia authority over first-party objects. So the runtime should not ask the model to “discover” whether a work-item or vision CRUD path exists. It should already know. (`tool_manager.py:577-685`; `README.md:13-18, 55-80`).  

The practical arbitration rule I would use is:

* **CRUD** for files, items, work items, views, visions, tools, and agents when the user is clearly operating on JuLia-owned objects.
* **Tool** for execution capabilities like `read_file`, `run_script`, `generate_model`, `generate_image`, tests, conversions, and similar actions.
* **Proposal** when there are multiple plausible branches or when the action would widen scope.
* **Task graph** for multi-branch inspection, multi-agent decomposition, or any governed multi-step execution.
* **Chat** only when no stateful action is appropriate.

### E3. Interactive response capture as the everyday layer

This is where the current code gives you a gift: the repo already has both a response-interaction contract and runtime tool metadata that includes `interaction_type`.

So do not make interaction a UI afterthought. Make it the default continuation surface.

My principles would be:

* Use a **`choice_group`** when the user is selecting between distinct routes, artifacts, candidates, or next actions.
* Use a **`toggle`** only for lightweight booleans that do not need validation and do not explode the UI.
* Use a **`config_form`** when more than one parameter matters, validation matters, or the user will probably tweak values repeatedly.
* Use a **preview block** whenever the turn produced or will affect a durable object: model preview, file preview, workspace preview, artifact preview.
* Always include one clear continuation action: usually “continue with selection” or “apply selection.”
* Keep one response bar focused on the next decision, not the whole universe of possible controls.

That last point is how you avoid chaos. The canvas should not expose everything. It should expose the **next steering surface**.

The state model should be:

* `work_item_id` / `work_item_ref`
* `turn_id`
* `canvas_id`
* selected options and field values
* relevant observation refs
* relevant artifact/file/model refs
* optional proposal/scope refs

Then follow-up turns can rehydrate and accept terse human steering:

* “option 2”
* “apply the default”
* “same but increase thickness to 6 mm”
* “continue only with read-only checks”

The contract already supports this with `state`, `actions`, `response_bar`, and `rehydrate`. `ToolManager` already exposes interaction types and schemas that can seed the UI shape. (`response_interaction_v1.py:13-40, 193-415`; `tool_manager.py:727-744, 1178-1199`).  

### E4. Follow-up continuation using prior interaction state

Continuation should not be “another prompt.” It should be “the same work item, same turn lineage, new state patch.”

That means:

* `ProposalManager._inherit_scope_for_turn()` should be treated as a core continuation primitive, not a side helper.
* `ResponseInteractionCanvas.rehydrate` should be used to restore prior steering state.
* The orchestrator should interpret short follow-ups against the active canvas/work item first, and only fall back to fresh-intent resolution if there is no active continuation context. (`proposal_manager.py:151-192, 298-327`; `response_interaction_v1.py:319-415`).  

### E5. Parent-agent governance, child-agent scope, and safe parallelism

The parent agent should own:

* the user contract
* action-class choice
* proposal creation and locking
* execution scope
* graph construction
* resource locks and conflict policy
* merge semantics
* final work-item update
* final public answer

Child agents should own only:

* a bounded subtask
* a narrower allowed tool subset
* their local observation production

They should **not** own:

* scope expansion
* final merge policy
* public response composition
* autonomous broadening of the task

`TaskGraphService.build_child_agent_envelope()` already points to the right model: enforce the parent scope, derive a narrower child scope, and require `observation_refs_only` output. Keep that. Do not loosen it. (`task_graph_service.py:143-216`). 

Parallelism should be allowed only when one of two things is true:

* all executable nodes are read-only, or
* write nodes have disjoint locks and an explicit governed parallel policy

The current graph code already has the right concepts for this: read-only detection, resource locks, shared vs exclusive conflict policy, and scheduling policies for serial vs parallel read-only vs governed parallel. Those semantics are worth preserving. (`task_graph_service.py:478-514, 721-853`). 

My merge rule would be strict:

* children return observation refs and status
* parent performs deterministic merge
* parent alone decides final durable updates and public output

### E6. Clean public response composition

Every public response should go through `PresentationComposer`. No exceptions.

That means raw `steps` and raw `thought` are private runtime material. They may remain stored internally for debugging or audit if you want, but they should not be part of the public payload contract. The public layer should be:

* `public_text`
* public step summary
* observation summary
* `work_item_ref`
* `response_interaction`
* status

The important design point is that truthfulness and interaction richness should survive, while planner trace and internal orchestration never leak. `PresentationComposer` already exists for exactly that. (`presentation_composer.py:18-63`). 

## Section F - File-by-file implementation plan

### Phase 0 - Repair the hot path contract before bigger changes

**Goal:** Remove the obvious drift that is already breaking or plausibly breaking tests.

**Main files to change:**
`dev/backend/services/agent_service.py`

**Rewrite vs lightly edit:**
Rewrite `AgentService.query()` substantially. Add explicit output normalization so it accepts either dataclass output or mapping output. Add a real constructor if your test suite expects injected dependencies. Keep the public method names stable.

**Invariants:**
Current API entry points stay callable. Existing callers that expect `response`, `tags`, `steps`, `work_item_id`, and `work_item_ref` should still get them during the transition.

**Tests:**
Make the reported `AgentService() takes no arguments` and `asdict() should be called on dataclass instances` failures green first. Those two are directly consistent with the attached code and should be fixed before architectural refactors pile on. (`agent_service.py:83, 289-325`; prompt signal at `julia-gpt54-master-planning-prompt.md:48-54`).  

### Phase 1 - Install a real turn orchestrator

**Goal:** Move turn ownership out of `ReactAgent.respond()` and into a kernel-level orchestrator.

**Main files to change:**
New `system/kernel/turn_orchestrator.py`
`dev/backend/services/agent_service.py`
`agents/implementations/react/runtime_agent.py`

**Rewrite vs lightly edit:**
Rewrite `agent_service.py` to call the orchestrator. Rewrite large parts of `runtime_agent.py` so it is no longer the top-level turn owner; keep it as a bounded reasoning/plan helper. Do not heavily rewrite `ToolManager`.

**Invariants:**
`ToolManager` remains the sole authority for actual tool execution, approval, and audit. Inventory fast paths can remain, but they should become orchestrator-owned, not agent-owned.

**Tests:**
Add hot-path integration tests proving that a clear first-party CRUD request does not require model-led tool discovery, and that capability/scope are loaded before action selection.

### Phase 2 - Make response interaction canonical

**Goal:** Replace legacy parsed text markers as the main steering mechanism.

**Main files to change:**
`system/contracts/response_interaction_v1.py`
`system/kernel/presentation_composer.py`
`dev/backend/services/agent_service.py`
`agents/implementations/react/runtime_agent.py`

**Rewrite vs lightly edit:**
Lightly edit `response_interaction_v1.py` only if contract gaps appear; it is already strong. Lightly edit `presentation_composer.py` if needed, but mostly wire it in. Rewrite the output side of `runtime_agent.py` so it stops treating `CLARIFY/PROPOSE_TEST/CUSTOM_TEST` as the normal interaction channel. (`runtime_agent.py:1269-1316, 1921-2034`; `response_interaction_v1.py:10-415`; `presentation_composer.py:18-63`).   

**Invariants:**
Plain text replies still work. The UI can still render a purely textual answer when no interaction canvas is necessary.

**Tests:**
Make the response-interaction contract round-trip cleanly. Test `rehydrate`, state persistence, continuation actions, and response-bar layout.

### Phase 3 - Put proposal and execution scope in front of governed execution

**Goal:** Make approved scope a precondition, not a side record.

**Main files to change:**
`system/kernel/proposal_manager.py`
`system/kernel/turn_orchestrator.py`
`dev/backend/services/agent_service.py`

**Rewrite vs lightly edit:**
Mostly light edits in `proposal_manager.py`; the core mechanics already exist. The real change is integration: the orchestrator must call it before graph execution or child-agent delegation.

**Invariants:**
Destructive/external confirmation boundaries remain at least as strict as they are now. Do not weaken confirmation policy while wiring scope.

**Tests:**
Selection lock persists approved tool/agent ids; inherited scope works for follow-up turns; out-of-scope tools and agents are blocked; proposal state transitions go `PROPOSE -> USER_LOCKED -> EXECUTING -> COMPLETE`. (`proposal_manager.py:52-208, 237-327`). 

### Phase 4 - Turn task graph into the live planner, not a retrospective recorder

**Goal:** Move from post-hoc graph materialization to prospective execution planning.

**Main files to change:**
`system/kernel/task_graph_service.py`
`system/kernel/turn_orchestrator.py`
`agents/implementations/react/runtime_agent.py`

**Rewrite vs lightly edit:**
Rewrite the planning-facing entry points of `task_graph_service.py`. Preserve as much of the scheduler and execution machinery as possible, because the read-only/exclusive/parallel logic is already good. What should change is when and how graphs are created. (`task_graph_service.py:218-391, 422-560, 721-853`). 

**Invariants:**
Merge remains observation-ref-based. Parallelism remains governed by locks and read-only classification. Work-item update remains a final node, not something children do ad hoc.

**Tests:**
Graph is created before execution; read-only batches can run in parallel; conflicting writes serialize; merge node consumes the right observation refs; work-item update happens after merge.

### Phase 5 - Reframe child-agent work as graph nodes, not ordinary tool use

**Goal:** Make parent-owned delegation the norm.

**Main files to change:**
`system/kernel/task_graph_service.py`
`tools/runtime/tool_manager.py`
`system/kernel/turn_orchestrator.py`

**Rewrite vs lightly edit:**
Lightly edit `tool_manager.py` so `spawn_agent` remains available for explicit agent management/admin use, but ordinary task delegation stops flowing through the same conceptual lane as ordinary tool execution. Keep child-task execution in the graph layer. (`tool_manager.py:1869-1891, 3665-3687`; `task_graph_service.py:143-216`).  

**Invariants:**
JuLia remains the authority over agents, tools, and audit. Child agents never get broader scope than the parent.

**Tests:**
Child envelope rejects out-of-scope agent ids and tool ids; child results merge by observation refs only; parent retains final write authority.

### Phase 6 - Enforce the public/private boundary everywhere

**Goal:** Make the response envelope and firewall mandatory.

**Main files to change:**
`system/kernel/presentation_composer.py`
`dev/backend/services/agent_service.py`
`agents/implementations/react/runtime_agent.py`

**Rewrite vs lightly edit:**
Mostly integration work. `presentation_composer.py` already does the right thing. The real change is to stop returning raw step structures publicly and to stop letting `thought` escape the private layer.

**Invariants:**
Public output remains truthful and useful. Internal reasoning may still exist privately for audit/debug, but it must not leak into public payloads.

**Tests:**
No raw `thought` in public response payload; response envelope always present; interaction canvas survives composition; visibility firewall rejects bad payloads. (`presentation_composer.py:18-63`; `runtime_agent.py:1951-1973`; `agent_service.py:299-325`).   

### Phase 7 - Cleanup and deprecate legacy output paths

**Goal:** Remove the leftover compatibility shims once the orchestrator path is stable.

**Main files to change:**
`agents/implementations/react/runtime_agent.py`
`dev/backend/services/agent_service.py`

**Rewrite vs lightly edit:**
Remove dependence on `CLARIFY/PROPOSE_TEST/CUSTOM_TEST` as the primary continuation mechanism. Keep compatibility only if the frontend still consumes those fields.

**Invariants:**
No regression in current user-visible capabilities.

**Tests:**
Golden-turn snapshots for both legacy-compatible and canonical response-envelope shapes.

## Section G - Validation and regression plan

I would validate this redesign with one layered regression strategy.

First, fix the hot-path contract breakages the prompt reported. The two directly evidenced ones are `AgentService() takes no arguments` and unconditional `asdict(output)`. The separate `RouteCandidateRecord` export issue is likely real, but I would treat it as a separate contract-export hygiene fix until the relevant `system.contracts` source is attached and inspected. (`julia-gpt54-master-planning-prompt.md:48-54`; `agent_service.py:83, 289-300`).  

Second, add end-to-end governed-turn tests, not just unit tests. The golden scenario I would use is:

1. user asks for a multi-option design/change
2. orchestrator opens work item and classifies action
3. response-interaction canvas returns choice group + preview
4. user selects and continues
5. proposal/scope is locked
6. task graph runs read-only work in parallel and serializes writes
7. child-agent results come back as observation refs
8. parent merges and updates the work item
9. public response envelope is composed through the firewall

If that works, most of the architecture is real.

Third, add focused regression suites for:

* capability-first action arbitration
* response interaction round-trip and rehydrate
* proposal and scope inheritance
* out-of-scope tool/agent rejection
* read-only parallel batches
* conflicting-write serialization
* public/private payload firewall
* adapter output normalization across dataclass and mapping outputs

Fourth, add compatibility tests during migration:

* legacy fields still present when required
* canonical envelope always present
* public UI no longer depends on raw `steps.thought`
* work-item references remain stable across follow-up turns

## Section H - Risks, migrations, and what to defer

The biggest risk is not technical feasibility. The repo already has most of the mechanisms. The biggest risk is **migration shape**: if you flip too many surfaces at once, the frontend or other adapters may still depend on raw output fields, step structures, or legacy text markers.

So I would migrate in a dual-shape period:

* keep legacy `response`, `clarifying_questions`, `test_proposals`, `custom_tests`, and maybe `steps` for one transition cycle
* add canonical `response_envelope` and `response_interaction`
* move the frontend to the canonical surfaces
* then stop returning raw internal step/thought data publicly

A second risk is overusing the task-graph path too early. Not every turn should become a graph. Use it for governed multi-step work, safe parallel reads, or child-agent delegation. Keep simple inspect/CRUD/tool turns lightweight.

A third risk is conflating agent management with task delegation. Keep `spawn_agent` as an explicit agent-management/admin surface if you need it, but ordinary delegation should move to child-agent task nodes with derived scope.

A fourth risk is loosening truthfulness while making interaction richer. Do not do that. Keep the current execution-truth discipline: no claim of durable creation/update without an observation-backed write and machine-readable record. (`runtime_agent.py:1299-1312`; `tool_manager.py:1201-1261`).  

And per your instruction: **defer store for later**. The current repo still exposes marketplace/store surfaces in places, but I would not let store or marketplace concerns shape this runtime-spine redesign. (`julia-gpt54-master-planning-prompt.md:7-10, 65-67`). 

## Section I - Targeted questions for me

1. Do you want every meaningful turn to create a work item immediately at turn start, or only once JuLia has something durable or reviewable to attach?

2. Should child agents ever be allowed to perform direct durable writes, or do you want them strictly limited to returning observation refs for parent-owned merge?

3. For follow-up turns, do you want JuLia to automatically bind the user to the most recent active canvas/work item by default, unless they explicitly start a new thread of work?

4. Should proposal locking be required for every multi-step governed execution, or only when the plan widens scope, touches multiple mutable resources, or introduces child agents?

5. Do you want `spawn_agent` to remain a visible first-class capability in normal conversation, or should it become more of an administrative/runtime-management surface while ordinary delegation happens invisibly through task graphs?

6. On the UI side, do you want one strict “response bar” layout pattern for 90% of turns, or are you comfortable with JuLia varying the composition more aggressively per task type?

The core recommendation is simple: **do not throw away the pieces you have. Reorder them.** Keep `ToolManager` as execution truth. Keep `ProposalManager` as scope authority. Keep `TaskGraphService` as governed execution. Keep `ResponseInteractionCanvas` as continuation substrate. Keep `PresentationComposer` as public boundary. Then insert a real turn orchestrator above them, and demote the ReAct loop from “owner of the turn” to “reasoning component inside the turn.”

