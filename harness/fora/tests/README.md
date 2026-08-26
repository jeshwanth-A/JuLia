# JuLia Test Suite

This directory contains regression, structure, integration, and hardening tests
for the JuLia web, API, runtime, and package surfaces.

## What is covered

- API contracts and smoke coverage
- Auth, CORS, and security guardrails
- Runtime hardening, persistence, and state boundaries
- Agent, tool, and view manager behavior
- Frontend onboarding, auth, and workspace-state regressions
- Plugin/package and service boundary checks

## Running tests

Run the full Python test suite:

```bash
pytest -q
```

Run the focused agent-platform convergence pass:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q dev/tests/test_phase2_hardening.py dev/tests/test_phase3_guardrails.py dev/tests/test_phase4_external_adapter_framework.py dev/tests/test_phase6_external_connector.py dev/tests/test_phase7_convergence.py
```

Run the Phase 10 convergence checks:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q harness/fora/tests/test_self_crud_e2e.py harness/fora/tests/test_cross_brain_consistency.py harness/fora/tests/test_permission_matrix.py
```

Run the repository verification gate:

```bash
python harness/fora/scripts/verify.py
```

Run the local Forge beta release gate for workspace launch readiness:

```bash
python harness/fora/scripts/verify.py --only-forge-beta-release-gate
```

Use this as the local "is Forge beta safe enough to launch?" check. It warns on
dirty state, scans diffs for accidental secrets, probes local service health
when services are already running, runs focused workspace frontend tests,
focused Files/Programs/Tools launch-path tests, provider setup recovery,
focused backend agent/provider/project/runtime tests, direct agent tool scoping,
scoped Ruff on touched
Python runtime files, deterministic `/workspace` Playwright smoke coverage with
project-scoped tool/work-item boot checks, and a live provider response smoke
only when local credentials are visible.

Run the Forge memory Phase 10 security/evaluation gate:

```bash
python harness/fora/scripts/verify.py --only-forge-memory-gate
```

## Notes

- Tests are organized around product boundaries rather than a single monolithic
  test harness.
- Many files intentionally validate guardrails, schema stability, and runtime
  behavior rather than only happy-path request flows.
