# Forge Final Dev Build — Phase 7: Action Truth & Response Controls

**Status:** Complete
**Phase:** 7 — Action Truth Backend & Response-Control Runtime
**Date:** 2026-05-08
**Author:** Antigravity (Phase 7 Execution)
**Authority:** This phase makes action truth and response controls real runtime structures.
**Depends on:** Phase 6 protocol correctness

---

## Objective

Transform response controls and action truth from aspirational design into durable,
runtime-managed structures.  After this phase, every backend response payload carries
enough truth for the final Forge UI to render without guessing.

---

## Deliverables

### New Contracts

| File | Schema | Purpose |
|---|---|---|
| `system/contracts/action_truth_v1.py` | `action_truth_v1` | ActionTruthEntry, ActionTruthRecord, builder helpers |
| `system/contracts/nonstop_state_v1.py` | `nonstop_run_state_v1` | NonstopBudget, NonstopCheckpoint, NonstopRunState |

### New Services

| File | Purpose |
|---|---|
| `system/kernel/action_truth_service.py` | Builds action truth from steps, generates IRB blocks/actions |

### Modified Contracts

| File | Change |
|---|---|
| `system/contracts/runtime_axes_v1.py` | Added `ACTION_TRUTH_STATES`, `NONSTOP_STATUSES`, `RUN_GRAPH_STATUSES` |
| `system/contracts/response_envelope_v1.py` | Added `action_truth` field to `ResponseEnvelope` |
| `system/contracts/__init__.py` | Exports new modules, schema registry entries |

### Modified Services

| File | Change |
|---|---|
| `system/kernel/presentation_composer.py` | Added `action_truth` parameter to `compose_response_envelope()` |
| `system/kernel/turn_orchestrator.py` | Imports `ActionTruthService`, builds truth after observations, enriches IRB with truth block + continuation block + resource records + recovery/approval/continuation actions, passes truth to envelope |

---

## Action Truth States

```
planned    → what the model intends to do
attempted  → what was started
changed    → what was actually modified
verified   → what was confirmed correct
failed     → what failed and why
blocked    → what cannot proceed
next       → what is planned next
```

## Response Control Surface (Always Present)

After Phase 7, every meaningful turn produces an IRB with at minimum:

1. **Action truth block** — calm summary + expandable technical detail
2. **Continuation block** — continuation_mode + control_policy metadata
3. **Resource records** — file/tool/program/option chips extracted from steps
4. **Recovery actions** (on error): retry, retry_as_text, retry_with_tools, switch_model
5. **Approval actions** (on pending tools): approve, deny, approve_once, approve_boundary
6. **Continuation actions**: continue, pause, stop, start_nonstop

---

## Persistence Model

Action truth is persisted in the turn kernel's intent frame as part of `turn_outcome.action_truth`.
This is scoped to project + session and survives session close.

---

## Verification

```
python -c "from system.contracts.action_truth_v1 import *; print('OK')"
python -c "from system.contracts.nonstop_state_v1 import *; print('OK')"
python -c "from system.contracts.runtime_axes_v1 import ACTION_TRUTH_STATES, NONSTOP_STATUSES, RUN_GRAPH_STATUSES; print('OK')"
python -c "from system.contracts.response_envelope_v1 import ResponseEnvelope; e = ResponseEnvelope(turn_id='t1', action_truth={'schema':'action_truth_v1'}); print('OK:', 'action_truth' in e.to_dict())"
python -c "from system.contracts import ActionTruthRecord, NonstopRunState, RUN_GRAPH_STATUSES; print('OK')"
python -c "from system.kernel.action_truth_service import ActionTruthService; print('OK')"
python -c "from system.kernel.turn_orchestrator import TurnOrchestrator; print('OK')"
```

All verification commands pass.

---

## What This Phase Does NOT Include

- **Visual polish** — Phase 8
- **Multi-agent orchestration** — Phase 14-15
- **Nonstop execution logic** — Phase 13 (data shapes only)
- **Frontend rendering** — Phase 8+
- **Agent orchestration changes** — out of scope

---

## Protocol Compliance

- ✅ All public responses flow through `ResponseEnvelope`
- ✅ `action_truth` field is always optional (null when no truth to report)
- ✅ IRB enrichment is additive — never removes existing blocks/actions
- ✅ No "Work Items" or "Action Logs" re-introduced as primary visible rails
- ✅ All enum constants match the frozen runtime contract (§6, §7, §8)
