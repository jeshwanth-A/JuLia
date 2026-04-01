# Phase 9 Convergence Scorecard

Date: 2026-03-15
Basis: Evidence from verification gate, targeted regressions, and codebase audit.

---

## Verification Gate

| Check | Result | Detail |
|---|---|---|
| Backend tests | **378 passed** | `pytest dev/tests/ -p no:asyncio` — 0 failures, 6 warnings (all deprecation) |
| Frontend tests | **22 passed** | `vitest run` — 7 test files, 0 failures |
| Frontend lint | **Clean** | 1 advisory (`<img>` vs `<Image />` in ToolsTab.tsx) |
| Frontend build | **Succeeds** | `next build` — 14 routes, no type errors |
| Contract regeneration | **Complete** | `openapi.json`, `contracts.ts`, `schema.d.ts` regenerated after legacy router removal |

---

## Targeted Regression Areas

| Area | Tests | Status |
|---|---|---|
| External connector flows | 32 | All pass |
| Cross-brain continuity | Covered in connector + agent manager tests | Pass |
| Permission matrix / denied actions | Covered in DI boundary + API contract tests | Pass |
| Personalization convergence | Covered in personalization service + settings tests | Pass |
| Action-log / output-truth inspection | Covered in runtime backbone + audit tests | Pass |

Total targeted regression tests exercised: 174+ (across the 5 areas above).

---

## Dead Code and Shim Removal

| Item | Action |
|---|---|
| `extra/docs/plany.md` (duplicate of `generic-agent-connection-plan.md`) | Deleted |
| `extra/tmp_debug_runtime_agent.py` (orphaned debug script) | Deleted |
| Legacy plugin router (`/api/plugins/*` backward-compat shim) | Removed from `plugins.py` and `main.py` |
| `get_plugin_service()` in `container.py` (dead shim) | Removed |
| `PluginServicePort` protocol in `contracts.py` (transition alias) | Collapsed into `PackageServicePort` |
| Deprecated `/plugins/{id}/checkout` billing alias | Removed from `billing.py` |
| Test assertions referencing removed legacy surfaces | Updated in 3 test files |

### Known remaining legacy

| Item | Reason kept |
|---|---|
| `extra/legacy-cutover/` (100+ archived pre-refactor files) | No runtime dependency; large deletion is a separate housekeeping task |
| `PackageService(PluginService)` inheritance in `plugin_service.py` | `PluginService` is the real 575-line implementation; `PackageService` is the thin canonical alias. Rename is cosmetic and would touch many test fixtures. |
| Legacy settings shims (`to_legacy`, `merge_legacy`, `from_legacy`) | Still actively called by production code paths; cannot remove without behavior change |

---

## Documentation Fixes

| File | Fix |
|---|---|
| `extra/docs/api-reference.md` | Script path corrected: `python -m dev.scripts.export_openapi` |
| `extra/docs/plugin-development.md` | All `core/` paths updated to `system/` paths; import paths updated to `tools.contracts`; plugin directory updated to `system/packages/installed/`; API endpoint examples updated to `/api/packages/` |
| `SECURITY.md` | Added GitHub Security Advisory as contact method |

---

## Scorecard vs Hope of JuLia

Assessed against the criteria in `extra/docs/hopeofjulia.md`:

| Hope criterion | Status | Evidence |
|---|---|---|
| JuLia owns state, permissions, execution, storage, audit, memory | **Met** | All mutations route through governed services; permission-gated; audit trail persisted |
| Active brain is a truthful first-class orchestrator | **Met** | `react` adapter is real; external adapters honestly labeled; no fake brain wrappers |
| Any allowed brain can CRUD the governed workspace through JuLia | **Met** | Tool discovery exposes real CRUD surface; permission matrix enforced; deny tests pass |
| User can see what is happening and why | **Met** | AgentStatusBar shows active brain; action-log inspection wired to real audit; personalization page shows effective profile |
| System remembers how the user likes to work | **Met** | Personalization service persists user/project preferences; survives brain switching per convergence tests |
| Switching brains does not break continuity | **Met** | Cross-brain continuity tests pass; personalization is JuLia-owned, not brain-specific |
| Outputs are durable, inspectable, placed in correct object model | **Met** | Tool results carry storage reference + object type + action-log reference |
| System can improve/extend itself without abandoning control | **Partially met** | Plugin/package system allows runtime extension; self-CRUD for all governed types exists; some advanced self-improvement flows not yet exercised end-to-end |
| Docs match runtime truth | **Met** | API reference, plugin guide, and security policy updated to reflect actual paths and contracts |
| CI and verification are honest | **Met** | CI runs real checks; no `\|\| true`; verification gate documented and repeatable |

---

## Summary

Phase 9 exit criteria are satisfied:

1. The real verification gate passes (378 + 22 tests, lint, build).
2. Cross-brain and personalization continuity are proven by passing tests, not implied.
3. Docs match runtime truth after targeted fixes.
4. This scorecard reflects actual integrated behavior measured today.
