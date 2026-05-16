# Forge Final-Dev Phase 25 Report - Super Multi Agent Frontend

Date: 2026-05-14
HEAD: `41864a4`
Status: Pass

## Goal

Make the Phase 24 recursive Super Multi Agent runtime visible and controllable
in the workspace without adding a new runtime contract or a fourth agent mode.

## What Changed

- `dev/frontend/src/types/superMultiAgentGraph.ts`
  - Added a defensive frontend normalizer for `super_multi_agent_run_graph_v1`
    annotations and API run payloads.
  - Preserves owner nodes, worker/reviewer nodes, command ledger entries,
    authority scopes, leases, conflicts, response resources, action truth,
    synthesis, verification, budget, runtime limits, and Nonstop metadata.
- `dev/frontend/src/components/workspace/SuperMultiAgentGraphView.tsx`
  - Added the workspace graph renderer for recursive owner lanes, child worker
    and reviewer cards, command status, command conflicts, leases, authority
    scopes, resources, graph action truth, synthesis, verification, and
    Super + Nonstop state.
  - Added Pause, Stop, Recover, Refresh, and Retry Command controls.
- `dev/frontend/src/hooks/useAgent.ts`
  - Preserves `output.super_multi_agent_run_graph` annotations from response
    envelopes so Super runtime output reaches the transcript.
- `dev/frontend/src/components/workspace/MessageRenderer.tsx`
  - Renders Super graph annotations through `SuperMultiAgentGraphView`.
- `dev/frontend/src/lib/api.ts`
  - Added typed frontend helpers for reading a Super run and issuing pause,
    stop, recover, and retry-command controls.
- `dev/backend/routers/super_multi_agent.py`
  - Added authenticated `/api/super-multi-agent` routes that bridge workspace
    controls to the Phase 24 `SuperMultiAgentRunService`.
- `dev/backend/services/contracts.py`, `dev/backend/services/container.py`,
  and `dev/backend/main.py`
  - Registered the Super service port and router without changing the Phase 24
    runtime contract.
- `dev/frontend/src/components/workspace/AgentChatPanel.test.tsx`
  - Added Super Multi Agent selector coverage through the chat-context send
    boundary.
- `dev/frontend/src/components/workspace/MessageRenderer.test.tsx`
  - Added recursive graph rendering/control coverage for owners, children,
    command ledger, leases, conflicts, authority scopes, Nonstop state, Pause,
    and Retry.
- `dev/frontend/src/hooks/useAgent.test.tsx`
  - Added response-envelope annotation preservation coverage for
    `super_multi_agent_run_graph`.
- `dev/tests/test_final_phase25_super_multi_agent_api.py`
  - Added route-level coverage proving the new Super control API delegates read,
    pause, stop, recover, and retry-command actions to the service with the
    authenticated user id.

## Gate Evidence

The Phase 25 frontend gate proves:

- The final three agent modes remain `Single Agent`, `Multi Agent`, and
  `Super Multi Agent`.
- Super graph annotations survive WebSocket response-envelope normalization.
- Transcript rendering recognizes `super_multi_agent_run_graph_v1`.
- Recursive owner/child state is rendered separately from the non-recursive
  Multi Agent graph.
- Command status, rejection, resources, leases, conflicts, authority scopes,
  action truth, synthesis, verification, and Nonstop metadata are visible.
- Workspace controls call authenticated backend endpoints instead of mutating
  graph state locally.

## Verification Commands

```text
npm test -- src/components/workspace/MessageRenderer.test.tsx src/hooks/useAgent.test.tsx src/components/workspace/AgentChatPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true
```

Result: `3 passed`, `81 tests passed`.

```text
npm run typecheck
```

Result: passed.

```text
python -m pytest dev/tests/test_final_phase25_super_multi_agent_api.py -q
```

Result: `1 passed, 1 warning`.

```text
python -m pytest dev/tests/test_final_phase24_super_multi_agent_runtime.py -q
```

Result: `6 passed, 1 warning`.

```text
python -m ruff check dev/backend/routers/super_multi_agent.py dev/tests/test_final_phase25_super_multi_agent_api.py dev/backend/main.py dev/backend/services/contracts.py dev/backend/services/container.py
```

Result: passed.

```text
python -m py_compile dev/backend/routers/super_multi_agent.py dev/tests/test_final_phase25_super_multi_agent_api.py dev/backend/main.py dev/backend/services/contracts.py dev/backend/services/container.py
```

Result: passed.

```text
git diff --check -- dev/frontend/src/hooks/useAgent.ts dev/frontend/src/lib/api.ts dev/backend/services/contracts.py dev/backend/services/container.py dev/backend/routers/super_multi_agent.py dev/backend/main.py dev/tests/test_final_phase25_super_multi_agent_api.py dev/frontend/src/types/superMultiAgentGraph.ts dev/frontend/src/components/workspace/SuperMultiAgentGraphView.tsx dev/frontend/src/components/workspace/MessageRenderer.tsx dev/frontend/src/app/globals.css dev/frontend/src/components/workspace/MessageRenderer.test.tsx dev/frontend/src/hooks/useAgent.test.tsx dev/frontend/src/components/workspace/AgentChatPanel.test.tsx
```

Result: no whitespace errors; Git reported existing LF-to-CRLF working-copy
normalization warnings for touched tracked files.

## Browser Proof

Browser plugin verification used the in-app browser backend on the already
running local stack:

- `http://127.0.0.1:3000/workspace` loaded as `Workspace | Forge`.
- Workspace sidebar, composer, Options dialog, and right rail rendered.
- Opening Options showed the `Agent Structure` control.
- Opening the Agent Structure menu showed `Single Agent`, `Multi Agent`, and
  `Super Multi Agent`.
- Selecting `Super Multi Agent` updated the visible Agent Structure control.
- Browser warning/error logs stayed empty during the proof.

## Known Boundaries

- Phase 25 does not add a new runtime contract. It consumes the Phase 24
  `super_multi_agent_run_graph_v1` payload.
- Phase 25 does not prove live model quality for recursive Super runs. Phase 26
  owns the full Super gate.
- The new `/api/super-multi-agent` routes expose read/control operations for
  persisted Super graphs; they do not create a separate fourth agent mode.
- The worktree remains heavily dirty from the planned final-dev sequence. This
  pass stayed scoped to Super frontend rendering, control bridging, focused
  tests, report, plan handoff, and repo-truth updates.

## Next

Phase 26 - Super Multi Agent gate.
