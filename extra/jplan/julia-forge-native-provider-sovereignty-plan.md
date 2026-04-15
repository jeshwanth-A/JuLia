# JuLia Forge-Native Provider Sovereignty Plan

## Goal

Make Forge the only owner of provider credentials, provider connection state, provider validation, and provider-backed model availability.

After this plan is complete:

- a user connects `OpenAI` and `NVIDIA` through Forge-owned backend APIs
- Forge, not the embedded engine, is the source of truth for provider state
- `disconnect` keeps saved credentials but marks the provider inactive
- `delete` removes saved credentials entirely
- providers do not appear in the connected status list until they are actually connected or saved-and-disconnected
- the Forge backend agent reads Forge-owned provider settings only and stops reading OpenCode auth state
- local provider setup works from `API + web` without depending on engine provider routes

## Plain-language model

Forge is the owner.

The embedded engine is an implementation detail.

Forge should decide:

- which providers exist in the user-facing product
- which credentials are saved
- which providers are connected versus disconnected
- which models are available for Forge chat
- what the UI shows as final truth

The embedded engine may still decide:

- how internal runtime features work while they still exist
- how sessions or transport behave until a separate migration removes those paths

This means provider truth must belong to Forge even if some internal workspace plumbing still uses the embedded engine for other reasons.

## Current truth

What already exists:

- Forge already has backend-owned provider settings under `plugin.providers.*`
- Forge settings schema already defines `openai`, `nvidia_nim`, `netmind_nim`, and `anthropic`
- the Forge backend agent already reads `plugin.providers.openai.api_key` and `plugin.providers.nvidia_nim.api_key`
- the Forge backend chat path already exists over `/api/agent/*` and `/ws/agent`
- the backend already understands provider-scoped model tokens such as `openai/gpt-5`

What is still broken:

- the frontend provider UI still calls embedded engine routes under `:4096`
- the embedded engine still stores credentials in `user/profiles/local/state/opencode/auth.json`
- the backend agent still falls back to that OpenCode auth file as a compatibility path
- provider state is split across Forge settings and engine auth state
- the UI can show default providers as if they are meaningful status entries before the user actually connects them
- the connect flow can show success while the real state remains stale or contradictory
- `disconnect` versus `delete` semantics are not owned clearly by Forge
- local-dev behavior is confusing because provider management still depends on engine behavior even though Forge already has its own provider settings model

## Scope

### In scope

- Forge-owned provider storage, provider connection state, provider validation, and provider status APIs
- Forge UI for provider connect, disconnect, reconnect, delete, and validation
- Forge-owned model availability for the supported first-party providers in this pass
- removing backend and frontend dependence on OpenCode auth state for provider truth
- clarifying local-dev runtime requirements for provider setup

### Out of scope

- deleting `dev/engine` in this pass
- rewriting all remaining workspace session, transcript, file-search, and SSE plumbing off the embedded engine in this pass
- expanding Forge provider support to every provider currently known by the engine
- changing compatibility environment variable names such as `NEXT_PUBLIC_OPENCODE_URL` or `JULIA_AUTOSTART_OPENCODE` in this pass

## Success condition

Forge provider management works end to end without using engine provider routes or `opencode/auth.json`, and the user-facing behavior is simple:

- never connected: provider appears only in the connect selector
- connected: provider appears in the status list with `Disconnect` and `Delete`
- disconnected with saved credentials: provider appears in the status list with `Connect` and `Delete`
- deleted: provider disappears from the status list and returns to the plain connect selector

In local development:

- provider setup works with the Forge API and web app alone
- the embedded engine may still be auto-started or used for non-provider workspace internals until a later migration
- provider connect state no longer depends on embedded engine provider code

## Execution order

- `Phase 0` through `Phase 5` are strictly serial.
- `Phase 6` and `Phase 7` may run in parallel, but only after `Phase 5` exit criteria are met.
- any full embedded-engine retirement work starts only after this plan is complete and stable.

## Phase 0 - Truthful Boundary Freeze

### Outcome

Freeze the ownership rule so the repo stops mixing Forge-owned provider settings with engine-owned provider state.

### Work

- freeze the product rule: Forge owns provider truth
- freeze the compatibility rule: `dev/engine` may remain for internal runtime plumbing during this pass, but not for provider truth
- freeze the supported first-party provider set for this pass:
  - `openai`
  - `nvidia_nim`
- freeze the user-facing state model:
  - `never_connected`
  - `connected`
  - `saved_disconnected`
  - `deleted`
- freeze the semantic rule:
  - `disconnect` preserves secrets and marks the provider inactive
  - `delete` removes secrets and connection state
- inventory every place that currently reads or writes engine provider state

### Main files

- `extra/jplan/julia-forge-native-provider-sovereignty-plan.md`
- `README.md`
- `dev/frontend/src/components/workspace/SettingsTab.tsx`
- `dev/frontend/src/components/workspace/chat/ProviderSetupDialog.tsx`
- `dev/frontend/src/hooks/OpenCodeProvider.tsx`
- `agents/implementations/react/runtime_agent.py`

### Exit criteria

- the ownership rule is frozen
- the provider state model is frozen
- the `disconnect` versus `delete` behavior is frozen
- the repo has one explicit migration target instead of mixed assumptions

## Phase 1 - Freeze the Forge Provider Contract

### Outcome

Define one backend contract for provider listing, status, connect, disconnect, reconnect, delete, validation, and model availability.

### Work

- define a Forge-native provider record shape with at least:
  - `id`
  - `label`
  - `supported`
  - `has_saved_credentials`
  - `connection_state`
  - `manageable`
  - `last_validated_at`
  - `last_error`
  - `available_models`
- define one backend action surface:
  - `list providers`
  - `connect provider`
  - `reconnect provider`
  - `disconnect provider`
  - `delete provider credentials`
  - `validate provider`
  - `list forge-supported models`
- define the storage split between:
  - secrets
  - connection state
  - validation metadata
- define how Forge provider IDs map to model tokens
  - `openai/gpt-5`
  - `nvidia/<model-id>` or `nvidia_nim/<model-id>` after one normalized rule is chosen
- define that the status list shows only `connected` or `saved_disconnected` entries
- define that plain supported providers with no saved state appear only in the connect form

### Main files

- new backend contract types under `dev/backend/services/` or `dev/backend/routers/`
- `dev/backend/services/contracts.py`
- `dev/frontend/src/lib/api.ts`
- shared frontend provider/status types

### Exit criteria

- one stable Forge provider contract exists
- backend and frontend can share the same provider state vocabulary
- model-token normalization rules are frozen before implementation

## Phase 2 - Build the Forge Provider Control Plane

### Outcome

Forge backend becomes the only control plane for provider CRUD and validation.

### Work

- add a Forge `ProviderService` that reads and writes Forge-owned provider state
- store provider secrets through Forge-owned settings paths
- store provider connection state separately so `disconnect` does not delete secrets
- store validation metadata separately from secrets
- add backend routes such as:
  - `GET /api/runtime/providers`
  - `POST /api/runtime/providers/{provider_id}/connect`
  - `POST /api/runtime/providers/{provider_id}/reconnect`
  - `POST /api/runtime/providers/{provider_id}/disconnect`
  - `DELETE /api/runtime/providers/{provider_id}`
  - `POST /api/runtime/providers/{provider_id}/validate`
  - `GET /api/runtime/provider-models`
- validate OpenAI and NVIDIA credentials directly from the Forge backend
- ensure errors are returned as Forge-native provider errors rather than raw engine/OpenCode errors

### Main files

- new `dev/backend/services/provider_service.py`
- new `dev/backend/routers/providers.py`
- `dev/backend/services/settings_service.py`
- `system/settings/settings_registry.py`
- `system/settings/settings_registry_transform.py`
- persistence support under `dev/backend/services/`

### Exit criteria

- Forge backend can fully manage provider state without engine provider APIs
- `disconnect` and `delete` are distinct backend-owned operations
- validation runs through backend-owned code
- backend responses are sufficient for the frontend to render the full provider UX

## Phase 3 - Make the Forge Agent Read Forge Provider Truth Only

### Outcome

The backend agent stops reading OpenCode auth state and uses Forge-owned provider settings only.

### Work

- remove `_read_opencode_auth_key(...)` fallback reads from `runtime_agent.py`
- make provider discovery use only:
  - Forge settings
  - approved env vars, if still allowed
  - explicit provider state from the new backend service
- make active-provider resolution respect Forge connection state rather than engine auth presence
- ensure provider-scoped model tokens resolve correctly for Forge-supported providers
- ensure backend errors clearly distinguish:
  - missing credentials
  - disconnected provider
  - validation failure
  - quota or rate limit

### Main files

- `agents/implementations/react/runtime_agent.py`
- `dev/backend/runtime.py`
- `system/kernel/turn_orchestrator.py`
- any shared backend provider-resolution helpers introduced in Phase 2

### Exit criteria

- backend agent no longer reads `user/profiles/local/state/opencode/auth.json`
- provider routing uses Forge-owned state only
- OpenAI and NVIDIA model calls work through Forge-owned provider settings

## Phase 4 - Move the Frontend Provider UI to Forge APIs

### Outcome

The user-facing provider settings and provider setup dialog stop depending on the embedded engine for provider truth.

### Work

- add a Forge-native frontend provider hook, replacing provider CRUD calls currently routed through `OpenCodeProvider`
- update `SettingsTab` to use Forge provider APIs for:
  - load status
  - connect
  - reconnect
  - disconnect
  - delete
  - validation refresh
- update `ProviderSetupDialog` to use the same Forge provider source of truth
- ensure the connect selector shows supported Forge providers even when not yet connected
- ensure the status list shows only:
  - connected providers
  - saved disconnected providers
- remove fake default status rows for providers that were never connected
- make connect success conditional on the refreshed backend state, not just a toast path

### Main files

- `dev/frontend/src/components/workspace/SettingsTab.tsx`
- `dev/frontend/src/components/workspace/chat/ProviderSetupDialog.tsx`
- `dev/frontend/src/components/workspace/settings/SettingsPanels.tsx`
- new `dev/frontend/src/hooks/useForgeProviders.ts` or equivalent
- `dev/frontend/src/lib/api.ts`
- `dev/frontend/src/lib/juliaRuntime.ts`

### Exit criteria

- the provider UI no longer calls engine `/provider` or `/auth` routes
- the settings page and chat setup dialog show the same provider truth
- success toasts match actual backend state after refresh
- never-connected providers are no longer shown as fake status entries

## Phase 5 - Move Model Availability and Setup Gating to Forge

### Outcome

Forge decides when provider setup is needed and which models are available, instead of deriving that from engine provider catalogs.

### Work

- add a Forge-owned model catalog endpoint for the supported first-party providers
- normalize model tokens used by:
  - settings
  - query bar
  - task routing headings
  - agent context
- make `needsProviderSetup` derive from Forge provider status and Forge model availability
- make model dropdowns and warnings read from Forge catalog data instead of engine provider directory state
- keep engine-backed session plumbing separate from provider availability logic during this pass

### Main files

- `dev/backend/services/provider_service.py`
- new backend model catalog support under `dev/backend/services/`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/QueryBar.tsx`
- `dev/frontend/src/hooks/OpenCodeProvider.tsx` or successor hooks after migration
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`

### Exit criteria

- provider setup gating no longer depends on engine provider catalogs
- model selection for OpenAI and NVIDIA is Forge-owned
- provider availability and model availability use the same source of truth

## Phase 6 - Contract the Engine Compatibility Surface

### Outcome

The embedded engine is no longer part of provider setup or provider state, even if it still exists for other workspace internals.

### Work

- remove frontend dependence on engine provider endpoints
- remove backend dependence on OpenCode auth compatibility fallback
- mark engine provider routes as deprecated internal compatibility paths or stop exposing them where safe
- update backend startup and local-dev docs so they explain:
  - provider setup does not require engine provider APIs anymore
  - engine auto-start is only for remaining workspace internals still using it
- ensure API startup does not imply that provider ownership still belongs to the engine

### Main files

- `dev/engine/src/server/routes/provider.ts`
- `dev/backend/services/opencode_engine_service.py`
- `README.md`
- `extra/docs/runbooks.md`
- `extra/docs/` runtime/provider docs

### Exit criteria

- provider setup works without engine provider routes
- local-dev guidance is truthful and clear
- engine responsibility is narrower and explicitly internal

## Phase 7 - Hardening, Regression Coverage, and Rollout Docs

### Outcome

Lock the provider architecture so the UX stops drifting back into split ownership.

### Work

- add backend tests for:
  - connect
  - reconnect
  - disconnect
  - delete
  - validation failure
  - saved-disconnected reconnect behavior
- add frontend tests for:
  - no default providers in the status list before connect
  - connected providers show `Disconnect` and `Delete`
  - disconnected saved providers show `Connect` and `Delete`
  - connect success updates the rendered state, not just a toast
  - duplicate model/provider rows do not appear
- add docs for local development with two truthful modes:
  - `API + web only` for provider setup and Forge-native chat/provider flows after migration
  - `API + web + engine` only when debugging remaining engine-backed workspace internals
- document the rule that Forge owns provider truth and the engine does not

### Main files

- `dev/tests/`
- `dev/frontend/src/components/workspace/*.test.tsx`
- `dev/frontend/src/lib/juliaRuntime.test.ts`
- `README.md`
- `extra/docs/runbooks.md`

### Exit criteria

- regression coverage protects the state model and UI semantics
- local-dev instructions match the real architecture
- provider ownership no longer depends on institutional memory or stale compatibility hacks

## Parallelization rules for this plan

- `Phase 0` through `Phase 5` stay serial because they freeze ownership, contracts, storage shape, backend behavior, and frontend state semantics.
- `Phase 6` and `Phase 7` are the first safe parallel lanes because they contract compatibility surfaces and harden the new behavior after the main migration is complete.
- any larger embedded-engine retirement effort waits until this plan is complete and stable.

## Definition of done

- Forge backend is the only source of truth for provider credentials and connection state
- the provider UI no longer reads engine provider state
- the backend agent no longer reads `opencode/auth.json`
- `disconnect` preserves saved credentials
- `delete` removes saved credentials
- never-connected providers do not appear in the status list
- connected and saved-disconnected providers render correctly in both settings and chat setup
- OpenAI and NVIDIA model availability is derived from Forge-owned state
- local development provider setup works from the Forge stack without depending on engine provider routes
- any remaining embedded-engine usage is clearly internal and documented truthfully

## Important rule

Forge should own provider truth.

The embedded engine may remain as an internal transport or runtime surface until a later migration removes it.

But it must not decide what provider credentials exist, which providers are connected, which providers the user sees, or what Forge presents as final state.
