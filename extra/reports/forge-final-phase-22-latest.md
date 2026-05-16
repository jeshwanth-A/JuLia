# Forge Final-Dev Phase 22 Report - Multi Agent Gate

Date: 2026-05-13
HEAD: `41864a4`
Status: Pass

## Goal

Prove Multi Agent is real and useful after the Phase 20 runtime and Phase 21
workspace UI work: delegated serious work, code/design work, research/data work,
dynamic child model/task assignment, Guild Presets, tool creation/use truth,
parent synthesis, Forge Chooses and I Choose behavior, and Multi Agent inside a
Nonstop boundary.

This phase does not implement Super Multi Agent runtime, UI, recursive owners,
or command governance.

## What Changed

- `dev/backend/services/multi_agent_service.py`
  - `I Choose` Multi Agent now persists pending proposed child nodes with their
    bounded task, model, expected output, inherited scope, and proposal action
    truth instead of only returning an opaque blocked count.
  - Graph response resources now include child verification and tool-output
    resources, so child-created/tested tool results can be inspected from the
    graph/resource surface.
  - Action-truth-derived verification rows now carry renderable resource
    metadata (`resource_id`, `kind`, `label`, and `status`).
- `dev/tests/test_final_phase22_multi_agent_gate.py`
  - Added deterministic gate coverage for serious mission delegation,
    code/design child work, research/data child work, tool cultivation child
    output, reviewer verification, parent synthesis, I Choose proposal blocking,
    and Multi Agent + Nonstop graph persistence.
- `dev/frontend/src/components/workspace/MessageRenderer.test.tsx`
  - Added workspace rendering coverage for pending Multi Agent proposals and
    child tool-output resources.

## Gate Evidence

The new Phase 22 backend gate runs one serious mission graph with four
inspectable children:

- `Code Design Specialist` from a Guild Preset model (`google/gemini-3.1-pro`)
  returns a report and file resource.
- `Research Data Specialist` from a Guild Preset model
  (`openai/gpt-5.5-research`) returns a data-readiness report.
- `Tool Cultivation Child` from an owner-selected model
  (`openai/gpt-5.5-tooling`) records `register_tool` and `test_tool` outputs as
  renderable resources.
- `Verification Reviewer` returns a concrete acceptance-check verification
  result.

The graph completes with accepted child outputs, passed verification, graph
action truth including `planned`, `attempted`, `changed`, `verified`, and `next`,
and response resources for the graph, reports, verification, and tool outputs.

The I Choose gate proves no material child execution happens before approval:
the graph is `blocked`, child runner calls stay at zero, and the proposed child
nodes remain inspectable as `pending` nodes with bounded tasks and selected
models.

The Nonstop smoke proves a Multi Agent graph can attach to `nonstop_run_id`,
propagate that id into child envelopes, complete with reviewer verification, and
persist/reload the Nonstop graph boundary.

## Verification Commands

```text
python -m pytest dev/tests/test_final_phase20_multi_agent_runtime.py dev/tests/test_final_phase22_multi_agent_gate.py -q
```

Result: `6 passed, 1 warning`.

```text
cd dev/frontend
npm test -- src/components/workspace/MessageRenderer.test.tsx src/hooks/useAgent.test.tsx src/components/workspace/settings/SettingsPanels.test.tsx src/components/workspace/AgentChatPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true
```

Result: `4 passed`, `83 tests passed`.

```text
python -m pytest dev/tests/test_settings_structure.py::test_task_routing_headings_default_and_normalize -q
```

Result: `1 passed, 1 warning`.

```text
python -m ruff check dev/backend/services/multi_agent_service.py dev/tests/test_final_phase22_multi_agent_gate.py
```

Result: passed.

```text
python -m py_compile dev/backend/services/multi_agent_service.py dev/tests/test_final_phase22_multi_agent_gate.py
```

Result: passed.

```text
cd dev/frontend
npm run typecheck
```

Result: passed.

```text
git diff --check -- dev/backend/services/multi_agent_service.py dev/tests/test_final_phase22_multi_agent_gate.py dev/frontend/src/components/workspace/MessageRenderer.test.tsx
```

Result: no whitespace errors; Git printed the existing LF-to-CRLF warning for
`MessageRenderer.test.tsx`.

## Browser Proof

Health checks:

- `http://127.0.0.1:3000/workspace` returned `200`.
- `http://127.0.0.1:8000/health` returned `200` with Forge API liveness.
- `http://127.0.0.1:4096` returned `200`.

Browser Use was attempted first. The in-app browser loaded
`http://127.0.0.1:3000/workspace` with title `Workspace | Forge`, but the DOM
remained at the server shell/skip-link state and screenshot capture timed out,
with no console warnings or errors. Because that path could not inspect the
hydrated workspace, Playwright fallback was used for live proof.

Playwright fallback verified:

- `/workspace` loaded with title `Workspace | Forge`, visible `WORKSPACE READY`,
  one composer textarea, 34 buttons, no browser warning/error logs, and no
  request failures.
- Opening Options and expanding Agent Structure showed `Single Agent`,
  `Multi Agent`, and `Super Multi Agent`, with `Advanced Multi Agent` count `0`.
- Selecting `Multi Agent` changed the active taskation control to `Multi Agent`
  with no console warnings/errors.
- The Forge rail loaded `Guild Presets` with existing guidance fields
  (`guidanceBoxes: 3`) and no console warnings/errors.

## Known Boundaries

- This gate uses deterministic backend/runtime tests rather than live provider
  calls because the live workspace showed no configured Forge chat providers in
  the Models rail during proof.
- Super Multi Agent recursive ownership, command identity, leases, conflicts,
  and governance are intentionally untouched and remain Phase 23+ work.
- The worktree remains heavily dirty from the planned final-dev sequence; this
  pass stayed scoped to the Multi Agent gate, report, and repo-truth updates.

## Next

Phase 23 - Super Multi Agent command-governance contract.
