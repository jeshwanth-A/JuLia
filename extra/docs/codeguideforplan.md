# GPT-5.5 xhigh Codex Execution Packet — Forge Final Dev Build

Use this packet with GPT-5.5 xhigh Codex. Execute phases from:

```text
forge_final_dev_three_agent_build_plan_user_decisions.md
```

This is the final dev build, not a reduced public placeholder. Build all three agent modes. The user may later lock or restrict options, but that is not part of this build plan.

---

## 1. Hard decisions Codex must obey

### Agent modes

There are exactly three agent modes:

```text
Single Agent
Multi Agent
Super Multi Agent
```

There is no `Advanced Multi Agent`.

Rules:

- Delete public `Advanced Multi Agent` behavior.
- Do not keep it disabled in the UI.
- Do not expose it in backend option payloads.
- Do not preserve it in docs/tests except as removed legacy state.
- Migrate stale `advanced_multi_agent` settings to a valid final mode.
- The third mode is called `Super Multi Agent`, not `Super Agent`.

### Build all modes now

Do not implement only Single Agent and leave Multi/Super as fake placeholders. The final gate must prove:

```text
Single Agent works
Multi Agent works
Super Multi Agent works
```

### Nonstop

Add `Nonstop` as a first-class continuation mode.

Nonstop is not an agent mode. It is a self-recursive run policy available across agent modes when governance allows it.

### Capability selector

Remove user-facing `Local` / `Local & Live`.

Final capability selector is multi-select:

```text
Use Existing Tools
Create Tools
Use Store
```

The user may select any combination.

### Response controls

Remove the visible `IRB` toggle and simple mode.

The response-control surface is always part of Forge. It does not need to display a label such as `IRB`, `Next Actions`, or `Response Bar`.

Internal schema names like `forge_irb_v2` may remain if renaming is not worth the churn, but user-facing UI must not show “IRB.”

### Response resources

Primary response resources:

```text
Files
Programs
Tools
Options
```

Do not bring Work Items or Action Logs back as primary user-facing rails. Action truth can remain durable/internal and must be visible via response summary/details.

### Action truth

Every meaningful turn should expose:

```text
planned
attempted
changed
verified
failed
blocked
next
```

Default UI: calm summary. Technical details: dropdown/expandable.

### Serious missions

Do not hardcode a mandatory artifact scaffold. The model should decide what files/tools/actions/questions are useful.

The product requirement is: serious Build-mode tasks must produce governed durable progress or a clear model-chosen reason to pause/ask.

### Capability availability

Do not frame this as “patternization.” Implement capability availability:

```text
what capability is needed?
does it exist?
is it available under selected capability modes?
should Forge use, create, install/use store capability, ask, or stop?
```

Suggestions should be tool-centric.

### Trusted dev execution profile

Final dev build should support trusted local execution:

- local script execution available in dev,
- dynamic handler execution/test available in dev,
- visible profile status,
- kill switch/pause/stop,
- action truth for all executions.

### Dirty tree policy

Do not block implementation just because the tree is dirty.

Do:

- write phase reports,
- summarize touched files,
- keep touched files clean,
- run relevant tests,
- do not let old Ruff debt block behavior phases.

Backend health hangs are still blockers.

---

## 2. Required Codex behavior

For every phase Codex executes:

1. Read the final plan and this packet.
2. Inspect relevant source before editing.
3. Use Browser Use first for browser proof when available.
4. Use Playwright fallback if Browser Use/IAB is unavailable.
5. Do not ask the user to settle decisions already settled here.
6. Do not preserve stale product semantics for convenience.
7. Write a phase report before stopping.
8. Include exact commands run and results.
9. Include exact files changed.
10. Include known remaining issues honestly.

Phase report path convention:

```text
extra/reports/forge-final-phase-XX-latest.md
```

---

## 3. Phase 0 command for Codex

Start with Phase 0 only.

### Phase 0 task

Create a current-truth baseline report. Do not modify product code except for the report file.

Inspect:

- branch, HEAD, dirty tree,
- frontend/backend/engine ports,
- health endpoints,
- current visible agent labels,
- current backend taskation options,
- current capability/tooling labels,
- current response-control behavior and any retired IRB-toggle compatibility state,
- current simple mode behavior,
- current GPT-5.5 high text-only behavior,
- current GPT-5.5 high tool behavior,
- current dynamic-tool create/test/use behavior,
- current backend health-hang reproduction,
- current project-limit behavior,
- Browser Use availability,
- Playwright fallback availability.

Write:

```text
extra/reports/forge-final-phase-00-current-truth-latest.md
```

The report must include:

```text
Status: Pass / Partial / Fail
Evidence: source files + browser observations + commands
Top blockers
Recommended next files to edit
Do not implement yet
```

---

## 4. Phase execution rules

Only execute the phase requested.

If a phase requires an Opus or Gemini design artifact first, do not implement around it. Report that the phase is blocked by the missing design artifact.

When implementing:

- use GPT-5.5 xhigh Codex for code,
- keep changes scoped to the phase,
- run focused tests before broad tests,
- run browser proof for user-visible behavior,
- update docs only when the phase asks for docs,
- do not hide failures.

---

## 5. Critical source areas to inspect

Likely frontend areas:

```text
dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx
dev/frontend/src/components/workspace/chat/agentChatHelpers.ts
dev/frontend/src/components/workspace/irb/ForgeIrb.tsx
dev/frontend/src/components/workspace/irb/ForgeIrbInline.tsx
dev/frontend/src/components/workspace/irb/ForgeIrbDock.tsx
dev/frontend/src/hooks/useAgent.ts
dev/frontend/src/components/workspace/chat/useAgentChatController.ts
dev/frontend/src/components/workspace/MessageRenderer.tsx
dev/frontend/src/components/workspace/ToolsTab.tsx
dev/frontend/src/components/workspace/ProgramsPanel.tsx
dev/frontend/src/components/workspace/FilesPanel.tsx
```

Likely backend/runtime areas:

```text
dev/backend/services/agent_service.py
dev/backend/routers/agent.py
system/kernel/turn_orchestrator.py
system/contracts/forge_irb_v2.py
system/contracts/response_envelope_v1.py
agents/implementations/react/prompt_builder.py
agents/implementations/react/react_loop.py
agents/implementations/react/observation_handler.py
tools/runtime/tool_registry.py
tools/runtime/tool_executor.py
tools/runtime/tool_confirmation.py
tools/runtime/tool_sandbox.py
tools/runtime/tool_audit.py
dev/backend/routers/tools.py
dev/backend/services/tools_service.py
dev/backend/routers/runtime_backbone.py
dev/backend/services/runtime_backbone_service.py
```

Likely docs/tests to update later:

```text
GLANCE.md
extra/docs/*
extra/reports/*
dev/tests/*
dev/frontend/src/**/*.test.tsx
```

---

## 6. Final gate scenarios Codex must eventually prove

At the final gate, prove all of these:

1. Browser workspace loads on canonical frontend `3000` with backend `8000` and engine `4096`.
2. Agent selector shows exactly:
   - Single Agent
   - Multi Agent
   - Super Multi Agent
3. No visible `Advanced Multi Agent` exists.
4. Capability selector is multi-select:
   - Use Existing Tools
   - Create Tools
   - Use Store
5. No visible `Local` / `Local & Live` remains.
6. Response controls are always part of the response; no visible IRB toggle/simple mode.
7. GPT-5.5 high text-only prompt works.
8. GPT-5.5 high tool prompt works.
9. Tool create/test/use works.
10. Store capability path works or clearly surfaces unavailable store state.
11. Action truth shows planned/attempted/changed/verified/failed/blocked/next.
12. Serious mission prompt produces model-driven governed progress.
13. Nonstop starts, iterates, persists state, pauses, resumes, and stops.
14. Single Agent works with Nonstop and capability creation.
15. Multi Agent dynamically allocates child task/model work and synthesizes outputs.
16. Super Multi Agent supports recursive owner agents with command governance.
17. Memory respects selected scope.
18. No false success claims after failed verification.
19. Browser proof exists with Browser Use first, Playwright fallback if needed.
20. Final docs no longer teach stale behavior.
