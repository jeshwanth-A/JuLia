# Phase 0 — Frozen Anti-Goals

Status: Frozen
Date: 2026-03-14

These anti-goals govern **all phases** of the Realization Convergence Plan. Any proposed change that violates these rules must be rejected or redesigned before proceeding.

---

## Anti-Goals

### 1. No shallow replacement of real JuLia services

JuLia has real, integrated services for personalization (73KB), persistence (35KB), connector management (47KB), context storage (98KB), and agent lifecycle (61KB). These must not be replaced with thinner abstractions just because they look cleaner on paper. Improvements must be made **within** these services or via decomposition that preserves outward behavior (Phase 7).

### 2. No unmounted routers

Every API router must be mounted in `dev/backend/main.py`. Routers that exist as files but are not reachable through the application are dead code and must not be committed.

### 3. No stubbed persistence presented as complete

All storage operations must go through the real persistence layer (`persistence_service.py`, `context_store.py`). In-memory or stubbed implementations may exist only in test fixtures, never in production paths. Any storage abstraction must be introduced **behind** the existing persistence contracts.

### 4. No test suites that diverge from implementation truth

Tests must exercise the real implementation. Test expectations must match actual runtime behavior. If a test needs to mock a dependency, the mock must honor the same contract as the real implementation. Tests that pass against a different code path than production create false confidence and must be rejected.

### 5. No CI that masks failures

CI pipelines must fail honestly. `|| true`, `continue-on-error: true` (unless for optional advisory steps), and any other pattern that converts a failure into a pass are prohibited. A failed lint, test, or build must make the CI run fail.

### 6. No blind import of `julia2` code

`work/julia2/` is an idea mine, not a merge target. Concepts may be salvaged and rebuilt against JuLia's real contracts (as classified in `phase0-julia2-salvage-matrix.md`), but code must never be copied directly into `JuLia/`.

### 7. No frontend-heavy work that outruns backend truth surfaces

Frontend/UX work must not begin until the backend truth surfaces it depends on are frozen. Specifically:
- Brain status UI requires frozen brain-status contract (Phase 2)
- Action log inspector requires frozen action-truth surface (Phase 2)
- Personalization transparency requires frozen personalization transparency contract (Phase 2)

This prevents churn from UI code being built against shifting backend payloads.

---

## Enforcement

These anti-goals should be checked at:

1. **Plan review** — before any phase begins implementation
2. **Code review** — before any PR is merged
3. **CI gates** — automated where possible (unmounted routers, test truth)
4. **Phase exit** — as part of exit criteria validation
