# Forge Beta 0.2 Pricing and Billing

This document is the detailed pricing and billing contract for the first Forge paid release. It follows `extra/docs/adr/forge-beta-0.2-monetization-doctrine-v1.md`.

## Billing Shape

- Provider: `Stripe`
- Currency: `USD`
- Billing cadence: monthly only
- Annual billing: not included in the initial beta `0.2` payment release
- AI entitlement: BYOK remains the default; subscriptions do not include platform AI credits

## Plan Matrix

| Plan | Price | Best for | Storage | Active projects | Upload/day | Max file | Upload rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `free` | `$0/month` | trying Forge and keeping a personal identity card | `500 MB` | `3` | `100 MB` | `25 MB` | `30 uploads / 5 min` |
| `pro` | `$20/month` | heavier personal use and small-team workspaces | `50 GB` | `25` | `5 GB` | `500 MB` | `120 uploads / 5 min` |
| `max` | `$60/month` | large personal libraries and high-volume BYOK workflows | `500 GB` | `100` | `50 GB` | `5 GB` | `600 uploads / 5 min` |

## Billing Rules

- The free plan is the ongoing entry path; the initial release does not require a separate free trial.
- Upgrades take effect immediately after Stripe confirms the subscription state.
- Cancellations end at the current billing period boundary.
- `max` may temporarily map to the existing internal `enterprise` quota contract until the public-plan rename migration lands.

## Identity Rules

- The base identity card stays free.
- The first paid plans monetize capacity, not basic identity.
- Premium card cosmetics are intentionally excluded from the initial beta `0.2` payment release.

## Auth Rules

- Email/password remains sufficient for the first paid release.
- Google OAuth may ship later, but it is not required to start Stripe subscriptions if it was deferred from beta `0.1`.

## Explicitly Deferred Monetization Extras

These are monetization ideas, not core access features, and they are deferred until after the first beta `0.2` subscription launch:

- premium card cosmetics
- vanity username changes
- founder bundles
- gifting
