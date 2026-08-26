# Goal: Create Improve Sprint (~75 min / remaining quota)

**Fair budget:** ~1h 15m implementer wall-clock · ~25–35% SuperGrok quota  
**Lane:** Create only (Forge/JuLia core loop honesty)  
**Not in scope:** Enhance, Capture, Cultivate  

**How to run:**  
`/goal` (or equivalent) with this file attached, e.g.  
`@JuLia/extra/plans/create-improve-sprint-75min.md execute this goal — Create Improve sprint only`

**Baseline already shipped (do not re-litigate):**  
- Ultimate access plane (Dev allow-all / Publish clamp / structure not forced)  
- Finish gate + envelope re-sync (`create_finish_gate`, orchestrator `response_text`/`public_text`)  
- Public failure rewrite helpers + workspace bind tests + phase14 green  

**This sprint = next Create honesty layer only.**

---

## Goal kind
code-change

## Time / quota contract (fair)

| Block | Minutes | Work |
|-------|---------|------|
| 0 | 10 | Re-read this plan + skim `create_finish_gate.py`, `react_loop.py` end-of-turn, `observation_handler` success flags |
| 1 | 25 | **Partial multi-tool honesty** — last step with mix of ok + failed tools |
| 2 | 25 | **Self-correct / post-fail honesty** — after failed tools, model “success” or soft-complete cannot win |
| 3 | 15 | **Observation truth** — if tool returns `passed:false` / nonzero `exit_code` / `written:false`, surface failure even when outer `success=True` |
| 4 | 10 | Focused pytest + SCRATCH logs; stop |

If time runs out mid-block: finish the open checklist item’s tests green; do **not** start Enhance or Multi rewrite.

---

## Acceptance criteria

1. **Partial multi-tool last step:** When the last tool step has ≥1 failed observation and ≥1 successful observation, public Create text must:
   - mention failure (tool name + error/blocker language), and  
   - **not** claim overall success (“Completed successfully”, “All done”, “Created … successfully” as the whole answer).  
   Prefer an honest partial summary (e.g. what worked + what failed) via shipped ReAct helpers, not a parallel agent.

2. **Post-fail model lie closed:** If the last tool step has any failure (including result-payload failure: `passed:false`, nonzero `exit_code`, `written:false`), then `_coerce_finished_agent_response` / end-of-loop / `_build_output` path must not leave public text that omits failure when the model returns success-ish prose (e.g. “file is ready”, “done”).

3. **Observation truth alignment:** `create_finish_gate` and `_observation_is_failure` (or equivalent shipped helper) agree on failed result payloads; finish gate still forces non-`complete` status for those cases. Regression tests call the **shipped** functions.

4. **No regressions on the Create baseline pack:**  
   `dev/tests/test_create_finish_gate.py`  
   `dev/tests/test_ultimate_access.py`  
   `dev/tests/test_final_phase14_serious_mission.py`  
   all green after the sprint.

5. **Ultimate / control_policy untouched by this sprint:** Do not reintroduce simple-surface rewriting of `control_policy`. Do not force `agent_structure` / memory scope. Ultimate remains access-only.

---

## Verification plan

1. **gating:** Run  
   `python -m pytest dev/tests/test_create_finish_gate.py dev/tests/test_ultimate_access.py dev/tests/test_final_phase14_serious_mission.py -q`  
   Observe: all pass. Capture → `{SCRATCH}/create-sprint-pytest.log`.

2. **gating:** New or extended tests for:
   - mixed success+failure last step → public text has failure language, no whole-answer success claim  
   - model success prose after failed tool → coerced to failure language  
   - `passed:false` / `exit_code!=0` finish gate blocks complete  
   Observe: pass. Same log or `{SCRATCH}/create-sprint-partial.log`.

3. **gating:** Driver (optional if fully covered by pytest):  
   `sync_public_surfaces_for_envelope` + `PresentationComposer.compose_response_envelope` with mixed/failed steps → envelope `public_text` honest.  
   Capture → `{SCRATCH}/create-sprint-envelope.log` if used.

4. **evidence:** If UI not touched, write `{SCRATCH}/settings-panels-vitest.log` with `UI untouched`.

5. Final green re-run of (1) before claiming done.

---

## Non-goals (hard)

- Enhance: background daemons, secrets vault, self-replace Forge process, multi-hour swarm bus, OS root  
- Capture / Cultivate (UI chrome, packaging, payments)  
- Full Multi/Super rewrite; phase12/22 pre-existing failures unless **this** diff breaks them  
- IRB redesign, Publish monetization, Electron packaging  
- “Make the model smarter” / provider swaps  
- Expanding Ultimate into structure (god/parent/child)  

---

## Assumed scope (touch only if needed)

| Path | Role |
|------|------|
| `JuLia/system/kernel/create_finish_gate.py` | Gate + public sanitize + envelope sync helpers |
| `JuLia/system/kernel/turn_orchestrator.py` | Post-gate `response_text`/`public_text` only if a hole appears |
| `JuLia/agents/implementations/react/react_loop.py` | Coerce, friendly summary, end-of-loop honesty, partial multi-tool summary |
| `JuLia/agents/implementations/react/observation_handler.py` | Only if outer `success` flags must mirror result payloads |
| `JuLia/dev/tests/test_create_finish_gate.py` | Primary regression home (extend; don’t fork packs) |

---

## Implementation approach

1. Prefer **one honest public summary builder** for last-step observations (success list + failure list) used by friendly summary + coerce + build_output.  
2. Keep predicates pure and testable without full LLM.  
3. Drive **shipped** `ReactLoopMixin` / `create_finish_gate` / `PresentationComposer` — no re-implementation in tests.  
4. After each substantive edit: run `test_create_finish_gate.py` only; full three-file pack before done.  
5. If stuck >15 min on one criterion: implement the test first, minimal code to green, move on.

---

## Task checklist

- [ ] Audit current last-step multi-observation summary path; list the exact function(s) that must change for partial honesty.  
- [ ] Implement partial multi-tool public summary (success + failure) on shipped ReAct path; tests green.  
- [ ] Harden post-fail model-lie path (omit/deny failure language → force failure summary); tests green.  
- [ ] Align observation/result-payload failure detection with finish gate; tests for `passed:false` / nonzero exit (extend if gaps).  
- [ ] Confirm Ultimate/control_policy/phase14 still green; no structure force.  
- [ ] Run full verification pack; write SCRATCH logs listed above.  

---

## Done means

All acceptance criteria true **and** verification logs present under `{SCRATCH}` **and** checklist fully `[x]`.  

Not done: “I thought about multi-tool honesty.”  
Done: failing mixed-step test goes red without the code, green with it, on shipped helpers.

---

## Risks

- Over-scoping into Multi/Super or Enhance burns the remaining 29% with nothing finishable.  
- Touching observation_handler success flags can ripple tool tests — keep changes minimal and Create-focused.  
- Live JuLia chat smoke is nice-to-have only if pack is green and time remains; not required for done.
