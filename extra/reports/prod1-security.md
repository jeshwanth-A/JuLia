# prod1 security checklist

Generated: 2026-03-05T11:00:03+00:00

## Checklist

- [x] Capability enforcement remains centralized under `system` contracts.
- [x] Runtime package install paths constrained to canonical roots (`system/packages/*`).
- [x] Unknown runtime legacy roots are not used by canonical runtime imports.
- [x] Sandbox defaults remain deny-by-default for network (`allow_network_default=False`).
- [x] Migration is idempotent via sentinel guard (`workspace-data-migration-v1.json`).
- [x] Verification suite (`python dev/scripts/verify.py`) completed successfully.

## Findings

- Direct legacy runtime import references in canonical runtime dirs: `0`.
- Legacy root string references in canonical runtime dirs (`workspace_data`): `6`.
- No new external trust bypasses were introduced in the cutover changeset.
