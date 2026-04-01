# Marketplace Phase 10 Release Checklist

This checklist is the release gate for the JuLia marketplace launch candidate.
Do not ship production marketplace traffic until every blocking item below is
green.

## Production guardrails

- `JULIA_AUTH_MODE=supabase` with valid `SUPABASE_URL` and service-role key.
- `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET` are set in the deployed API.
- `CORS_ALLOW_ORIGINS` is an explicit allowlist for production web origins.
- `WEB_BASE_URL` or the Stripe return/success/cancel URLs point at the deployed
  frontend.
- Admin operators have access to `/api/admin/platform-health`,
  `/api/admin/audit`, `/api/admin/finance/reconciliation`, and support routes.

## Verification gate

- Run `python dev/scripts/dev.py verify`.
- Run the focused marketplace backend pack:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.. python -m pytest -q dev/tests/test_auth_guardrails.py dev/tests/test_marketplace_phase3_backend_authority.py dev/tests/test_marketplace_phase4_finance_truth.py dev/tests/test_marketplace_phase6_operational_backend.py dev/tests/test_marketplace_phase10_release_gate.py
```

- Run the focused marketplace frontend pack:

```bash
cd dev/frontend
npm run test -- "src/app/plugins/page.test.tsx" "src/app/account/page.test.tsx" "src/app/seller/page.test.tsx" "src/app/seller/onboarding/page.test.tsx" "src/app/(admin)/admin/page.test.tsx"
```

## Migration drill

- Apply marketplace schema migrations in a non-production environment first:
  `supabase_marketplace_phase2.sql`, `supabase_marketplace_phase4_finance.sql`,
  `supabase_marketplace_phase5_trust.sql`, and
  `supabase_marketplace_phase6_operations.sql`.
- Rehearse rollback before production rollout:
  capture a database snapshot, keep the previous app deploy ready, and verify
  that webhook replay plus finance reconciliation can restore derived state.
- After migration, confirm the admin platform health payload includes
  `flow_observability` and that audit export includes checkout/onboarding
  actions.

## Smoke flows

- Seller onboarding creates a Stripe Connect link and the returned account can
  transition to `active`.
- A paid listing checkout creates an order and grants an entitlement after the
  successful payment path completes.
- Admin dashboard shows submission, refund, dispute, payout-failure, and abuse
  counts without missing-field regressions.
- Seller dashboard shows finance totals, active listings, moderation backlog,
  and notifications from the backend contract.

## Sign-off

- Engineering signs off on release-gate verification results.
- Operations signs off on support, moderation, finance, and abuse runbooks.
- Finance signs off that reconciliation and refund/dispute workflows are ready.
- Any open blocker in finance truth, entitlement repair, moderation, or
  production auth stops release.
