# Forge Final-Dev Phase 12 - Capability Availability Resolver

Date: 2026-05-09
HEAD: 41864a4
Plan: `extra/docs/theplan.md`
Contract: `extra/docs/forge-capability-availability-resolver.md`

## Result

Phase 12 is implemented locally. Forge now evaluates capability availability before dispatch and records the decision into turn state, agent context, action truth, and response controls.

- `CapabilityAvailabilityResolver` checks selected existing tools, project tools, store/package tools, and generated-tool options.
- Non-actionable and chat-only turns are skipped instead of forced through tool resolution.
- `Forge Chooses` proceeds when a capability is found and injects a creation hint when `Create Tools` can satisfy a missing capability.
- `I Choose` now waits at the decision boundary for both generated-tool suggestions and already-found tools.
- Missing capabilities surface `capability_resolution` blocks, option/tool resources, and create/search/adjust/use actions.
- The backend IRB contract now preserves `capability_resolution`, `create_tool`, `search_store`, `adjust_capabilities`, and `use_tool` instead of normalizing them back to generic text/apply actions.
- The frontend now renders capability-resolution controls and preserves `suggested` resource status.

## Files Changed In This Gate Pass

- `system/contracts/forge_irb_v2.py`
- `system/kernel/capability_resolver.py`
- `dev/frontend/src/types/forgeIrb.ts`
- `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx`
- `dev/frontend/src/app/globals.css`
- `dev/frontend/src/components/workspace/QueryBar.test.tsx`
- `dev/tests/test_final_phase12_capability_resolver.py`
- `extra/reports/forge-final-phase-08-response-controls-latest.md`
- `extra/reports/forge-final-phase-12-capability-resolver-latest.md`
- `GLANCE.md`

## Verification

- `python -m py_compile system/contracts/forge_irb_v2.py system/kernel/capability_resolver.py system/kernel/action_truth_service.py system/kernel/turn_orchestrator.py dev/tests/test_final_phase12_capability_resolver.py` -> passed
- `python -m pytest dev/tests/test_final_phase12_capability_resolver.py -q` -> `4 passed, 1 warning`
- `python -m pytest dev/tests/test_final_phase12_capability_resolver.py dev/tests/test_final_phase10_tool_cultivation.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_settings_structure.py -q` -> `29 passed, 5 warnings`
- `npm --prefix dev/frontend test -- src/components/workspace/QueryBar.test.tsx --pool=threads --poolOptions.threads.singleThread=true` -> `43 passed`
- `npm --prefix dev/frontend run typecheck` -> passed
- Browser Use reloaded `http://localhost:3000/workspace` after cleaning duplicate local listeners -> title `Workspace | Forge`; `Workspace navigation` and `Agent query input` were present; fresh warning/error console logs were empty.

## Remaining Boundaries

- Store/package discovery is limited to the existing store/tool surfaces. Phase 12 gates and surfaces those paths; it does not implement a new marketplace search backend.
- Multi Agent orchestration and Nonstop runtime are explicitly excluded from Phase 12 and remain later plan work.
- The frontend test command still prints the two pre-existing QueryBar slash-command `act(...)` warnings.
