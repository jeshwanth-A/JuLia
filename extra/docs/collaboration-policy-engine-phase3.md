# JuLia Phase 3 — Collaboration Policy Engine Reference

- **Status**: Active
- **Date**: 2026-03-14
- **Related ADR**: `extra/docs/adr/ADR-0007-personalization-ownership-and-memory-boundaries.md`
- **Related plan**: `extra/jplan/user-personalization-polish-plan.md` (Phase 3, lines 201-237)
- **Phase 1 schema reference**: `extra/docs/personalization-phase1-schema-reference.md`
- **Engine implementation**: `system/collaboration/policy_engine.py`
- **Service layer**: `dev/backend/services/personalization_service.py`
- **API endpoints**: `dev/backend/routers/preferences.py` (under `/api/preferences/policy/`)
- **Tests**: `dev/tests/test_collaboration_policy_engine.py`, `dev/tests/test_phase3_collaboration_policy.py`

---

## Purpose

Phase 3 makes JuLia's ask-vs-infer behavior explicit.  Instead of relying on
vague prompt wording, every candidate action is evaluated by a
**CollaborationPolicyEngine** that produces a concrete **PolicyDecision** —
one of four classifications:

| Classification     | Meaning |
|--------------------|---------|
| `ask`              | Ask the user a clarifying question before proceeding. |
| `infer`            | Infer a reasonable default and proceed without asking. |
| `present_options`  | Present multiple options or a plan for the user to choose from. |
| `execute`          | Execute the action immediately without asking. |

Decisions are driven by the merged **CollaborationPolicy** (computed from
user profile → project profile → session overrides) and annotated with
provenance so the user can see *why* a decision was made.

---

## Architecture

```
                    ┌──────────────────────────┐
                    │   User / Project Profiles │
                    │   (Phase 1-2 persistence) │
                    └────────────┬─────────────┘
                                 │  merge_personalization_context()
                                 ▼
                    ┌──────────────────────────┐
                    │  CollaborationPolicy      │  (system/contracts.py)
                    │  (per-turn snapshot)       │
                    └────────────┬─────────────┘
                                 │
                                 ▼
  ActionContext ──▶ ┌──────────────────────────┐ ──▶ PolicyDecision
                    │  CollaborationPolicyEngine│       ├─ classification
                    │  (stateless per turn)      │       ├─ reason
                    └──────────────────────────┘       ├─ confidence
                                                        ├─ annotation
                                                        └─ inferred_defaults
```

### Ownership (ADR-0007 rules)

- JuLia owns the policy engine and all personalization state.
- Agent brains consume the `PolicyDecision` and the prompt block.
- Brains never write personalization state directly.
- Corrections require explicit user confirmation before updating profiles.

---

## Core types

### ActionContext

Describes a candidate action for evaluation.

| Field                | Type       | Default      | Description |
|----------------------|------------|-------------|-------------|
| `action_type`        | `str`      | `"tool_exec"` | Coarse category (e.g. `file_delete`, `code_change`, `external_call`). |
| `risk_level`         | `str`      | `"routine"`  | Agent-estimated risk: `routine`, `moderate`, `destructive`, `irreversible`. |
| `is_multi_step`      | `bool`     | `False`      | Whether this action involves more than one step. |
| `estimated_steps`    | `int`      | `1`          | Number of steps if multi-step. |
| `has_ambiguity`      | `bool`     | `False`      | Whether the user's intent is ambiguous. |
| `missing_information`| `list[str]`| `[]`         | Concrete missing facts only the user can provide. |
| `action_description` | `str`      | `""`         | Short human-readable description. |
| `tool_name`          | `str`      | `""`         | Tool that would be executed (if any). |
| `is_external`        | `bool`     | `False`      | Whether the action calls an external network service. |

### PolicyDecision

The engine's output for a single evaluation.

| Field                | Type               | Description |
|----------------------|--------------------|-------------|
| `classification`     | `ActionClassification` | `ask`, `infer`, `present_options`, or `execute`. |
| `reason`             | `str`              | Human-readable explanation of why this classification was chosen. |
| `confidence`         | `float`            | Confidence in the decision (0.0 - 1.0). |
| `source_policy_field`| `str`              | Which CollaborationPolicy field drove the decision. |
| `inferred_defaults`  | `dict`             | Defaults inferred when classification is `infer`. |
| `annotation`         | `ActionAnnotation` | Full annotation with provenance and user-facing text. |

### ActionAnnotation

Runtime annotation that records what was inferred vs confirmed.

| Field             | Type   | Description |
|-------------------|--------|-------------|
| `inferred_fields` | `dict` | Fields the engine inferred rather than confirmed. |
| `confirmed_fields`| `dict` | Fields explicitly confirmed by the user. |
| `source_layers`   | `dict` | Which personalization layer set each policy field (e.g. `user_profile`, `session_override`, `system_default`). |
| `explanation_text` | `str` | Concise explanation string. |

### CorrectionRecord

Captures a user correction for Phase 6 persistence.

| Field                    | Type   | Description |
|--------------------------|--------|-------------|
| `correction_id`          | `str`  | Auto-generated 16-char hex ID. |
| `user_id`                | `str`  | User who made the correction. |
| `timestamp`              | `str`  | ISO 8601 timestamp. |
| `original_classification`| `str`  | What the engine originally decided. |
| `corrected_to`           | `str`  | What the user wanted instead. |
| `action_context`         | `dict` | The original ActionContext (for provenance). |
| `category`               | `str`  | Preference category: `autonomy`, `clarification`, `explanation`, `validation`, `planning`, `general`. |
| `proposed_update`        | `dict` | Proposed preference field update for review. |
| `status`                 | `str`  | `pending` (Phase 6 handles accept/reject). |

---

## Evaluation cascade

The engine evaluates actions in a strict priority order:

1. **Missing information** — If `missing_information` is non-empty and `prefer_infer_over_ask` is false → `ASK`.
2. **Irreversible/destructive action** — If effective risk is `destructive` or `irreversible` and `ask_before_irreversible` is true → `ASK`.
3. **Multi-step above threshold** — If `estimated_steps >= propose_plan_threshold` → `PRESENT_OPTIONS`.
4. **Ambiguous intent** — If `has_ambiguity` is true:
   - If `prefer_infer_over_ask` → `INFER`.
   - If question budget remaining > 0 → `ASK`.
   - Otherwise → `INFER` (budget exhausted).
5. **External action with non-trivial risk** — If `is_external` and risk is `moderate` or worse → `ASK`.
6. **Default** — `EXECUTE`.

### Default risk levels

When the action context specifies `risk_level="routine"`, the engine looks up
a default based on `action_type`:

| action_type            | Default risk |
|------------------------|-------------|
| `file_delete`          | `destructive` |
| `file_overwrite`       | `moderate` |
| `code_change`          | `routine` |
| `external_call`        | `moderate` |
| `tool_exec`            | `routine` |
| `schema_migration`     | `destructive` |
| `test_run`             | `routine` |
| `plan_creation`        | `routine` |
| `install_dependency`   | `moderate` |
| `system_config_change` | `destructive` |
| `network_request`      | `moderate` |

---

## Policy presets

Named shorthand profiles that can be applied as session overrides:

| Preset ID                        | Label                           | Key overrides |
|----------------------------------|---------------------------------|---------------|
| `ask_me_less`                    | Ask me less                     | `prefer_infer_over_ask=True`, `max_unsolicited_questions_per_turn=0` |
| `show_options_before_risky_work` | Show options before risky work  | `ask_before_irreversible=True` |
| `always_run_tests`               | Always run tests                | `auto_run_validation=True` |
| `prefer_speed_over_explanation`  | Prefer speed over explanation   | `inline_explanation_depth="none"`, `response_length="concise"` |
| `detailed_explanations`          | Detailed explanations           | `inline_explanation_depth="full"`, `response_length="verbose"` |
| `cautious`                       | Cautious                        | `ask_before_irreversible=True`, `propose_plan_threshold=2` |

---

## Correction handling rules

When the user overrides an engine decision, a CorrectionRecord is created with:

1. **Category mapping**: The `source_policy_field` of the original decision maps to a preference category (`autonomy`, `clarification`, `explanation`, `validation`, `planning`).

2. **Proposed preference update**: The engine proposes a concrete field change based on the correction pattern:

   | Original → Corrected | Category       | Proposed update |
   |----------------------|----------------|-----------------|
   | `ask` → `execute`    | `autonomy`     | `ask_before_irreversible = False` |
   | `ask` → `infer`      | `clarification`| `prefer_infer_over_ask = True` |
   | `execute` → `ask`    | `autonomy`     | `ask_before_irreversible = True` |
   | `execute` → `ask`    | `clarification`| `prefer_infer_over_ask = False` |
   | `present_options` → `execute` | `planning` | `propose_plan_threshold += 2` (capped at 10) |

3. **Persistence is deferred**: CorrectionRecords are created by the engine but persisted and reviewed (accept/reject) by the PersonalizationService in Phase 6.

4. **Explicit confirmation required**: Per ADR-0007, corrections are never auto-applied. They always go through the user review flow.

---

## API endpoints

All endpoints are under `/api/preferences/policy/`.

### POST `/api/preferences/policy/evaluate`

Evaluate a candidate action against the active collaboration policy.

**Request body:**
```json
{
  "project_id": "my-project",
  "action_context": {
    "action_type": "file_delete",
    "risk_level": "destructive",
    "action_description": "Delete config.yml"
  },
  "session_overrides": {}
}
```

**Response:**
```json
{
  "classification": "ask",
  "reason": "Action is destructive and policy requires confirmation.",
  "confidence": 0.95,
  "source_policy_field": "ask_before_irreversible",
  "inferred_defaults": {},
  "annotation": {
    "inferred_fields": {"effective_risk_level": "destructive"},
    "confirmed_fields": {},
    "source_layers": {"ask_before_irreversible": "user_profile"},
    "explanation_text": ""
  },
  "action_context": {"action_type": "file_delete", "risk_level": "destructive"}
}
```

### GET `/api/preferences/policy/presets`

List all available policy presets.

### GET `/api/preferences/policy/presets/{preset_id}`

Get a single preset by ID.

### POST `/api/preferences/policy/presets/{preset_id}/apply`

Apply a preset as session overrides and preview the effective policy.

### POST `/api/preferences/policy/corrections`

Record a user correction of a policy decision.

### POST `/api/preferences/policy/prompt-block`

Build and return the collaboration policy prompt block for agent injection.

---

## Prompt block injection

The engine generates a `COLLABORATION_POLICY_BLOCK` text block that agents
inject into the system prompt.  This block encodes the user's preferences in
natural language so the LLM respects them:

```
COLLABORATION_POLICY_BLOCK (collaboration_policy_v1):
Respect the user's active collaboration preferences for this turn:

- Before performing any irreversible or destructive action, ask the user for confirmation.
- If an action involves 3+ steps, propose a plan for review before executing.
- When intent is ambiguous, you may ask up to 2 clarifying question(s) per turn.
- Include a brief one-sentence summary of your reasoning for each action.
- When you infer a default or make an assumption, briefly note what you assumed.
- After code changes, propose a test plan but do NOT automatically run tests.
```

The block content changes based on the active CollaborationPolicy, which
varies per turn as profiles and session overrides are merged.

---

## Agent integration

The `AgentManager` (in `agents/runtime/agent_manager.py`) provides two methods:

- `create_policy_engine(payload)` — Creates a turn-scoped engine from a `TurnInjectionPayload`.
- `get_collaboration_prompt_block(payload)` — Generates the prompt block text.

These are called during the `respond()` flow after personalization injection.

---

## Exit criteria verification

| Criterion | Status |
|-----------|--------|
| Ask-vs-infer policy is represented as code/data, not only prompt wording | Complete — `CollaborationPolicyEngine.evaluate()` produces structured `PolicyDecision` objects |
| Runtime can explain why it asked, inferred, or acted | Complete — `PolicyDecision.reason`, `ActionAnnotation.format_for_user()`, and `source_layers` provenance |
| Correction handling rules are documented and testable | Complete — `record_correction()` method, `CorrectionRecord` type, and this document |
