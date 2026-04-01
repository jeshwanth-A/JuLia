# Phase 0 — `julia2` Salvage Matrix

Status: Frozen
Date: 2026-03-14
Source: `work/julia2/` (relative to dev root)

This document classifies all content in the `julia2` work directory into three disposition buckets. Only **concepts** may be salvaged — code must be rebuilt against JuLia's real contracts.

---

## Adopt Concept and Rebuild Properly

These ideas are worth implementing, but must be rebuilt from scratch against JuLia's actual authoritative surfaces.

| `julia2` Item | Concept | Rebuild Target in JuLia | Phase |
|---|---|---|---|
| CI workflow files | Automated verification pipeline | `.github/workflows/ci.yml` — must run JuLia's real `pytest`, frontend lint/build; must fail honestly | Phase 1 |
| Active brain summary UI | User-visible brain identity and status | Wire to `agents/runtime/adapter_registry.py` and real health normalization in `system/kernel/audit.py` | Phase 3 |
| Action log inspector UI | User inspection of what happened | Wire to `ActionLogRecord` and `RuntimeBackboneServicePort.list_action_logs()` / `get_action_log()` | Phase 3 |
| `tools/crud/crud_tools.py` | Resource-level CRUD tool surface | Evaluate gaps against `PHASE1_CRUD_MATRIX_V1` in `system/contracts.py`; complete only missing operations | Phase 4 |

---

## Maybe Later

These concepts may be useful but should not be adopted until later phases when the prerequisite surfaces are stable.

| `julia2` Item | Concept | Precondition | Earliest Phase |
|---|---|---|---|
| `system/storage/` storage backend seam | Pluggable storage backends | Must be introduced **behind** JuLia's real persistence contracts (`persistence_service.py`, `context_store.py`) | Phase 7+ |
| `Makefile` | Developer command wrapper | Must map to real commands already used by the repo (`pytest`, `npm run`, etc.) | Phase 8 |
| `docker-compose.yml` | Container orchestration | Must start the actual supported stack without hiding failures | Phase 8 |
| `models/` directory | Dedicated model management module | Only if it adds value beyond current `model_service.py`; no new shadow system | Phase 7+ |
| `dev/engine/` | Engine abstraction | Only if it aligns with existing compute bridge / agent runtime; must not duplicate `agent_manager.py` | Phase 7+ |
| `CHANGELOG.md` | Release tracking | Useful after Phase 9 when version milestones are real | Phase 9 |

---

## Reject As-Is

These items must **not** be imported, merged, or adapted from `julia2`. They either introduce fake completion, bypass authority, or mask failures.

| `julia2` Item | Reason for Rejection |
|---|---|
| Generic CRUD abstractions (any `julia2` tools/services that bypass `PHASE1_CRUD_MATRIX_V1`) | JuLia already has a real governed CRUD surface with specific resource types, permission gating, and audit. Generic abstractions lose the authority model. |
| In-memory or stubbed storage implementations presented as production-ready | JuLia has real persistence via `persistence_service.py` (35KB) and `context_store.py` (98KB). Stubs would regress durable storage guarantees. |
| New routers not mounted in `dev/backend/main.py` | Unmounted routers are dead code. All API surfaces must be reachable through the real application. |
| Tests whose expectations diverge from implementation truth | Tests must exercise the real implementation. Mocked-out tests that pass against different code create false confidence. |
| CI using `|| true` or any success-masking pattern | CI must fail honestly. Masked failures hide regressions. |
| `julia2/agents/contracts.py` and `julia2/system/contracts.py` as direct replacements | JuLia's contracts are more mature (agents: 428 lines with full adapter reference; system: 1693 lines with vocabulary, CRUD matrix, all record types). Direct replacement would lose integrated depth. |
| `julia2/README.md` or `julia2/SECURITY.md` as overrides | JuLia already has maintained versions of these files. |

---

## Decision Record

- **Canonical base**: `JuLia/` (the current repository root)
- **`julia2`** is an **idea mine**, not a merge target
- No code from `julia2` may be copied directly into `JuLia/`
- Concepts may be rebuilt only when they fit JuLia's real contracts and pass integration against the authoritative surfaces documented in `phase0-baseline-truth.md`
