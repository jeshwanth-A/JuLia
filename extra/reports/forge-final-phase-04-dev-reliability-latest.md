# Forge Final Dev Build - Phase 04 Dev Reliability

Phase: 4 - Dev stack reliability and trusted execution profile
Status: Complete, with one live-process caveat
Date: 2026-05-08
Executor: GPT-5.5 xhigh Codex
Scope: Runtime stability only. No agent topology work and no response UI redesign.

## Summary

Phase 4 implemented the trusted dev execution profile and tightened the local dev stack around canonical ports.

Local script and dynamic Python-handler execution still default to disabled, but a named trusted dev profile can now be enabled with `JULIA_TRUSTED_DEV_EXECUTION=1`. The legacy `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1` path remains compatible. `JULIA_DISABLE_TRUSTED_DEV_EXECUTION=1` pauses the profile as a kill switch.

The profile is now visible in sandbox execution metadata, runtime capability matrices, and runnable-program API payloads. Runnable Programs use the trusted profile to grant the internal `run_script` boundary in dev while still writing normal action logs. The local dev-bypass account gets a non-production project-limit lift so audit fixture creation is not blocked by the free-tier 3-project cap.

## Files Changed

```text
system/kernel/sandbox.py
tools/runtime/tool_confirmation.py
dev/backend/services/runtime_backbone_service.py
dev/backend/services/marketplace_account_service.py
dev/scripts/dev.py
dev/tests/test_final_phase4_dev_reliability.py
extra/reports/forge-final-phase-04-dev-reliability-latest.md
GLANCE.md
```

Several of the source files were already dirty before this pass. This phase kept edits scoped to the trusted profile, dev boot/checks, dev project-limit override, runnable-program execution profile, and focused tests.

## Implementation Details

- Added `forge_execution_profile_v1` via `local_execution_profile_status()`.
- Kept local execution disabled by default unless `JULIA_TRUSTED_DEV_EXECUTION=1` or the legacy sandbox env is set.
- Added `JULIA_DISABLE_TRUSTED_DEV_EXECUTION=1` as a pause/kill switch.
- Added execution-profile metadata to sandbox results.
- Added execution-profile availability to `/api/runtime/capability-matrix`.
- Added execution-profile payloads to runnable file listing/run responses.
- Allowed trusted-dev runnable program runs to pass the internal permission approval into `run_script`; the execution remains action-logged.
- Lifted `dev-local-user` / `buyer-local-user` project quota to `JULIA_DEV_MAX_ACTIVE_PROJECTS` or `50` in non-production only.
- Added `dev/scripts/dev.py doctor` and `dev/scripts/dev.py clean-web`.
- Made `dev/scripts/dev.py web` enforce port `3000`, stop existing frontend listeners, and optionally clear `.next` via `JULIA_CLEAN_NEXT_ON_START=1`.
- Made `dev/scripts/dev.py api` enforce port `8000` and set `JULIA_TRUSTED_DEV_EXECUTION=1` plus `JULIA_DEV_MAX_ACTIVE_PROJECTS=50`.
- Made `dev/scripts/dev.py engine` set `JULIA_OPENCODE_PORT=4096`.

## Verification

Passed:

```text
python -m py_compile system/kernel/sandbox.py tools/runtime/tool_confirmation.py dev/backend/services/runtime_backbone_service.py dev/backend/services/marketplace_account_service.py dev/scripts/dev.py dev/tests/test_final_phase4_dev_reliability.py
python -m pytest dev/tests/test_final_phase4_dev_reliability.py -q
python -m pytest dev/tests/test_security_hardening.py::test_sandbox_execution_disabled_without_explicit_opt_in dev/tests/test_runtime_resources_phase2.py::test_runnable_files_list_and_run_are_project_scoped dev/tests/test_dynamic_tools.py dev/tests/test_marketplace_phase3_backend_authority.py::test_project_duplicate_respects_quota_and_records_usage -q
python -m ruff check system/kernel/sandbox.py tools/runtime/tool_confirmation.py dev/backend/services/runtime_backbone_service.py dev/backend/services/marketplace_account_service.py dev/scripts/dev.py dev/tests/test_final_phase4_dev_reliability.py
python dev/scripts/dev.py doctor
python dev/scripts/dev.py web --dry-run
python dev/scripts/dev.py clean-web --dry-run
```

Results:

```text
dev/tests/test_final_phase4_dev_reliability.py: 5 passed, 5 warnings
adjacent regression pack: 9 passed, 5 warnings
py_compile: passed
ruff: All checks passed
```

Browser Use proof:

```text
http://127.0.0.1:3000/workspace
title: Workspace | Forge
canonicalPort: true
workspaceReady: true
noResponseState: true
browser console errors: 0
```

Live local stack after cleanup/restart:

```text
frontend port 3000: single listener
backend port 8000: listener present
engine port 4096: listener present
/health: 200 ok
/ready: 200 ready=true, readiness=degraded due existing persistence/SMTP dev dependencies
```

## Live-Process Caveat

This machine had stale backend reloader processes from before the Phase 4 restart. They kept serving old `/api/runtime/capability-matrix` and `/api/account/limits` responses until the old uvicorn parent/children were fully cleared. The focused TestClient and direct service tests verify the new behavior authoritatively; fresh starts through `python dev/scripts/dev.py api` use the trusted profile and lifted dev project limit.

## Done Criteria Mapping

| Phase 4 criterion | Status |
| --- | --- |
| Browser workspace loads on canonical port | Pass |
| Backend remains healthy after dynamic-tool and program execution flows | Pass in focused backend tests |
| Codex can create test projects without project-limit failure | Pass for non-production dev-bypass users |
| Trusted local execution works in dev | Pass |
| Execution-profile status is visible/auditable | Pass |
| Duplicate frontend detection/cleanup exists | Pass |
| `.next` cleanup path exists | Pass |

## Remaining Risks

- The trusted dev profile is intentionally not OS-isolated. It must stay explicit and local-only.
- Existing stale backend processes can still confuse live verification if they are not stopped before starting `dev.py api`.
- `/ready` is still degraded in local dev because persistence auto mode and SMTP are degraded; this is unchanged from Phase 0 and not a Phase 4 regression.

