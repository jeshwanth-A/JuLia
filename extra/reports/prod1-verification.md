# prod1 verification report

Generated: 2026-03-05T11:00:03+00:00

## Validation runs

- `python dev/scripts/verify.py` passed.
- Result: `126 passed` tests, frontend lint/build succeeded.

## Runtime legacy import audit (canonical runtime dirs)

| Check | Count |
| --- | ---: |
| Core imports (`core.*`) | 0 |
| Apps imports (`apps.*`) | 0 |
| `workspace_data` refs | 6 |
| Legacy plugin roots (`plugins/available|installed`) | 0 |

## Canonical root checks

| Path/Contract | Status |
| --- | --- |
| `user/active_profile.json` exists | PASS |
| `user/profiles/local/` exists | PASS |
| `system/packages/installed/` exists | PASS |
| `system/packages/available/` exists | PASS |
| `dev/engine/opencode.json` exists | PASS |

## Notes

- Workspace data migration sentinel: `user/profiles/local/state/workspace-data-migration-v1.json`.
- Path mapping ledger: `extra/reports/prod1-baseline/path-mapping-ledger.json`.
