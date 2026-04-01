# JuLia Phase 2 Personalization Runtime Reference

- **Status**: Implemented
- **Date**: 2026-03-14
- **Related plan**: `extra/jplan/user-personalization-polish-plan.md`
- **Phase**: Phase 2 — Backend Personalization Store and Runtime Injection

## What Phase 2 adds

- Durable JuLia-owned persistence surfaces for `UserProfile` and `ProjectProfile`
- A concrete `PersonalizationService` implementation behind `PersonalizationServicePort`
- API routes for reading, updating, resetting, and previewing personalization state
- Turn-time merge and injection through `AgentManager` before each agent turn
- Matching payload delivery to embedded brains and external connector-backed brains

## Backend surfaces

### Services

- `dev/backend/services/personalization_service.py`
- `dev/backend/services/persistence_service.py`
- `dev/backend/services/container.py`

### Routes

- `GET /api/preferences/user`
- `PATCH /api/preferences/user`
- `POST /api/preferences/user/reset`
- `GET /api/preferences/projects/{project_id}`
- `PATCH /api/preferences/projects/{project_id}`
- `POST /api/preferences/projects/{project_id}/reset`
- `POST /api/preferences/turn-payload`

### Runtime injection path

1. Backend query entrypoints attach `user_id`, `project_id`, `context_type`, `session_id`, and `session_overrides` to the turn context.
2. `AgentManager.respond()` calls the bound personalization resolver before dispatching to the active adapter.
3. The resulting `TurnInjectionPayload` is written into `context.personalization`.
4. Embedded adapters read that payload directly.
5. External adapters forward the same payload inside the serialized turn context they send to remote brains.

## Filtering rules

- Browser-facing user profile responses mask `brain_defaults.adapter_overrides`
- Turn injection payloads only expose frontend-safe profile slices plus the merged collaboration policy

## Current persistence notes

- The implementation uses the existing backend persistence adapter pattern
- In local fallback mode, personalization data follows the same in-process memory fallback as the rest of the backend persistence service
- In Supabase mode, dedicated personalization profile tables are used
