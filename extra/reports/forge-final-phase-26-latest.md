# Forge Final-Dev Phase 26 Report - Super Multi Agent Gate

Date: 2026-05-14
HEAD: `41864a4`
Status: Pass

## Goal

Prove Super Multi Agent is not only rendered, but works as recursive governed
orchestration: nested owners, command governance, conflict and expiry handling,
capability-boundary rejection, Super + Nonstop propagation, and visible
workspace controls.

## What Changed

- `dev/tests/test_final_phase26_super_multi_agent_gate.py`
  - Added the Phase 26 backend gate for recursive owner depth, inherited
    subset authority scopes, worker/reviewer dispatch, capability-boundary
    rejection, conflict blocking, lease expiry, retry/recover behavior,
    priority pause override, stop lease revocation, Super synthesis, response
    resources, action truth, and Nonstop run metadata.
- `dev/frontend/src/components/workspace/chat/useAgentChatController.ts`
  - Fixed Nonstop iteration ingestion so it preserves the full iteration
    envelope instead of flattening to text-only output. This keeps
    `super_multi_agent_run_graph`, response resources, and action truth visible
    when a Super run starts inside Nonstop.
- `dev/frontend/src/components/workspace/AgentChatPanel.test.tsx`
  - Added a regression assertion that Nonstop iteration envelopes preserve a
    Super graph annotation when ingested into the transcript.
- `dev/frontend/e2e/mock-server.mjs`
  - Added deterministic Phase 26 Super and Nonstop mock state for browser
    verification: recursive owners, a worker, a reviewer, command ledger rows,
    expired lease, conflict, capability rejection, authority scopes, response
    resources, and `/api/nonstop/runs` plus `/api/super-multi-agent` controls.
- `dev/frontend/e2e/workspace.spec.ts`
  - Added the browser gate that selects `Super Multi Agent`, selects
    `Nonstop`, starts the prompt, verifies the rendered recursive graph, and
    exercises Pause plus Retry Command controls.

## Gate Evidence

The Phase 26 gate proves:

- Super can create a root owner, child owner, and nested review owner with
  owner paths and spawn depths preserved.
- Child authority scopes inherit only subsets of parent capabilities, tools,
  resources, memory scope, access scope, control policy, and budget.
- A child command that requests `create_tools` from a scope that only inherited
  `use_existing_tools` is rejected with `capability_not_selected`.
- Expired command leases are recorded honestly, retry candidates are explicit,
  and recover remains blocked until expired paths are visible.
- Same-resource write conflicts reject the lower-priority command instead of
  silently racing.
- Pause and stop are audited as user overrides, and stop releases active leases.
- Super output inside Nonstop keeps graph annotations visible to the workspace.
- The workspace browser path renders recursive ownership, command ledger,
  command conflicts, command leases, authority scopes, graph action truth,
  Nonstop metadata, Pause, and Retry Command controls.

## Verification Commands

```text
python -m pytest dev/tests/test_final_phase26_super_multi_agent_gate.py -q
```

Result: `2 passed, 1 warning`.

```text
python -m pytest dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/tests/test_final_phase25_super_multi_agent_api.py dev/tests/test_final_phase26_super_multi_agent_gate.py -q
```

Result: `9 passed, 1 warning`.

```text
python -m py_compile dev/tests/test_final_phase26_super_multi_agent_gate.py
```

Result: passed.

```text
python -m ruff check dev/tests/test_final_phase26_super_multi_agent_gate.py
```

Result: passed.

```text
npm test -- src/components/workspace/MessageRenderer.test.tsx src/hooks/useAgent.test.tsx src/components/workspace/AgentChatPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true
```

Result: `3 passed`, `81 tests passed`.

```text
npm run typecheck
```

Result: passed.

```text
npm run e2e -- workspace.spec.ts
```

Result: `4 passed`. The e2e web-server wrapper emitted the existing
`NO_COLOR` / `FORCE_COLOR` Node warning, but the browser tests passed.

## Browser Proof

The repeatable browser proof is the Playwright workspace spec running against
the local e2e Next app on `http://127.0.0.1:3100` and mock API on
`http://127.0.0.1:4100`.

The interaction path was:

1. Open `/workspace` with seeded auth.
2. Open composer Options.
3. Set `Agent Structure` to `Super Multi Agent`.
4. Set `Run Policy` to `Nonstop`.
5. Start the prompt.
6. Verify `Super Multi Agent run graph` shows run `smar-phase-26-browser`.
7. Verify Phase 26 root, delivery, and review owners plus worker/reviewer
   lanes.
8. Verify command ledger, conflicts, leases, authority scopes, graph action
   truth, and Nonstop run `nsr-phase-26`.
9. Click `Pause Super Multi Agent graph` and confirm `Super graph paused.`
10. Click `Retry Super command cmd-phase26-conflict` and confirm
    `Retry candidate is safe to replay.`

The Browser plugin backend was also attempted directly. It connected to the
Codex in-app browser and reached `Workspace | Forge` on the e2e stack, but the
direct login path could not seed app-domain auth cookies through that runtime;
the page stayed in an `Authentication required` state. The repeatable
Playwright e2e path remains the browser proof for this gate.

## Known Boundaries

- Phase 26 is a gate and focused hardening pass. It does not redesign the
  Phase 24 Super runtime contract or the Phase 25 graph UI.
- The browser graph is deterministic mock proof, while the backend gate tests
  exercise the real `SuperMultiAgentRunService` command-governance logic.
- The Browser plugin direct path was blocked by auth-cookie seeding for the
  local e2e stack; no product behavior failure was found there.
- The worktree remains heavily dirty from the final-dev sequence. This pass
  stayed scoped to Phase 26 gate tests, Nonstop annotation propagation,
  e2e mocks/spec, report, plan handoff, and repo-truth updates.

## Next

Phase 27 - Memory/session/continuity proof.
