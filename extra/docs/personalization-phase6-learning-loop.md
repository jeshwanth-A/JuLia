# JuLia Phase 6 Preference Learning Loop

- Related plan: `extra/jplan/user-personalization-polish-plan.md`
- Phase: `Phase 6 - Adaptive Preference Learning and Review Loop`

## What Phase 6 adds

Phase 6 turns policy corrections into an explicit, reversible JuLia-owned loop:

1. A user correction is captured through `POST /api/preferences/policy/corrections`.
2. The correction is persisted as a learning record and logged as an event.
3. JuLia counts matching corrections for the same target preference.
4. A durable proposal is created only after the confidence gate is met.
5. The user reviews the proposal and explicitly accepts or rejects it.
6. Accepted learned updates can be reverted from the learning event log.

## Guardrails

- Single corrections are logged only. They do not become durable preferences.
- Proposal threshold: `3` matching corrections.
- Minimum proposal confidence: `0.75`.
- Session-scoped behavior remains separate from durable profile writes.
- Accepted learned updates are logged with revert metadata so they can be undone.

## Backend surfaces

Implemented in:

- `dev/backend/services/personalization_service.py`
- `dev/backend/services/persistence_service.py`
- `dev/backend/routers/preferences.py`

New review-loop endpoints:

- `GET /api/preferences/learning/proposals`
- `POST /api/preferences/learning/proposals/{proposal_id}/accept`
- `POST /api/preferences/learning/proposals/{proposal_id}/reject`
- `GET /api/preferences/learning/events`
- `POST /api/preferences/learning/events/{event_id}/revert`
- `POST /api/preferences/learning/revert`

## Persistence

Phase 6 adds JuLia-owned persistence for:

- correction records
- pending learning proposals
- learning event log entries

Local fallback buckets were added in `PersistenceService`, with parallel Supabase table support for:

- `personalization_corrections`
- `personalization_proposals`
- `personalization_learning_events`

## Frontend

The personalization settings page now exposes:

- pending learned preference proposals
- confidence and evidence counts
- explicit accept / reject controls
- recent learning history
- revert actions for accepted learned updates

Frontend files:

- `dev/frontend/src/app/settings/personalization/page.tsx`
- `dev/frontend/src/hooks/usePreferenceLearning.ts`
- `dev/frontend/src/lib/api.ts`

## Verification

Focused backend coverage lives in:

- `dev/tests/test_phase6_personalization_learning.py`
- `dev/tests/test_phase3_collaboration_policy.py`
- `dev/tests/test_collaboration_policy_engine.py`
