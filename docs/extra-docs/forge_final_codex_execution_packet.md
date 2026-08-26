# GPT-5.5 xhigh Codex Execution Packet — Forge Final Dev Build

Use this packet with GPT-5.5 xhigh Codex when executing Codex-owned phases from `extra/docs/theplan.md`.

This packet reflects the Phase 30 stale-truth cleanup. Older drafts that mention `Super Agent`, a public `Advanced Multi Agent`, `Next Actions` as the visible continuation label, or a Phase 28 final gate are superseded by this file, `extra/docs/theplan.md`, `extra/docs/codeguideforplan.md`, `extra/docs/forge-final-dev-doctrine.md`, and `GLANCE.md`.

## Mission

Build and verify the final dev version of Forge as a governed creation runtime:

```text
capture -> create -> cultivate -> verify -> persist -> continue
```

Do not build placeholders and call them progress. Do not preserve stale public semantics for convenience. Keep migration code narrow and only where old persisted values would otherwise crash.

## Final Product Doctrine

Forge has exactly three public agent structures:

```text
Single Agent
Multi Agent
Super Multi Agent
```

There is no public `Advanced Multi Agent`. There is no public `Super Agent` rename. `advanced_multi_agent` may appear only as legacy migration/removal evidence and must normalize to a final value.

Forge has four independent runtime axes:

```text
Agent Structure        -> Single Agent | Multi Agent | Super Multi Agent
Permitted Capabilities -> Use Existing Tools | Create Tools | Use Store
Run Policy             -> Reply once | Continue to checkpoint | Continue until blocked | Continue until objective complete | Nonstop
Decision Policy        -> Forge Chooses | I Choose
```

Response controls are always part of Forge. The UI should not expose a visible `IRB`, `Show IRB`, `Response Bar`, or `Simple mode` toggle. Internal `forge_irb_v2` names may remain where renaming would add churn, but user-facing copy should describe response controls, resources, proof, and options.

Primary response resources are:

```text
Files
Programs
Tools
Options
```

Action truth states are:

```text
planned
attempted
changed
verified
failed
blocked
next
```

## Trusted Local Dev Execution

The final dev build supports a trusted local execution profile for real tool/program/dynamic-handler verification:

```text
JULIA_TRUSTED_DEV_EXECUTION=1
JULIA_DISABLE_TRUSTED_DEV_EXECUTION=1
```

The legacy `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1` path remains compatibility-only. The trusted profile is local/dev behavior, not a silent production policy. Execution must remain governed, visible, stoppable, and recorded in action truth.

## Phase Rules

1. Execute only the requested phase.
2. Read `GLANCE.md`, `extra/docs/theplan.md`, and `extra/docs/codeguideforplan.md` first.
3. Inspect relevant source before editing.
4. Keep changes phase-scoped and do not normalize unrelated dirty-tree work.
5. Use Browser Use first for browser proof when browser behavior changes; use Playwright fallback if Browser Use is unavailable.
6. Write the phase report before stopping.
7. Include exact commands run, files changed, proof, and remaining risks.
8. Advance the plan's final "Next command to Codex" handoff when the phase completes.

## Current Handoff

Phase 30 is complete locally as a documentation/stale-truth cleanup pass. The next Codex phase is:

```text
Phase 31 - Final dev release gate
```

Phase 31 is a verification gate, not a feature phase. It should prove the final dev build across health checks, frontend/backend tests, dynamic tools, Single/Multi/Super topology, Nonstop, memory scopes, stale-string scans, browser proof, GPT-5.5 high smoke, and at least one alternate-provider smoke when available.
