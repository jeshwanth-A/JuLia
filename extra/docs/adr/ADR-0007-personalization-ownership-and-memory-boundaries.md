# ADR-0007: Personalization ownership and memory boundaries

- **Status**: Accepted
- **Date**: 2026-03-14
- **Related plan**: `extra/jplan/user-personalization-polish-plan.md`
- **Related ADR**: `ADR-0006-agent-brain-platform-authority.md`
- **Phase**: User Personalization and Collaboration Polish — Phase 0

---

## Context

JuLia is beginning a personalization and collaboration polish track (Track B)
that runs alongside the main agent-brain platform program.

Phase 0 of that track exists to freeze the ownership model, authority
boundaries, and terminology before any preference memory, UI flows, or adaptive
behavior are implemented. No personalization feature may be built until this ADR
is accepted and the terminology it defines is frozen.

Without this freeze, different phases and different contributors would make
different assumptions about:

- which system component owns durable preference state
- which component may update that state
- what the canonical names for preference categories are
- what is learned silently versus learned only after explicit user confirmation
- how personalization interacts with the safety and permissions layers that
  ADR-0006 already locked

This ADR records those decisions so that Phase 1 and later phases build against
one stable architecture, not against competing assumptions.

---

## Decision

### Personalization authority

JuLia owns durable personalization state.

Agent brains (React, Codex, OpenCode, future) are consumers of
personalization context, not sources of truth for it. A brain may read a
personalization payload on every turn. A brain may propose a preference update
as an output signal. It may not directly mutate the user profile, project
profile, or collaboration policy without routing through JuLia-owned
write services.

This mirrors the platform-authority boundary established in ADR-0006, extended
now to cover preference memory specifically.

### Profile separation

User-level preferences and project-level preferences are separate records.
They are composable at turn time through a defined merge order but are persisted,
versioned, and accessed independently.

Merge precedence, from lowest to highest priority, is:

```
system defaults
  → user profile
    → project profile
      → session overrides (ephemeral, not persisted)
```

Session overrides exist only for the lifetime of a session and must not be
silently promoted to either profile tier without an explicit user action.

### Preference learning boundaries

The following table defines what is remembered automatically versus what
requires explicit user confirmation before it is persisted:

| Signal type | Automatic retention | Requires explicit confirmation |
|---|---|---|
| User types a direct instruction such as "always run tests" | No | Yes — proposed update, user accepts or rejects |
| User corrects the same default three or more consecutive times | No | Yes — proposed update, user accepts or rejects |
| User edits a preference directly in the preferences UI | Yes — this is a direct write, no secondary confirmation needed | — |
| User accepts a proposed preference update in the review UI | Yes | — |
| System observes a single one-off correction | No — logged only, not promoted | — |
| System observes a pattern across multiple sessions | No — triggers a proposal only | Yes |

No preference update ever becomes durable without at least one explicit
user-facing action. Implicit drift, where the system silently hardens a
temporary correction into a permanent preference, is prohibited.

### What personalization changes and what it does not change

Personalization controls the following:

- Tone and explanation depth in agent responses
- Ask-vs-infer thresholds (how many clarifying questions the agent asks)
- Autonomy level (how much the agent acts before confirming with the user)
- Default model or brain for a given context, if configured
- Coding style and verification preferences
- Response pacing and summary frequency

Personalization does not control and must not be used to change:

- Platform authority (ADR-0006)
- Permission gates and capability envelopes
- Safety policy
- Adapter truthfulness rules
- Tool execution authorization

Any attempt to use a preference update to bypass a permission gate or widen a
capability envelope is rejected at the JuLia service layer before it reaches
the personalization write path.

### Brain-agnostic personalization

Personalization is brain-agnostic.

The user profile, project profile, and collaboration policy are injected into
every agent turn regardless of which brain is active. Switching from one brain
to another must not reset or discard personalization state. Any brain that
receives a turn payload must apply the personalization context it contains; it
may not silently discard it.

Brain-specific preferences, such as model selection defaults for a particular
adapter, are stored as typed fields within the user profile under a keyed
namespace rather than locked to one brain.

---

## Frozen terminology

The following terms are canonical for all phases of the personalization track.
Implementations, documentation, and code must use these terms consistently.

| Term | Definition |
|---|---|
| **User profile** | The durable, JuLia-owned record of cross-session, cross-project preferences for a specific user. Stored and versioned at the user tier. |
| **Project profile** | The durable, JuLia-owned record of project-local preference overrides. Stored and versioned at the project tier. Merged over the user profile at turn time. |
| **Collaboration policy** | The computed behavioral rules active for a given turn, derived by merging system defaults, user profile, and project profile. Controls ask-vs-infer, explanation depth, autonomy level, and similar behavioral flags. |
| **Turn injection payload** | The per-turn, read-only personalization snapshot delivered to the active brain on each turn. Contains the merged collaboration policy slice, relevant user profile fields, and relevant project profile fields. Not stored after the turn completes. |
| **Ephemeral session override** | A within-session preference adjustment that is active until the session ends. Not automatically promoted to either profile tier. |
| **Proposed preference update** | A candidate change to the user profile or project profile, surfaced to the user for review before any persistence. |
| **Preference correction** | A user action that contradicts a current default or active preference. Logged and counted. May trigger a proposed preference update after a threshold is reached. |
| **Preference review UI** | The JuLia-owned frontend surface where users inspect, approve, reject, or revert proposed preference updates and learned preferences. |
| **Merge precedence** | The fixed priority ordering (system → user profile → project profile → session override) used to compute the active collaboration policy for any turn. |

---

## Canonical preference categories

The following categories are frozen for Phase 1 schema design. Phase 1 may
add sub-fields within these categories but must not rename or remove them.

### User profile categories

- **autonomy** — How much the agent acts before pausing for user confirmation
- **clarification** — How often the agent asks clarifying questions versus
  inferring and proceeding
- **explanation** — How much the agent explains its reasoning and intermediate
  steps
- **coding_style** — Formatting, idiom, and test coverage preferences for code
  generation and editing
- **validation** — Default verification behavior (run tests, skip tests,
  propose test plan)
- **risk_tolerance** — How cautiously the agent treats destructive or
  irreversible operations
- **brain_defaults** — Preferred brain or model identifiers, keyed by context
  or task type
- **communication** — Response length, formality, and pacing preferences

### Project profile categories

- **project_conventions** — Repository structure, naming rules, and code style
  overrides specific to this project
- **verification_flow** — Project-local default for how changes are verified
  (CI, local test suite, manual)
- **planning_style** — Whether the agent proposes multi-step plans for review
  before acting, auto-executes short tasks, or always asks
- **tool_defaults** — Project-local default configurations for specific tools
  or integrations
- **model_defaults** — Project-local default brain or model selection, merged
  over user brain_defaults

### Collaboration policy outputs

The collaboration policy is computed from the above categories, not stored
directly. It produces behavioral flags such as:

- `ask_before_irreversible` (bool)
- `inline_explanation_depth` (enum: none / brief / full)
- `propose_plan_threshold` (number of steps at which a plan review is offered)
- `auto_run_validation` (bool)
- `max_unsolicited_questions_per_turn` (integer)

---

## Scope of this Phase 0 freeze

This ADR freezes:

- Ownership model: JuLia owns personalization state, brains consume it
- Profile separation: user profile and project profile are distinct records
- Merge precedence order
- Learning boundary rules: what is automatic vs what requires explicit confirmation
- The canonical terminology table
- The canonical preference category list

This ADR does not yet define:

- Concrete JSON schemas for any profile (Phase 1)
- Persistence backend details (Phase 2)
- Collaboration policy engine implementation (Phase 3)
- Frontend surfaces (Phase 4)
- Learning loop implementation (Phase 6)

---

## Consequences

### Positive

- Phase 1 and later phases build against one frozen ownership model and one
  frozen vocabulary.
- No brain can silently become the source of truth for user preferences,
  preserving the brain-agnostic guarantee.
- The learning boundary rules prevent implicit drift and make the system
  auditable and reversible by design.
- Personalization is cleanly separated from permission and safety surfaces,
  preventing scope creep into authority-level decisions.

### Trade-offs

- Some existing implicit prompt-level personalization behavior does not
  yet conform to this model. Those surfaces must be reconciled in Phase 2
  and Phase 3 rather than remaining as permanent exceptions.
- The explicit confirmation requirement for preference learning means the
  system will initially be more conservative than a fully adaptive system.
  Phase 6 may relax thresholds once the review loop is tested and trusted.

### Rejected alternatives

- **Brain-owned preference state**: Rejected. Brain switching would destroy
  personalization state or require complex brain-to-brain migration. JuLia
  ownership is the only architecture consistent with ADR-0006.
- **Fully implicit learning**: Rejected. Silently hardening corrections into
  permanent preferences creates unpredictable behavior and cannot be audited
  or reversed without dedicated tooling. All learning is proposal-gated.
- **Single unified profile**: Rejected. User-level and project-level
  preferences must be separable so that a user's global preferences are not
  polluted by project-specific conventions and vice versa.
- **Prompt-only personalization**: Rejected. Treating prompt wording as the
  only personalization layer is not an architecture. Behavior changes with
  model updates and is not reviewable or exportable by the user.
