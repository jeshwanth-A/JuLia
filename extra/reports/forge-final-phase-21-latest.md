# Forge Final-Dev Phase 21 Report - Multi Agent Frontend Implementation

Date: 2026-05-12
HEAD: `41864a4`
Status: Pass

## Goal

Render the Phase 20 Multi Agent runtime clearly in `/workspace` without pulling in Super Multi Agent UI or recursive command governance.

## What Changed

- Added a frontend normalizer for `multi_agent_run_graph_v1` in `dev/frontend/src/types/multiAgentGraph.ts`.
- Added `MultiAgentGraphView` to render owner status, child agent status, model/task assignment, child output summaries, terminal reasons, resources, guild presets, parent synthesis, and graph/child action truth.
- Updated `MessageRenderer` and `useAgent` so WebSocket and response-envelope outputs keep and render `output.multi_agent_run_graph`.
- Reworked the settings-backed task routing editor into a Guild Presets UI while preserving the compatible `plugin.loop.routing_headings` storage key.
- Added optional `guidance` preservation through frontend settings normalization, backend settings normalization, and turn-orchestrator heading normalization.
- Updated Multi Agent submits to send `multi_agent_guild_presets` in top-level context, `session_overrides`, and `forge_captured_turn_context_v1` when `taskation_mode=multi_agent`.

## Files Touched

- `dev/frontend/src/types/multiAgentGraph.ts`
- `dev/frontend/src/components/workspace/MultiAgentGraphView.tsx`
- `dev/frontend/src/components/workspace/MessageRenderer.tsx`
- `dev/frontend/src/hooks/useAgent.ts`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/chat/useAgentChatController.ts`
- `dev/frontend/src/components/workspace/settings/SettingsPanels.tsx`
- `dev/frontend/src/components/workspace/settings/settingsTypes.ts`
- `dev/frontend/src/components/workspace/settings/settingsUtils.ts`
- `dev/frontend/src/components/workspace/SettingsTab.tsx`
- `dev/frontend/src/app/globals.css`
- `system/settings/settings_registry.py`
- `system/settings/settings_registry_transform.py`
- `system/kernel/turn_orchestrator.py`
- Focused tests in `MessageRenderer.test.tsx`, `useAgent.test.tsx`, `SettingsPanels.test.tsx`, `AgentChatPanel.test.tsx`, and `dev/tests/test_settings_structure.py`

## Verification

```text
cd dev/frontend
npm test -- src/components/workspace/MessageRenderer.test.tsx src/hooks/useAgent.test.tsx src/components/workspace/settings/SettingsPanels.test.tsx src/components/workspace/AgentChatPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true
```

Result: `4 passed`, `80 tests passed`.

```text
python -m pytest dev/tests/test_settings_structure.py::test_task_routing_headings_default_and_normalize -q
```

Result: `1 passed`, with the existing Supabase `gotrue` deprecation warning.

```text
cd dev/frontend
npm run typecheck
```

Result: passed.

```text
git diff --check -- <phase-21 touched files>
```

Result: no whitespace errors; Git printed existing LF-to-CRLF warnings for tracked files.

## Browser Proof

Browser Use IAB loaded `http://127.0.0.1:3000/workspace` with title `Workspace | Forge`.

Live DOM proof:

- Options dialog opened.
- `Agent Structure` selector was changed to `Multi Agent`.
- Guild Presets editor was present.
- `Add guild preset` button was present.
- Guidance textboxes were present (`3` visible from existing presets).
- Browser console contained only the standard React DevTools info message and no warning/error entries from the Phase 21 UI.

## Known Boundaries

- Phase 21 does not implement Super Multi Agent UI, runtime recursion, or command governance.
- Phase 21 browser proof verifies the live selector and Guild Presets UI. The actual delegated graph rendering is covered by focused component/transport tests because a live useful Multi Agent task gate belongs to Phase 22.

## Next

Phase 22 should run real delegated tasks end to end through the Phase 20 runtime and Phase 21 UI, prove inspectable child outputs/resources/action truth, and write the Multi Agent gate report.
