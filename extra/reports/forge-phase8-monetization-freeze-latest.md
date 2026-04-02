# Forge Phase 8 Beta 0.2 Monetization Contract Freeze

- Generated: `2026-04-02T03:55:02+00:00`
- Status: `frozen`
- Phase 7 report: `extra\reports\forge-phase7-live-ops-latest.md`
- Phase 7 status: `ready`
- Phase 7 public status: `pending`
- Payment provider: `stripe`
- Billing currency: `usd`
- Subscription model: `monthly_self_serve`

## Paid Plan Contract

| Plan | Monthly price | Storage | Active projects | Upload/day | Max file | Upload rate | Internal key |
| --- | --- | --- | --- | --- | --- | --- | --- |
| free | $0/mo | 500 MB | 3 | 100 MB | 25 MB | 30 uploads / 5 min | free |
| pro | $20/mo | 50 GB | 25 | 5 GB | 500 MB | 120 uploads / 5 min | pro |
| max | $60/mo | 500 GB | 100 | 50 GB | 5 GB | 600 uploads / 5 min | enterprise |

## Contract Notes

- `free`: Base identity card stays free; BYOK-only AI remains the default.
- `pro`: First paid self-serve tier for heavier personal and small-team use.
- `max`: Public beta 0.2 name for the highest self-serve tier. Internally maps to the existing enterprise quota defaults until migration lands.

## Access and Identity Rules

- Google OAuth rule: not required for beta 0.2 if it was deferred from beta 0.1.
- AI entitlement rule: subscriptions do not include platform AI credits.
- Card rule: base identity card stays free.
- Premium card cosmetics rule: not in the initial beta 0.2 payment release.
- Optional monetization experiments: `premium_card_cosmetics, vanity_username_changes, founder_bundle, gifting`.
- Annual billing: `disabled`.

## Supporting Documents

- Monetization plan: `extra\jplan\forge-beta-0.2-monetization-plan.md`
- Pricing and billing doc: `extra\docs\forge-beta-0.2-pricing-and-billing.md`
- Doctrine ADR: `extra\docs\adr\forge-beta-0.2-monetization-doctrine-v1.md`

## Repo Provenance

- Current branch: `main`
- Commit hash: `38d4dd51562c0fe7ed8c79484446501472cd40a1`
- Tags at `HEAD`: `(none)`

## Command Output

### Current commit

- Cwd: `.`
- Exit code: `0`
- Command: `git rev-parse HEAD`

### stdout

```text
38d4dd51562c0fe7ed8c79484446501472cd40a1
```

### stderr

```text
(empty)
```

### Current branch

- Cwd: `.`
- Exit code: `0`
- Command: `git branch --show-current`

### stdout

```text
main
```

### stderr

```text
(empty)
```

### Tags at HEAD

- Cwd: `.`
- Exit code: `0`
- Command: `git tag --points-at HEAD`

### stdout

```text
(empty)
```

### stderr

```text
(empty)
```

### Working tree status

- Cwd: `.`
- Exit code: `0`
- Command: `git status --short`

### stdout

```text
M README.md
 M dev/backend/forge_config.py
 M dev/backend/services/auth_service.py
 M dev/backend/services/persistence_service.py
 M dev/deploy/.env.production.example
 M dev/deploy/README.md
 M dev/frontend/src/app/account/page.test.tsx
 M dev/frontend/src/app/account/page.tsx
 M dev/frontend/src/app/auth-guardrails.test.tsx
 M dev/frontend/src/app/plugins/page.test.tsx
 M dev/frontend/src/app/plugins/page.tsx
 M dev/frontend/src/lib/api.ts
 M dev/frontend/src/lib/forgeConfig.ts
 M dev/scripts/dev.py
 M dev/scripts/verify.py
 M dev/tests/integration/test_api_routes_integration.py
 M dev/tests/test_forge_phase2_backend_authority.py
 M extra/docs/adr/README.md
 M extra/jplan/forge-beta-0.1-launch-plan.md
 M extra/legacy-cutover/root-dirs/apps/api/forge_config.py
 M extra/legacy-cutover/root-dirs/apps/api/services/auth_service.py
 M extra/legacy-cutover/root-dirs/apps/api/services/persistence_service.py
?? dev/deploy/phase7/
?? dev/scripts/forge_phase6_launch_runner.py
?? dev/scripts/forge_phase7_cutover_runner.py
?? dev/scripts/forge_phase8_monetization_runner.py
?? dev/tests/test_forge_phase6_launch_contract.py
?? dev/tests/test_forge_phase6_launch_smoke.py
?? dev/tests/test_forge_phase7_cutover_contract.py
?? dev/tests/test_forge_phase8_monetization_contract.py
?? extra/docs/adr/forge-beta-0.1-cutover-operations-doctrine-v1.md
?? extra/docs/adr/forge-beta-0.2-monetization-doctrine-v1.md
?? extra/docs/forge-beta-0.2-pricing-and-billing.md
?? extra/jplan/forge-beta-0.2-monetization-plan.md
?? extra/reports/forge-phase6-launch-gate-latest.md
?? extra/reports/forge-phase6-launch-smoke-checklist.md
?? extra/reports/forge-phase6-rollback-steps.md
?? extra/reports/forge-phase7-cutover-checklist.md
?? extra/reports/forge-phase7-first-24h-rollback-note.md
?? extra/reports/forge-phase7-live-ops-latest.md
?? extra/reports/forge-phase8-monetization-freeze-latest.md
?? system/packages/available/integration-b96e9bac/
```

### stderr

```text
(empty)
```
