# JuLia Phase 1 Personalization — Canonical Schema Reference

- **Status**: Frozen (Phase 1 complete)
- **Date**: 2026-03-14
- **Related ADR**: `extra/docs/adr/ADR-0007-personalization-ownership-and-memory-boundaries.md`
- **Related plan**: `extra/jplan/user-personalization-polish-plan.md`
- **Implementation**: `system/contracts.py` (dataclasses + `merge_personalization_context`)
- **Service boundary**: `dev/backend/services/contracts.py` (`PersonalizationServicePort`)

---

## Purpose

This document is the single stable reference for every preference field, its
schema version, allowed values, default, which tier owns it, and which later
tier may override it.

Implementation code in `system/contracts.py` is the source of truth.  This
document is a human-readable companion that must stay in sync with the code.

---

## Versioning strategy

Every top-level record carries a `schema_version` field.  The current versions are:

| Record | `schema_version` |
|--------|-----------------|
| `UserProfile` | `user_profile_v1` |
| `ProjectProfile` | `project_profile_v1` |
| `CollaborationPolicy` | `collaboration_policy_v1` |
| `TurnInjectionPayload` | `turn_injection_payload_v1` |

When a field is added to any record, increment the patch component of the
plan version but keep the schema version token unchanged until a
breaking-field-removal or field-rename occurs.  Field additions are
backwards-compatible (old readers ignore unknown keys).

Migration rule: if a stored profile has no `schema_version` it must be treated
as `v1` to allow zero-downtime upgrades from pre-Phase-1 stored data.

---

## Merge precedence

```
system defaults
  → user profile
    → project profile
      → ephemeral session overrides  (never persisted)
```

The `merge_personalization_context()` function in `system/contracts.py`
implements this order and records which layer contributed each field in the
`merge_provenance` dict of the returned `TurnInjectionPayload`.

---

## Field safety classification

| Classification | Meaning |
|---|---|
| **frontend-safe** | May appear in the `user_profile_slice` / `project_profile_slice` fields of `TurnInjectionPayload` and may be sent to the browser. |
| **backend-only** | Must never be echoed raw to the browser.  Currently no Phase 1 fields are backend-only, but the classification exists for future fields (e.g. API keys stored in `adapter_overrides`). |

All fields in the current schemas are **frontend-safe** except for the nested
`adapter_overrides` dict inside `BrainDefaultPreferences`, which is
**backend-only** because it may in future contain secret-bearing adapter
configuration.

---

## User profile — `user_profile_v1`

Owner: JuLia platform (users write via `PersonalizationServicePort.update_user_profile`).

### `autonomy` — `AutonomyPreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `level` | str | `"medium"` | `"low"` / `"medium"` / `"high"` |
| `ask_before_irreversible` | bool | `true` | — |
| `propose_plan_for_multi_step` | bool | `true` | — |

**Semantic mapping:**
- `low` → agent asks before almost every action
- `medium` → agent asks before irreversible or expensive actions
- `high` → agent mostly autonomous; only pauses at hard destructive boundaries

---

### `clarification` — `ClarificationPreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `frequency` | str | `"medium"` | `"low"` / `"medium"` / `"high"` |
| `max_unsolicited_questions_per_turn` | int | `2` | 0 – 10 |
| `prefer_infer_over_ask` | bool | `false` | — |

---

### `explanation` — `ExplanationPreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `depth` | str | `"brief"` | `"none"` / `"brief"` / `"full"` |
| `show_inferred_defaults` | bool | `true` | — |
| `show_tool_usage` | bool | `false` | — |

---

### `coding_style` — `CodingStylePreferences`

| Field | Type | Default | Notes |
|---|---|---|---|
| `style_guide` | str | `"project-local"` | e.g. `"pep8"`, `"google"`, `"black"` |
| `naming_convention` | str | `"snake_case"` | e.g. `"camelCase"`, `"PascalCase"` |
| `prefer_type_hints` | bool | `true` | — |
| `prefer_docstrings` | bool | `true` | — |
| `max_function_length_lines` | int? | `null` | null = no limit |
| `extra_notes` | str | `""` | Free-form; injected verbatim into coding context |

---

### `validation` — `ValidationPreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `mode` | str | `"propose"` | `"auto"` / `"propose"` / `"skip"` |
| `auto_run_on_save` | bool | `false` | — |
| `require_passing_tests_before_commit` | bool | `false` | — |
| `preferred_test_command` | str | `""` | e.g. `"pytest"`, `"npm test"` |

---

### `risk_tolerance` — `RiskTolerancePreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `level` | str | `"low"` | `"low"` / `"medium"` / `"high"` |
| `confirm_file_deletions` | bool | `true` | — |
| `confirm_schema_migrations` | bool | `true` | — |
| `confirm_external_api_calls` | bool | `true` | — |

---

### `brain_defaults` — `BrainDefaultPreferences`

| Field | Type | Default | Notes |
|---|---|---|---|
| `context_defaults` | `Dict[str, str]` | `{}` | `context_type → adapter_or_model_id` |
| `adapter_overrides` | `Dict[str, Dict]` | `{}` | `adapter_id → config` — **backend-only** |

`context_defaults` example:
```json
{
  "coding": "react",
  "writing": "gemini-flash",
  "analysis": "opencode"
}
```

---

### `communication` — `CommunicationPreferences`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `response_length` | str | `"balanced"` | `"concise"` / `"balanced"` / `"verbose"` |
| `tone` | str | `"professional"` | `"formal"` / `"professional"` / `"casual"` |
| `summarize_long_responses` | bool | `true` | — |
| `tldr_on_long_responses` | bool | `false` | — |
| `language` | str | `"en"` | BCP-47 tag |

---

## Project profile — `project_profile_v1`

Owner: JuLia platform (users write via `PersonalizationServicePort.update_project_profile`).
Merged over user profile.  Project-level values take precedence.

### `project_conventions` — `ProjectConventions`

| Field | Type | Default | Notes |
|---|---|---|---|
| `directory_layout` | str | `""` | e.g. `"src-layout"`, `"flat"` |
| `file_naming` | str | `""` | e.g. `"snake_case"`, `"kebab-case"` |
| `description` | str | `""` | Free-form; injected into coding context |
| `lint_rules` | `Dict[str, Any]` | `{}` | Key-value linter settings |

---

### `verification_flow` — `ProjectVerificationFlow`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `primary_method` | str | `"local"` | `"ci"` / `"local"` / `"manual"` / `"none"` |
| `ci_command` | str | `""` | e.g. `"gh workflow run tests"` |
| `local_test_command` | str | `""` | e.g. `"pytest"` |
| `require_green_before_merge` | bool | `false` | — |

---

### `planning_style` — `ProjectPlanningStyle`

| Field | Type | Default | Allowed values |
|---|---|---|---|
| `mode` | str | `"auto"` | `"auto"` / `"always"` / `"never"` |
| `propose_plan_threshold` | int | `3` | Number of steps — overrides user autonomy threshold |
| `include_rollback_note` | bool | `true` | — |

---

### `tool_defaults`

```
Dict[tool_id, Dict[str, Any]]
```

Project-local default configuration dicts for specific tools.  The schema of
each nested dict is tool-defined and validated by the tool service.

---

### `model_defaults`

```
Dict[context_type, adapter_or_model_id]
```

Project-local brain/model defaults.  These override `brain_defaults.context_defaults`
from the user profile at merge time.

---

## Collaboration policy — `collaboration_policy_v1`

Computed at turn time.  Never stored directly.

| Field | Type | Source |
|---|---|---|
| `ask_before_irreversible` | bool | `autonomy.ask_before_irreversible` |
| `propose_plan_threshold` | int | `autonomy` / `planning_style.propose_plan_threshold` |
| `max_unsolicited_questions_per_turn` | int | `clarification.max_unsolicited_questions_per_turn` |
| `prefer_infer_over_ask` | bool | `clarification.prefer_infer_over_ask` |
| `inline_explanation_depth` | str | `explanation.depth` |
| `show_inferred_defaults` | bool | `explanation.show_inferred_defaults` |
| `show_tool_usage` | bool | `explanation.show_tool_usage` |
| `auto_run_validation` | bool | `validation.mode == "auto"` OR `verification_flow.primary_method in {"ci","local"}` |
| `response_length` | str | `communication.response_length` |
| `tone` | str | `communication.tone` |
| `summarize_long_responses` | bool | `communication.summarize_long_responses` |
| `language` | str | `communication.language` |
| `active_brain_id` | str? | Resolved from `brain_defaults` / `model_defaults` / session override |

---

## Turn injection payload — `turn_injection_payload_v1`

Ephemeral.  Created at turn time, discarded after turn completes.
Must never be stored as a durable record.

```json
{
  "schema": "turn_injection_payload_v1",
  "schema_version": "turn_injection_payload_v1",
  "turn_id": "...",
  "session_id": "...",
  "user_id": "...",
  "project_id": "...",
  "collaboration_policy": { /* CollaborationPolicy fields */ },
  "user_profile_slice": {
    "autonomy_level": "medium",
    "clarification_frequency": "medium",
    "explanation_depth": "brief",
    "response_length": "balanced",
    "tone": "professional",
    "language": "en",
    "validation_mode": "propose",
    "risk_tolerance_level": "low"
  },
  "project_profile_slice": {
    "planning_mode": "auto",
    "propose_plan_threshold": 3,
    "verification_method": "local",
    "model_defaults": {}
  },
  "ephemeral_session_hints": {},
  "merge_provenance": {
    "ask_before_irreversible": "user_profile",
    "inline_explanation_depth": "system_default",
    "active_brain_id": "project_profile"
  },
  "created_at": "2026-03-14T10:00:00+00:00"
}
```

`merge_provenance` maps each collaboration policy field name to the layer that
provided its value (`"system_default"` / `"user_profile"` / `"project_profile"` /
`"session_override"`).  This is surfaced to the frontend in Phase 4/5 to show
users where each active setting came from.

---

## PersonalizationServicePort — service boundary

`dev/backend/services/contracts.py :: PersonalizationServicePort`

| Method | Caller | Description |
|---|---|---|
| `get_user_profile(user_id)` | Backend router | Load stored profile or return defaults |
| `update_user_profile(user_id, changes, audit_actor)` | Backend router | Partial-update and persist |
| `reset_user_profile(user_id)` | Backend router | Wipe to system defaults |
| `get_project_profile(user_id, project_id)` | Backend router | Load project profile or defaults |
| `update_project_profile(...)` | Backend router | Partial-update project profile |
| `reset_project_profile(...)` | Backend router | Wipe project profile to defaults |
| `get_turn_injection_payload(...)` | Agent turn orchestrator | Merge and return ephemeral payload |
| `list_proposed_updates(user_id)` | Backend router (Phase 6) | List pending proposals |
| `accept_proposed_update(...)` | Backend router (Phase 6) | Promote proposal to profile |
| `reject_proposed_update(...)` | Backend router (Phase 6) | Discard proposal |
| `revert_preference(...)` | Backend router (Phase 6) | Revert category to system defaults |

Brains call `get_turn_injection_payload()` at turn time.
Brains **must not** call any write methods; those routes require JuLia service-layer authorisation gating them at the HTTP layer.

---

## What comes next (Phase 2)

Phase 2 implementation reference now lives in:

- `extra/docs/personalization-phase2-runtime-reference.md`

That document covers:

- the concrete `PersonalizationService` implementation
- backend routes for user/project preferences and turn payload preview
- manager-level runtime injection into embedded and external brains
