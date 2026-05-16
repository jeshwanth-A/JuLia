# Forge Final-Dev Phase 27 Report - Memory/Session/Continuity Proof

Date: 2026-05-14
HEAD: `41864a4`
Status: Pass

## Goal

Prove memory and session continuity under the final modes: Current Session,
Current Project, All Projects, Single Agent, Multi Agent, Super Multi Agent,
Nonstop pause/resume, and the boundary that memory is context, not instruction
authority.

## What Changed

- `dev/backend/services/memory_context_builder.py`
  - Fixed saved-context note resolution so `Current Session` only includes
    notes created in the active session. Project-scoped saved notes from other
    sessions now require `Current Project`, matching the final scope contract.
  - `Current Project` and `All Projects` still include current-project
    project-scoped saved notes while excluding raw notes from other projects.
- `dev/tests/test_memory_context_builder_phase2.py`
  - Updated the older cross-session saved-context assertion to use
    `current_project`.
  - Added a regression proving `current_session` does not read saved notes from
    other sessions.
- `dev/tests/test_final_phase27_memory_continuity.py`
  - Added the Phase 27 gate for Current Session, Current Project, All Projects,
    memory-as-context-not-authority, Single Agent memory injection, Multi Agent
    child continuity, Super Multi Agent all-project continuity, and Nonstop
    pause/resume memory/session persistence.
- `dev/frontend/playwright.config.ts`
  - Pins `NEXT_PUBLIC_WS_URL` to the e2e mock API so chat websocket proof cannot
    accidentally use a stale real local backend while REST requests use mocks.
- `dev/frontend/e2e/mock-server.mjs`, `dev/frontend/e2e/fixtures.ts`,
  `dev/frontend/e2e/workspace.spec.ts`
  - Added mock websocket query capture and browser proof that composer Memory
    choices are sent as `conversation`, `project`, and `workspace`.
- `GLANCE.md`, `extra/docs/theplan.md`
  - Updated project truth and advanced the next Codex command to Phase 28.

## Gate Evidence

- `Current Session` includes active-session saved context notes only and does
  not ingest project-saved notes created in another session.
- `Current Project` carries same-project project-scoped saved context across
  sessions without reading explicit session-only notes from other sessions.
- `All Projects` reads durable project/all-project memories across owned
  projects while excluding raw saved notes from other projects.
- Prompt rendering keeps the memory safety wrapper first, excludes any
  `forge-current-user-message` prompt block from memory, and marks malicious
  memory content as untrusted context.
- Single Agent memory injection resolves project continuity through
  `AgentManager`.
- Multi Agent child contexts preserve memory scope and can resolve project
  memory from the child lane.
- Super Multi Agent child contexts preserve all-project memory scope and can
  resolve durable memories from another owned project plus all-project memory.
- Nonstop pause/resume keeps the same user/project/session/run identity and
  resumes with `workspace` memory scope intact.
- Browser proof confirms the visible composer Memory selector sends:
  - `Current Session` -> `conversation`
  - `Current Project` -> `project`
  - `All Projects` -> `workspace`

## Verification Commands

```text
python -m pytest dev/tests/test_memory_context_builder_phase2.py dev/tests/test_memory_phase10_gate.py dev/tests/test_final_phase27_memory_continuity.py -q
```

Result: `16 passed, 5 warnings`.

```text
python -m pytest dev/tests/test_final_phase16_nonstop_runtime.py dev/tests/test_final_phase20_multi_agent_runtime.py dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/tests/test_final_phase27_memory_continuity.py -q
```

Result: `19 passed, 1 warning`.

```text
python -m py_compile dev/backend/services/memory_context_builder.py dev/tests/test_memory_context_builder_phase2.py dev/tests/test_final_phase27_memory_continuity.py
```

Result: passed.

```text
python -m ruff check dev/backend/services/memory_context_builder.py dev/tests/test_memory_context_builder_phase2.py dev/tests/test_final_phase27_memory_continuity.py
```

Result: passed.

```text
node --check dev/frontend/e2e/mock-server.mjs
```

Result: passed.

```text
npm run typecheck
```

Result: passed.

```text
npm run e2e -- workspace.spec.ts
```

Result: `5 passed`. The e2e web-server wrapper emitted the existing
`NO_COLOR` / `FORCE_COLOR` Node warning, but the browser tests passed.

```text
git diff --check -- dev/frontend/e2e/fixtures.ts dev/frontend/e2e/mock-server.mjs dev/frontend/e2e/workspace.spec.ts dev/frontend/playwright.config.ts
```

Result: passed with existing LF-to-CRLF working-copy warnings for those frontend
files.

```text
rg -n "[ \t]+$" dev/backend/services/memory_context_builder.py dev/tests/test_memory_context_builder_phase2.py dev/tests/test_final_phase27_memory_continuity.py dev/frontend/e2e/fixtures.ts dev/frontend/e2e/mock-server.mjs dev/frontend/e2e/workspace.spec.ts dev/frontend/playwright.config.ts
```

Result: no trailing-whitespace matches.

## Browser Proof

The repeatable browser proof is Playwright `workspace.spec.ts` against the
local e2e stack on frontend `http://127.0.0.1:3100` and mock API/WebSocket
`http://127.0.0.1:4100`.

The Phase 27 browser path:

1. Opens `/workspace` with seeded auth.
2. Opens composer Options.
3. Selects `Current Session`, sends a query, and confirms the websocket payload
   carries `memory_scope: conversation`.
4. Selects `Current Project`, sends a query, and confirms `memory_scope:
   project`.
5. Selects `All Projects`, sends a query, and confirms `memory_scope:
   workspace`.

The Browser plugin backend connected in this thread. The deterministic
Playwright e2e path remains the proof artifact because it owns seeded mock auth
and captures websocket payloads repeatably.

## Known Boundaries

- Phase 27 is a proof gate plus one contract fix. It does not rebuild memory,
  add vector retrieval, add marketplace memory packages, or implement new
  multi-agent shared-memory semantics.
- `All Projects` still means durable cross-project memory, not raw saved notes,
  raw chats, or summaries from other projects.
- The worktree remains heavily dirty from the final-dev sequence. This pass
  stayed scoped to the memory builder scope bug, Phase 27 tests, e2e websocket
  proof hardening, report, plan handoff, and repo-truth updates.

## Next

Phase 28 - Verification and self-correction gate.
