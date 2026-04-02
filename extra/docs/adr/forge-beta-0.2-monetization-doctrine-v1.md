# Forge Beta 0.2 Monetization Doctrine v1

Status: Accepted
Owner: Jeshwanth
Date: 2026-04-02
Scope: Freezes the first paid Forge monetization model after beta `0.1` launch observation so payment work can start without reopening beta `0.1` launch decisions.

Master plan reference: `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
Depends on:
- `JuLia/extra/docs/adr/forge-beta-0.1-identity-doctrine-v1.md`
- `JuLia/extra/docs/adr/forge-beta-0.1-cutover-operations-doctrine-v1.md`

## Decision Order

When there is a conflict, follow this order:

1. This doctrine for the beta `0.2` monetization contract.
2. `forge-beta-0.1-cutover-operations-doctrine-v1.md` for the live beta `0.1` operating baseline.
3. `forge-beta-0.1-identity-doctrine-v1.md` for identity-card, BYOK, and account-boundary rules that remain in force.
4. `forge-beta-0.2-monetization-plan.md` for implementation sequencing.
5. `forge-beta-0.2-pricing-and-billing.md` for the detailed pricing and billing surface.

## Frozen Decisions

### Plan Model

The first public paid plan lineup for beta `0.2` is:

- `free`
- `pro`
- `max`

`max` is the public name for the highest self-serve tier. Until a later persistence migration lands, it may map internally to the existing `enterprise` quota bucket.

### Price and Quota Contract

| Plan | Monthly price | Storage | Active projects | Upload/day | Max file | Upload rate | Internal key |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `free` | `$0` | `500 MB` | `3` | `100 MB` | `25 MB` | `30 uploads / 5 min` | `free` |
| `pro` | `$20` | `50 GB` | `25` | `5 GB` | `500 MB` | `120 uploads / 5 min` | `pro` |
| `max` | `$60` | `500 GB` | `100` | `50 GB` | `5 GB` | `600 uploads / 5 min` | `enterprise` during transition |

The paid value is higher storage and higher usage ceilings, not bundled AI credits.

### Payment Provider and Billing Model

- The first payment provider is `Stripe`.
- Billing currency is `USD`.
- The first subscription model is self-serve monthly recurring billing.
- Annual billing is not part of the initial beta `0.2` payment release.
- The free plan is the standing trial path; no separate paid free-trial program is required for the initial release.

### Auth and OAuth Rule

- Email/password remains a complete auth floor for beta `0.2`.
- If Google OAuth was deferred from beta `0.1`, it is still not required to ship beta `0.2` payments.
- Google login may still ship in beta `0.2` when credentials are ready, but it does not block payment work.

### Identity Card Rule

- The base identity card stays free.
- The card remains primarily identity-driven, not a core paywall.
- Premium card cosmetics are not part of the initial beta `0.2` payment release.

### Optional Monetization Experiments

The following may become later monetization experiments, but they are not core access features and they do not block the initial beta `0.2` subscription release:

- premium card cosmetics
- vanity username changes
- founder bundles
- gifting

### AI Entitlement Rule

- Beta `0.2` subscriptions do not include platform AI credits.
- Forge stays BYOK-first for AI usage during the first payment release.
- Payment work must not silently turn the plan system into model-credit billing.

## Versioned Repo Surfaces

- `dev/backend/forge_config.py` for importable monetization constants.
- `dev/frontend/src/lib/forgeConfig.ts` for frontend-facing monetization constants.
- `dev/scripts/forge_phase8_monetization_runner.py` for the frozen report capture.
- `extra/jplan/forge-beta-0.2-monetization-plan.md` for implementation sequencing.
- `extra/docs/forge-beta-0.2-pricing-and-billing.md` for the pricing and billing surface.
- `extra/reports/forge-phase8-monetization-freeze-latest.md` for the latest frozen contract snapshot.

## Exit Criteria Mapping

Phase `8` is green when all of the following are true:

- The first paid plan lineup is frozen.
- `free`, `pro`, and `max` storage and usage ceilings are frozen.
- The first payment provider and subscription model are frozen.
- The Google OAuth rule for beta `0.2` is frozen.
- The identity-card monetization boundary is frozen.
- Optional monetization experiments are classified as non-core access features.
