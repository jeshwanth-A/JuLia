# Forge Perfection Decision Questions

> Superseded historical decision record. This file preserves earlier options and recommendations, including labels that the final-dev plan later rejected. Current product truth lives in `GLANCE.md`, `extra/docs/theplan.md`, and `extra/docs/forge-final-dev-doctrine.md`.

Use this file before writing the final execution plan. The goal is to settle product doctrine and implementation boundaries so the final phased plan is clean, parallel-safe, and model-assigned.

## Answer format

Reply with short choices like:

```text
Q1: A
Q2: B
Q3: A, but rename to "Next Actions"
...
```

You do not need to answer every low-priority question if you agree with the recommendation. For those, write:

```text
Accept all recommendations except Q7, Q18, Q24.
```

---

## A. Public agent doctrine

### Q1. Public agent choices
**Decision:** What should the public product expose as agent structure?

- **A.** Exactly `Single Agent`, `Multi Agent`, `Super Agent`.
- **B.** Keep four labels: `Single`, `Multi`, `Advanced Multi`, `Super Multi`.
- **C.** Hide all agent choices except `Single Agent` until real Multi Agent exists.

**Recommendation:** **A**, with only `Single Agent` enabled for now. `Advanced Multi Agent` must not appear publicly. `Super Multi Agent` should be renamed to `Super Agent`.
answer : build all agents .. why only single enable all  .. remember i am building it all then i'll lock some options for users later ..

### Q2. What happens to `advanced_multi_agent` internally?
**Decision:** How should legacy/internal `advanced_multi_agent` be treated?

- **A.** Hidden legacy enum only; map/suppress in UI and docs.
- **B.** Delete immediately from source.
- **C.** Keep public disabled placeholder.

**Recommendation:** **A.** Safer than deletion during a dirty-tree migration, but never render it publicly.
answer : delete I don't care

### Q3. Meaning of agent structure
**Decision:** What should agent structure mean?

- **A.** Topology only: who owns/delegates/co-governs work.
- **B.** Power/autonomy level: Single is short/simple, Super is long/autonomous.
- **C.** Cost/speed preset.

**Recommendation:** **A.** Duration, capability growth, and permissions must remain separate controls.
answer : see add a mode called non stop which is the self recursive thing otherwise it's just way of doing things add a toggle for non stop mode ..

### Q4. Should disabled future agent modes appear in the selector?
**Decision:** What should users see before Multi/Super are implemented?

- **A.** Show only `Single Agent` now; introduce Multi/Super when real.
- **B.** Show `Multi Agent` and `Super Agent` disabled with “Coming soon.”
- **C.** Show disabled modes only inside advanced/dev mode.

**Recommendation:** **C** for dev builds, **A** for ordinary product UX.
answer : as I said we are not building for users lets build all

### Q5. Public name for Super
**Decision:** What should the final public label be?

- **A.** `Super Agent`.
- **B.** `Super Multi Agent`.
- **C.** `Recursive Agent`.
- **D.** `Command Agent`.

**Recommendation:** **A.** It is clean and matches the settled 3-agent doctrine.
answer : use B
---

## B. Capability mode / cultivation doctrine

### Q6. Public capability modes
**Decision:** How should tool/capability growth be exposed?

- **A.** Keep `Local` and `Local & Live`.
- **B.** Rename to `Use existing tools` and `Use + create tools`.
- **C.** Add three levels: `Use existing`, `Create project tools`, `Install package tools`.

**Recommendation:** **B now**, **C later** when package/tool-store flows are ready.
answer : there is no later as I said lets build final versions do B and actually keep a multi choice toggle of Use existing tools , Create tools , Use Store and let user choose any thing he can choose all or one or as he wishes

### Q7. Local mode behavior
**Decision:** What should Forge do in `Local` mode when it detects a reusable abstraction?

- **A.** Only use existing tools; never mention tool creation.
- **B.** Suggest a reusable tool/template/workflow, but do not create it.
- **C.** Create tools if harmless.

**Recommendation:** **B.** Local mode should still have Forge instinct, but not mutate capability without explicit approval.
answer : there is no fucking local mode you can refer to q6 (above answer )

### Q8. Local & Live behavior
**Decision:** What should Forge do in `Local & Live` when missing capability is obvious?

- **A.** Ask before every tool creation.
- **B.** Auto-create and auto-test harmless project-scoped tools; ask for network/secrets/destructive/high-risk.
- **C.** Always auto-create if useful.

**Recommendation:** **B.** This is where Forge starts compounding without chaos.
answer: Hmm actually it comes down to forge chooses or I choose mode right of course in irb

### Q9. Dynamic tool trust rule
**Decision:** When can Forge say a generated tool is ready?

- **A.** After registration succeeds.
- **B.** After registration plus at least one passing `test_tool` run.
- **C.** After user manually reviews code.

**Recommendation:** **B**, with **C** required for network/secrets/destructive tools.
answer : this is part of forge .. actually do what's best .. as I said no later .. lets build it all so do what's best

### Q10. Sandbox policy in local dev
**Decision:** Should unsafe local sandbox execution be enabled for development tests?

- **A.** Keep disabled by default always.
- **B.** Keep disabled by default, but allow explicit dev-only test profile.
- **C.** Enable by default locally.

**Recommendation:** **B.** The product should explain blocked execution clearly, but Codex needs a controlled way to test safe sample handlers.
answer: lets allow all now as we are developing I think

### Q11. Repetition-to-abstraction threshold
**Decision:** When should Forge suggest promoting repeated work into a tool/template/workflow?

- **A.** After 2 similar repetitions.
- **B.** After 3 similar repetitions.
- **C.** Only when the user asks.
- **D.** Model decides case by case.

**Recommendation:** **B default**, **A when confidence is high and the abstraction is harmless**.
answer : See it's not a pattern it checks availablitiy and just gives why this drama of patternisation

### Q12. What should be promoted?
**Decision:** What abstractions may Forge suggest?

- **A.** Tools only.
- **B.** Tools, templates, workflows, saved prompts, and package candidates.
- **C.** Tools and packages only.

**Recommendation:** **B.** Not every repeated pattern deserves executable code.
answer : what are you talking about I think it should be only tool suggestions in irb i think ..
---

## C. Continuation / IRB / response-control doctrine

### Q13. Should IRB be on by default?
**Decision:** Default visible continuation behavior.

- **A.** On by default for all turns.
- **B.** On by default only when there are real actions/resources/approvals/continuations.
- **C.** Off by default except blocked approvals.

**Recommendation:** **B.** Avoid noisy chrome, but make serious work feel alive.
answer : lets remove toggle and do it permanently always there .. ( so basically remove simple mode )

### Q14. Public label for IRB
**Decision:** Should the user-facing label remain `IRB`?

- **A.** Keep `IRB`.
- **B.** Rename user-facing copy to `Next Actions`.
- **C.** Rename to `Workbench Controls`.
- **D.** Rename to `Response Bar`.

**Recommendation:** **B.** Keep `forge_irb_v2` internally; expose `Next Actions` to users.
answer : don't need a name why the fuck it's just response user doesn't see a label

### Q15. Continuation modes
**Decision:** Which continuation modes should ship first?

- **A.** `Reply once`, `Continue to checkpoint`.
- **B.** `Reply once`, `Continue to checkpoint`, `Continue until blocked`.
- **C.** Add `Continue until objective complete` immediately.
- **D.** Add `Nonstop` immediately.

**Recommendation:** **B.** Add objective-complete/nonstop later after budgets, pause/resume, and recovery are proven.
answer : build non stop but hey remember from previous answers I gave we are building final versions not sub versions so let it be a new mode non stop one ..

### Q16. Should continuation be independent from agent type?
**Decision:** Can Single Agent run long checkpointed work?

- **A.** Yes, any agent type can continue under governance.
- **B.** No, long-running work requires Multi/Super.

**Recommendation:** **A.** Single Agent must become extraordinary first.
answer : I already answered in previous answers .. it's for model to do task unless non stop mode ..

### Q17. Forge Chooses vs I Choose default
**Decision:** Which mode should be default for serious tasks?

- **A.** Forge Chooses for safe next steps; I Choose for risky/ambiguous steps.
- **B.** I Choose always.
- **C.** Forge Chooses always.

**Recommendation:** **A.** This preserves momentum without losing user control.
answer : let user choose using the option toggle we already have ..

### Q18. Recovery from failed text-only/model protocol turns
**Decision:** What should the user see when the model fails protocol?

- **A.** Raw error only.
- **B.** Error plus useful recovery actions: retry as text, retry with tools, switch model, open logs.
- **C.** Silent backend retry only.

**Recommendation:** **B**, with one automatic safe retry where possible.
answer : do what's best final

### Q19. IRB resource chips
**Decision:** What resources should IRB actions open?

- **A.** Files only.
- **B.** Files, Programs, Tools, Action Logs.
- **C.** Files, Programs, Tools, Action Logs, Mission/Work Item.

**Recommendation:** **C**, but implement Action Logs and Mission/Work Item after the timeline contract is stable.
answer : see I removed items or logs as you can see as we discussed it can desingn files , programs , options ( toggle, choose , configure ) as it wishes ..
---

## D. Action truth / visible workbench

### Q20. Where should action truth be visible?
**Decision:** Placement of `planned / attempted / changed / verified / failed` truth.

- **A.** Only inside final assistant text.
- **B.** Compact strip inside transcript.
- **C.** Right-rail drawer only.
- **D.** Both compact transcript strip and expandable right-rail drawer.

**Recommendation:** **D.** Transcript gives confidence; drawer gives inspectability.

### Q21. Required action states
**Decision:** What states must every nontrivial turn expose?

- **A.** `created` / `failed` only.
- **B.** `planned`, `attempted`, `changed`, `verified`, `failed`, `blocked`, `next`.
- **C.** Tool-by-tool raw logs only.

**Recommendation:** **B.** This is the minimum visible workbench truth.

### Q22. Tool detail visibility
**Decision:** How much detail should users see by default?

- **A.** Everything expanded.
- **B.** Human summary by default, exact tool/action log expandable.
- **C.** Hide tool details unless user opens developer mode.

**Recommendation:** **B.** Good product feel without hiding truth.
answer : give the user an option use b but give a dropdown for him to see maybe

### Q23. Should action truth be persisted?
**Decision:** Should action timeline entries be durable?

- **A.** Yes, project/session scoped and linkable.
- **B.** Only transient UI state.
- **C.** Only for failed/risky actions.

**Recommendation:** **A.** Forge needs audit continuity.

### Q24. What should be the public name?
**Decision:** Name for the visible action-truth surface.

- **A.** `What happened`.
- **B.** `Action Timeline`.
- **C.** `Run Log`.
- **D.** `Workbench`.

**Recommendation:** **A** in transcript, **B** or **Run Log** in the expandable drawer.

---

## E. Serious mission starter / Forge instinct

### Q25. Should serious ambiguous goals create artifacts automatically?
**Decision:** Behavior for prompts like “solve cancer” or “build my startup OS.”

- **A.** No, answer in text unless user explicitly asks for files.
- **B.** Yes in Build mode: create harmless starter artifacts unless user forbids artifacts.
- **C.** Ask clarifying questions before creating anything.

**Recommendation:** **B.** This is the core Forge difference from chat.
answer : I mean it depends on Forge chooses or I choose .. but it's for model to explore and choose it rather than we controlling it what to do ..

### Q26. Minimum serious-mission artifacts
**Decision:** What should the first mission starter create?

- **A.** One plan file only.
- **B.** `mission_scope.md`, `artifact_index.md`, `assumptions.md`, `risks.md`, `next_actions.md`.
- **C.** Full project tree with many files immediately.

**Recommendation:** **B.** Enough to make durable progress without overbuilding.
answer : as I said it's for model to do what it wishes to i don't want to control what it does or how it should do

### Q27. How much should Forge ask before acting?
**Decision:** Clarification behavior for broad tasks.

- **A.** Ask first; do not create until scope is answered.
- **B.** Create a safe first scaffold, state assumptions, then ask focused questions.
- **C.** Infer everything and continue.

**Recommendation:** **B.** Show progress and preserve user control.
answer : as I said upto model

### Q28. Serious mission safety posture
**Decision:** How cautious should Forge be for medical/scientific missions?

- **A.** Heavy disclaimers; avoid execution.
- **B.** Governed research framing: no false claims, cite uncertainty, create research workflow, ask for approvals when needed.
- **C.** Treat like ordinary project planning.

**Recommendation:** **B.** Ambitious, but honest and governed.
answer : as I said upto model

### Q29. Mission starter trigger
**Decision:** What counts as a serious mission?

- **A.** Only when user says “create a project/workspace.”
- **B.** Broad multi-step creation/research/build intents with unclear scope.
- **C.** Any prompt longer than one paragraph.

**Recommendation:** **B.** Intent-based, not length-based.
answer : as i said upto model
---

## F. GPT-5.5 / protocol / provider behavior

### Q30. Text-only final-answer protocol fix
**Decision:** How should Forge handle no-tool turns on tool-capable models?

- **A.** Require `TOOL_CALLS` JSON always.
- **B.** Accept normal final text when no tool is needed; require structured tool calls only when tools are invoked.
- **C.** Force a dummy no-op tool call.

**Recommendation:** **B.** This directly addresses the GPT-5.5 high text-only failure.
anser : why should this be a question this is upto model as it has irb .. right ..

### Q31. Codex implementation model
**Decision:** Your planning rules mention `gpt-5.4 xhigh`, but current workflow uses `gpt-5.5 xhigh Codex`. Which should the plan use?

- **A.** Use `GPT-5.5 xhigh Codex` for implementation/testing.
- **B.** Use `gpt-5.4 xhigh` as written in the old planning file.
- **C.** Use whichever is available per phase.

**Recommendation:** **A.** Treat GPT-5.5 xhigh Codex as the implementation/testing model in the final plan.
answer : 5.5 ofc i didn't update it sorry

### Q32. Browser proof requirement
**Decision:** What browser proof should count?

- **A.** Browser Use required; no fallback.
- **B.** Browser Use first, Playwright fallback if Browser Use/IAB is unavailable.
- **C.** Playwright only.

**Recommendation:** **B.** Codex should prefer Browser Use but not block proof when IAB is unavailable.

### Q33. Provider smoke model
**Decision:** Which model should be used for live provider smoke?

- **A.** GPT-5.5 high only.
- **B.** Best available connected provider, but always include one GPT-5.5 high smoke when available.
- **C.** Groq/simple provider for smoke only.

**Recommendation:** **B.** Keep GPT-5.5 relevant without letting one provider block the whole gate.
answer : i mean prefer 5.5 as it works .. but to test all it's ok as it fixes issues ..
---

## G. Reliability / local runtime / repo hygiene

### Q34. Canonical local ports
**Decision:** What should be the canonical local dev stack?

- **A.** Frontend 3000, backend 8000, engine 4096; no duplicate frontend.
- **B.** Allow 3000/3001 freely.
- **C.** Dynamic ports detected by test scripts.

**Recommendation:** **A**, with scripts that fail/warn on duplicate frontend servers.

### Q35. Project-limit cleanup
**Decision:** How should Codex handle active project limit during audits?

- **A.** Archive/delete old audit projects automatically.
- **B.** Never archive/delete anything; use fallback existing project.
- **C.** Add an explicit safe audit-fixture cleanup command that only touches known audit projects.

**Recommendation:** **C.** Avoid user-project deletion but make tests reproducible.
answer : we are developing common let it be unlimited I don't care ..

### Q36. Dirty tree handling
**Decision:** How strict should implementation phases be about dirty state?

- **A.** Freeze a branch/checkpoint before each phase.
- **B.** Ignore dirty tree and keep coding.
- **C.** Only require no dirty state for final release gate.

**Recommendation:** **A.** Otherwise regressions and blame tracking become impossible.
answer : I am just developing I don't care of tress and all I just wnat to build fully

### Q37. Ruff/release-gate cleanup
**Decision:** When should broad dirty-tree Ruff issues be fixed?

- **A.** Fix all broad Ruff issues before behavior work.
- **B.** Only enforce touched-file Ruff during behavior phases; schedule broad cleanup later.
- **C.** Ignore Ruff until release.

**Recommendation:** **B.** Do not let old lint debt block the Forge-behavior plan, but keep touched files clean.
answer : I answered above

### Q38. Backend health stall priority
**Decision:** How high should backend hang-after-tool-flow be prioritized?

- **A.** Phase 0 blocker before serious browser claims.
- **B.** Fix later; continue UX work first.
- **C.** Only document it.

**Recommendation:** **A.** Reliability is a gate, not polish.
answer : do whatever is best common we are building final version
---

## H. Memory/session continuity

### Q39. Default memory scope
**Decision:** What should default memory scope be for serious project work?

- **A.** Current Session.
- **B.** Current Project.
- **C.** Current Session for casual/simple turns, Current Project for serious Build/missions.

**Recommendation:** **C**, with visible chips so users know what context is active.
answer : i mean we are providing option for users ..

### Q40. Memory work in this plan
**Decision:** Should this plan rebuild memory or only prove it?

- **A.** Rebuild memory.
- **B.** Only add browser proof and continuity gates unless a bug appears.
- **C.** Ignore memory for now.

**Recommendation:** **B.** Memory is already substantially implemented; the behavior plan needs proof, not a rewrite.
answer : I think memory is already implemented do as you wish

### Q41. Cross-session continuity gate
**Decision:** Should new-session same-project continuity be a required Single Agent gate?

- **A.** Yes.
- **B.** No, same-session is enough.
- **C.** Only after Multi Agent.

**Recommendation:** **A.** Continuity is part of Forge identity.
answer : I mean it is for user to select the memory thing right .. cross section is meaningless as it's always about memory right..
---

## I. Multi Agent and Super Agent sequencing

### Q42. When should Multi Agent implementation start?
**Decision:** Sequencing of real Multi Agent.

- **A.** Now, in parallel with Single Agent fixes.
- **B.** After Single Agent passes capture/create/cultivate/verify/continue browser gates.
- **C.** After Super Agent contract.

**Recommendation:** **B.** Multi Agent should multiply a strong loop, not weak behavior.
answer : see user selects which agent mode ofc and multi agent implementation is upto model

### Q43. What should child agents produce?
**Decision:** Output standard for Multi Agent children.

- **A.** Chat summaries.
- **B.** Artifacts, patches, reports, verification results, and explicit status.
- **C.** Free-form reasoning.

**Recommendation:** **B.** Children should create inspectable work, not theater.
answer : I answered above but see as we discussed ( in multi agent there are infinite child agents and one owner agent  model can use whatever is best given no constraints ), as of super agent , each child could be a owner agent rather than single agent

### Q44. Multi Agent default roles
**Decision:** Initial role set.

- **A.** Parent + Researcher + Builder + Verifier.
- **B.** Parent + Architect + Backend + Frontend + Reviewer.
- **C.** Dynamic roles generated per task.

**Recommendation:** **C**, constrained by templates like **A** and **B**.
answer : hmm actually the owner agent can allocate task+ which model to use for child .. but as we have in options user can create a guild with heading and model as dropdown for like a guide put it is upto the model

### Q45. Super Agent timing
**Decision:** When should Super Agent become public/usable?

- **A.** After Multi Agent and command governance are proven.
- **B.** Immediately as disabled label.
- **C.** Never; keep internal only.

**Recommendation:** **A.** It should be earned through governance, audit, and authority tests.
ansewr ; lets build it .. as I said it's develop stage .. common

### Q46. Super Agent governance minimum
**Decision:** Required command protocol before Super Agent.

- **A.** Parent/child tree only.
- **B.** Authority, priority, command leases, conflict resolution, rejection rules, audit logs.
- **C.** Let model decide.

**Recommendation:** **B.** Super Agent is a governance problem before it is an agent problem.
answer : answered above
---

## J. UI design / naming / product feel

### Q47. User-facing term for capability growth
**Decision:** What should Forge call creating reusable tools/workflows?

- **A.** `Cultivation`.
- **B.** `Create reusable capability`.
- **C.** `Tool generation`.
- **D.** `Forge this into a tool`.

**Recommendation:** **B** in UI, **cultivation** in docs/internal architecture.
answer : hmm actually there is a cool idea it as claude style give Creating .. (while doing crud tools or doing work) Capturing .. while taking irb or using reading local tools things as such .. cultivate .. while crud tool is created or something like that I am not sure but you can surely figure out deeply ..  I gave a vague idea to you

### Q48. User-facing name for `Local & Live`
**Decision:** Public wording for tool mode.

- **A.** `Local & Live`.
- **B.** `Existing + New Tools`.
- **C.** `Use and create tools`.

**Recommendation:** **C** for clarity, with `Local & Live` as internal/advanced label.
answer : already answered in above questions

### Q49. Should the action timeline be visually calm or technical?
**Decision:** UX style.

- **A.** Calm product summary first, technical detail expandable.
- **B.** Developer log first.
- **C.** Hide by default.

**Recommendation:** **A.** Forge should feel powerful, not noisy.
answer : already answered in above questions

### Q50. What is the “Forge soul” pass bar?
**Decision:** Which browser scenarios prove Forge is acting like Forge?

- **A.** File create/edit only.
- **B.** Serious mission starter, dynamic tool create/test/use, repetition promotion, action truth, IRB continuation, memory continuity, project isolation.
- **C.** Multi Agent demo.

**Recommendation:** **B.** Multi Agent comes later.
answer : already ansewred in above qeustions we are fucking building best polished final version ..
---

## K. Final plan construction

### Q51. Phase style
**Decision:** How should the final plan be written?

- **A.** Strict numbered phases only, with serial/parallel gates and one model per phase.
- **B.** Flexible task list.
- **C.** Agile backlog.

**Recommendation:** **A.** This matches your planning rules.
answer : use A

### Q52. Parallel work policy
**Decision:** How aggressive should parallelization be?

- **A.** Aggressive parallelization from the start.
- **B.** Serial through contracts/reliability, then parallel lanes for UI design/docs/test scaffolds.
- **C.** Fully serial.

**Recommendation:** **B.** Fast without letting agents collide on unstable interfaces.
answer : It's not a compulsory yes saving time is good but it's not important if it doesn't bring up best work .. do whatever brings out best

### Q53. Model assignment policy
**Decision:** Which model should own which work?

- **A.** Opus for architecture/contracts, GPT-5.5 xhigh Codex for implementation/tests/browser proof, Gemini 3.1 Pro for UI/visual direction.
- **B.** GPT-5.5 xhigh Codex for everything.
- **C.** Opus for everything.

**Recommendation:** **A.** Best use of each model.
answer : as you recommended

### Q54. When should I write the final phased plan?
**Decision:** Timing.

- **A.** After you answer these decisions.
- **B.** Immediately, assuming all recommendations are accepted.
- **C.** After another Codex audit.

**Recommendation:** **A**, or **B** if you say “accept all recommendations.”
answer : hmm after makign sure all are perfect maybe
---

I gave all answers after the question use best recommended final version if not answered
```
