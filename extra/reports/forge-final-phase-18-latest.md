# Forge Final Dev Build - Phase 18 Report

Status: Pass
Date: 2026-05-12
Plan: `extra/docs/theplan.md`
Guide: `extra/docs/codeguideforplan.md`
Depends on: Phase 17 Nonstop frontend implementation

## Phase Objective

Prove Single Agent is a full Forge runtime path, not a chatbot-only surface. This phase gates the already-implemented Single Agent lane across capture/context, existing tools, generated-tool cultivation, store capability exposure, serious-mission behavior, Nonstop, action truth, response controls, memory scope, and honest verification/self-correction.

## Files Changed

- `dev/tests/test_final_phase18_single_agent_gate.py`
- `extra/reports/forge-final-phase-18-latest.md`
- `extra/docs/theplan.md`
- `GLANCE.md`

## Implementation Summary

- Added a Phase 18 Single Agent gate pack that exercises the final runtime axes through `AgentService` and `NonstopRunService` without introducing Multi Agent or Super Multi Agent orchestration.
- The capture/cultivation test proves `single_agent` taskation, selected model inheritance, `Use Existing Tools` + `Create Tools` + `Use Store`, `Forge Chooses`, checkpoint continuation, workspace access, workspace memory scope, selected file/tool/program refs, action-truth persistence, response controls, resource chips, and store-capability resources.
- The failed-verification test proves a failed `test_tool` observation returns a failed response envelope, failed action truth, and recovery controls instead of claiming success.
- The Nonstop test proves Single Agent Nonstop preserves selected model, capability selection, `nonstop` continuation, workspace memory/access scope, captured turn context, checkpoints, and action truth through the persisted run state.
- Kept the phase as a gate and report. No Multi Agent/Super Multi Agent topology or runtime was implemented.

## Verification

- `python -m pytest dev/tests/test_final_phase18_single_agent_gate.py -q`
  - Result: `3 passed, 1 warning`.
- `python -m pytest dev/tests/test_final_phase18_single_agent_gate.py dev/tests/test_final_phase10_tool_cultivation.py dev/tests/test_final_phase12_capability_resolver.py dev/tests/test_final_phase14_serious_mission.py dev/tests/test_final_phase16_nonstop_runtime.py dev/tests/test_memory_phase10_gate.py -q`
  - Result: `29 passed, 5 warnings`.
- `python -m ruff check dev/tests/test_final_phase18_single_agent_gate.py`
  - Result: passed.
- `python -m py_compile dev/tests/test_final_phase18_single_agent_gate.py`
  - Result: passed.
- `npm test -- src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/QueryBar.test.tsx --pool=threads --poolOptions.threads.singleThread=true`
  - Result: `102 passed`.
  - Notes: existing QueryBar slash-command `act(...)` warnings still print.
- `npm run typecheck`
  - Result: passed.
- Live stack checks:
  - Backend `http://127.0.0.1:8000/health` returned OK.
  - Frontend `http://127.0.0.1:3000/workspace` returned `200`.
  - Engine `http://127.0.0.1:4096` returned `200`.
- Browser plugin proof:
  - Loaded `http://127.0.0.1:3000/workspace` with title `Workspace | Forge`.
  - Opened the Forge rail and confirmed Task Routing, Action Policy, and Add heading rendered with zero browser warning/error logs.
  - Opened the composer Options surface and confirmed final controls: `Single Agent`, `Use Existing Tools`, `Create Tools`, `Use Store`, `Run Policy`, `Nonstop`, `I Choose`, `Current Session`, and `Current Project`.
  - Confirmed stale public labels were absent from the opened Options surface: `Advanced Multi Agent`, `Local & Live`, and visible `IRB`.
  - Filled a no-send Phase 18 browser prompt and confirmed the `Start Nonstop` button enabled, then cleared the prompt. No live model-costing send was performed.
- `git diff --check -- dev/tests/test_final_phase18_single_agent_gate.py extra/reports/forge-final-phase-18-latest.md extra/docs/theplan.md GLANCE.md`
  - Result: passed; Git printed the existing Windows LF-to-CRLF working-copy warning for `GLANCE.md`.

## Gate Matrix

| Gate | Result | Evidence |
| --- | --- | --- |
| Capture context | Pass | Phase 18 gate test asserts selected model, files, tools, programs, taskation, capability, continuation, control, access, and memory context reach Single Agent runtime. |
| Use existing tools | Pass | Phase 18 gate test and Phase 12/10 packs prove existing tool resolution and `read_file` resource/action truth. |
| Create/test/use tools | Pass | Phase 18 gate test proves generated-tool registration/resource exposure and `test_tool` verification; Phase 10 pack covers cultivation rules. |
| Use Store where available | Pass | Phase 18 gate test proves `Use Store` and store search resources; Phase 10/12 packs cover store gating and suggestions. |
| Serious mission behavior | Pass | Phase 14 pack proves serious Build tasks dispatch or pause under governance without fixed artifact scaffolds. |
| Nonstop behavior | Pass | Phase 18 Nonstop test plus Phase 16 pack prove persisted Single Agent Nonstop runs, checkpoints, controls, and scope. |
| Action truth | Pass | Phase 18 gate test proves attempted/changed/verified/failed truth, persistence, and response-control blocks. |
| Response controls | Pass | Backend gate plus frontend AgentChatPanel/QueryBar tests and Browser proof confirm `forge_irb_v2` controls remain visible. |
| Memory scope | Pass | Phase 18 Nonstop test proves `all_projects` maps to workspace scope; memory Phase 10 gate remains green. |
| Verification/self-correction | Pass | Phase 18 failed-verification test proves failed tool verification stays failed and exposes recovery controls. |

## Notes

- The Browser proof intentionally stopped before submitting a live model prompt to avoid unintended model spend and workspace mutation. The backend gate pack uses deterministic fake runtime services to prove the Single Agent contract without relying on provider availability.
- Existing warnings are not new Phase 18 failures: Supabase/gotrue and FastAPI lifespan deprecations in backend tests, plus existing QueryBar `act(...)` warnings in frontend tests.
- Single Agent is now gated. Multi Agent remains a contract phase next; Super Multi Agent remains later.

## Next Phase

Phase 19 - Multi Agent contract.
