# JuLia GPT-5.4 Pro Master Planning Prompt

Use this prompt in ChatGPT with GPT-5.4 Pro.

Important:

- Treat the actual code in `JuLia/` as the source of truth.
- Do not treat `extra/jplan/` as authoritative for this pass.
- Ignore store / marketplace integration for now. I do not want to design around store yet.
- I want a planning and architecture answer, not code.

## Best Files To Attach First

Attach these 5 files first:

1. `agents/implementations/react/runtime_agent.py`
2. `tools/runtime/tool_manager.py`
3. `dev/backend/services/agent_service.py`
4. `system/kernel/task_graph_service.py`
5. `system/contracts/response_interaction_v1.py`

Why these 5:

- `runtime_agent.py` = current main turn loop and prompt/control behavior
- `tool_manager.py` = capability exposure, CRUD surfaces, confirmation policy, tool execution truth
- `agent_service.py` = hot path from API to runtime and current wiring drift
- `task_graph_service.py` = governed orchestration, child agents, batching, parallel execution model
- `response_interaction_v1.py` = interactive response/capture contract

If GPT asks for one more file after the first answer, send exactly one of these depending on what it asks about:

- `README.md` for repo/product overview
- `system/kernel/presentation_composer.py` for public response envelope path
- `system/kernel/proposal_manager.py` for proposal and execution-scope locking

## Useful Current Reality To Include In The Chat

You can paste this short context before the main prompt:

- JuLia is a web-first workspace/CAD agent stack with a Next.js frontend, FastAPI backend, and Python runtime.
- I want JuLia to feel like the intelligence inhabiting the workspace, not a receptionist or tool menu.
- I want JuLia to understand its capabilities first, decide whether chat / CRUD / existing tool / child-agent / task graph is needed, then act, then speak.
- I want almost every meaningful assistant response to be interactive: choices, toggles, config forms, previews, files, models, artifacts, and continuation controls.
- I want follow-up turns to reuse the previous interactive state and artifacts as context.
- I want parent-agent orchestration: assign tasks, bound child scopes, run safe work in parallel, merge results, continue indefinitely.
- I do not want to bring store integration into this planning pass yet.

You can also paste this repo signal from current test runs:

- `dev/tests/test_phase5_behavior_regressions.py` currently fails to collect because `system.kernel.turn_intent_resolver` imports `RouteCandidateRecord` from `system.contracts`, but that symbol is not exported there.
- `dev/tests/test_phase4_response_interaction_contract.py` and `dev/tests/test_phase6_task_graph_kernel.py` show hot-path drift:
  - `AgentService() takes no arguments`
  - `asdict() should be called on dataclass instances`
- That suggests the contracts/tests describe a richer interaction/task-graph flow than the current hot path is consistently honoring.

## Main Prompt To Paste

```text
I want you to act as a top-tier architecture reviewer and planning partner.

I am redesigning a repository called JuLia. It is a web-first workspace/CAD agent stack with a Next.js frontend, FastAPI backend, and Python runtime.

For this pass, the source of truth is the actual code I attached from `JuLia/`, not older planning docs. Please reason from the code first.

Very important constraints:
- Do not design around store / marketplace integration yet.
- Do not give me generic AI-agent advice.
- Use the attached files as evidence.
- Cite specific files and line ranges whenever possible.
- If something appears inconsistent, say so plainly.
- I want a plan, not code.

What I want JuLia to become:

1. Capability-native
   - Before speaking, JuLia should understand what it can actually do in this turn.
   - It should decide whether the right move is:
     - chat only
     - built-in CRUD against JuLia-owned entities
     - existing tool execution
     - proposal/selection locking
     - child-agent assignment
     - task-graph planning/execution
   - Then it should act, and only then produce user-facing language.

2. Interactive by default
   - Almost every meaningful response should be able to carry structured interaction.
   - I want choices, toggles, config forms, previews, files, models, artifacts, and continuation actions.
   - The response itself should be an interactable capture surface, not just prose.
   - If the user wants to change something, the previous result and interaction state should become context for the next step.

3. Orchestrator / parent-agent behavior
   - JuLia should be able to assign bounded tasks to child agents.
   - It should be able to run safe non-conflicting work in parallel.
   - It should merge results back into one governed turn.
   - It should keep going indefinitely on large problems by decomposing, capturing steering, and continuing.

4. Strict public/private boundary
   - Internal orchestration text must never leak into chat.
   - No raw `<system-reminder>` or planner trace should reach the user.
   - User-visible output should remain truthful, useful, and interaction-rich.

What I think is currently wrong:

- JuLia seems to have many capability surfaces already, but they are being used mostly as prompt hints and execution-time checks, not as the real control loop.
- The main loop seems model-led: the model decides chat vs tool use first, and runtime validates afterward.
- Response interaction and task-graph structures seem to exist, but the live hot path appears to drift from those contracts.
- The result is that JuLia has capabilities, but not yet a coherent operational spine or "soul."

What I need from you:

1. First, tell me if my diagnosis is correct, incomplete, or wrong.
2. Explain clearly:
   - what JuLia is now
   - what JuLia should be
   - what exact gaps sit between them
3. Design one integrated target architecture that unifies:
   - capability-driven action selection
   - CRUD vs tool arbitration
   - interactive response capture
   - follow-up continuation using prior interaction state
   - proposal / selection / execution-scope locking
   - task-graph planning
   - child-agent execution
   - safe parallelism
   - clean public response composition
4. Define the target per-turn state machine in detail.
   I want the real sequence, something like:
   - observe request
   - classify intent
   - inspect runtime capability and scope
   - decide action class
   - decide whether interaction is needed now or after first move
   - execute or propose
   - update turn/task/interaction state
   - compose public response
5. Define how interactive responses should work as an everyday capture layer without turning the UI into chaos.
   I want principles for:
   - when to return choices vs toggles vs forms vs previews
   - how continuation should work
   - how prior results should be attached as context
   - how the user can steer without retyping everything
6. Define how task assignment and parallelism should work under governance.
   I want:
   - what the parent agent owns
   - what child agents can own
   - how execution scope should constrain them
   - what can run in parallel vs must stay serial
   - how results merge
7. Give me a phased implementation plan tied to the actual repository.
   For each phase, specify:
   - the goal
   - the main files to change
   - what should be rewritten vs lightly edited
   - what invariants must remain true
   - what tests should prove the phase
8. Call out API / contract / hot-path drift explicitly.
   If the code, tests, and generated surfaces disagree, tell me exactly where.
9. Keep store out of scope.
   If you mention it at all, mention it only as "defer for later".

Output format:

Section A - What JuLia is now
Section B - What JuLia should become
Section C - Root gaps and failure modes
Section D - Target turn state machine
Section E - Target architecture
Section F - File-by-file implementation plan
Section G - Validation and regression plan
Section H - Risks, migrations, and what to defer
Section I - Targeted questions for me

Please optimize for depth, correctness, and integration quality. I want the best possible plan, not the fastest answer.
```

## What A Good Answer Should Give Back

The answer should ideally do all of this:

- separate actual current behavior from intended behavior
- identify where contracts exist but hot-path wiring is broken or missing
- define one coherent runtime spine instead of giving disconnected feature advice
- treat response interaction as part of the orchestration model, not a UI add-on
- treat child agents and task graphs as governed execution, not just exposed capabilities
- keep destructive/external confirmation boundaries intact
- defer store cleanly instead of building around it

## My Recommendation

Use the 5 attached files plus the short test-failure bullets above.

Then let GPT-5.4 Pro answer once in depth.

After that, if it asks for one more file, send only the single file it requests most strongly.

Then bring its answer back here and I can convert it into a repo-grounded implementation roadmap.
