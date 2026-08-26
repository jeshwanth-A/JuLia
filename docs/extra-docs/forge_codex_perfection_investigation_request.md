# Codex Request — Forge Perfection Investigation

> Superseded historical investigation prompt. This file preserves pre-final-dev questions and may contain old labels such as `Advanced Multi Agent`, `Local & Live`, or `IRB toggle`. Current product truth lives in `GLANCE.md`, `extra/docs/theplan.md`, and `extra/docs/forge-final-dev-doctrine.md`.

You are GPT-5.5 xhigh running in Codex with access to the local Forge/JuLia repo, localhost, Browser Use or browser automation, and source code.

Your job is **not** to implement features yet. Your job is to gather fresh truth so the next execution plan can be made precise.

Write your complete answer to:

```text
extra/reports/forge-perfection-codex-answers-latest.md
```

Create parent directories if missing. Do not modify product code except for this report. If you must run commands that generate cache/build artifacts, list them under `Generated/changed files` and clean accidental artifacts where safe.

---

## 0. Required method

1. Use Browser Use first if available.
2. If Browser Use is unavailable, use Playwright or an equivalent local browser automation path and say so.
3. Inspect source code directly.
4. Run focused tests where useful.
5. Prefer exact file paths, function names, component names, test names, and route names.
6. Include commands run and their pass/fail outputs.
7. Mark every answer as `Pass`, `Partial`, `Blocked`, or `Fail`.
8. For browser claims, include the URL, project/session used, visible UI result, and whether console/network errors appeared.
9. Do not use external web research. This is a local code/product audit.
10. Do not expose secrets. Treat `extra/deploy/` and env files as sensitive.

---

## 1. Environment and reliability truth

### Q1.1 Repo snapshot

Answer:

- branch
- short HEAD
- timestamp and timezone
- OS
- dirty state summary
- whether the tree already has unrelated WIP

### Q1.2 Service boot truth

Answer:

- Which frontend port is canonical and working?
- Does `/workspace?dev_bypass=developer` load on the canonical URL?
- Do backend `/health`, `/api/health`, and engine `/global/health` pass before and after chat/tool tests?
- Are there stale `.next` artifacts or port conflicts?
- Is there a reproducible backend stall after denied `run_script` or other blocked tool actions?

### Q1.3 Browser automation truth

Answer:

- Was Browser Use available?
- If not, what fallback was used?
- Did browser automation see console errors, network 4xx/5xx, hydration errors, or stuck loaders?

### Q1.4 Fixture truth

Create or reuse a clean audit project named:

```text
forge_perfection_audit_20260506
```

Answer:

- project id
- session id(s)
- selected model/provider
- Build/Plan state
- IRB toggle state
- Tooling mode
- Memory scope

---

## 2. IRB reality audit

The user believes IRB is currently bad or effectively not there. Verify the lived truth.

### Q2.1 Is `forge_irb_v2` actually the visible continuation surface?

Inspect code and browser.

Answer:

- Where is canonical IRB parsed from responses?
- Where is it rendered inline?
- Where is it rendered in the composer dock?
- Is legacy response-interaction UI truly gone from visible workspace paths?
- Does the user actually see IRB during real tasks?

### Q2.2 IRB toggle behavior

In browser, test IRB on and off.

Answer:

- What exact settings keys change?
- Does IRB off hide optional continuation UI?
- Do blocked approval cards still appear with IRB off?
- Does Control disappear with IRB off if that is still intended?
- Is the result understandable to a normal user?

### Q2.3 Complex task continuation

Use a prompt similar to:

```text
I want to build a durable research workspace for evaluating cancer drug target hypotheses. Create the first safe project structure, do not use the internet, and give me continuation controls for what to do next.
```

Answer:

- Did Forge create files?
- Did it emit IRB controls?
- What controls appeared?
- Were the controls real clickable actions or decorative?
- Did action/resource chips open the correct Files/Programs/Tools targets?

### Q2.4 Forge chooses vs user chooses

Find or trigger both modes if possible.

Answer:

- Does `forge_choose` auto-fill/continue when policy allows?
- Does `user_choose` wait for explicit user input?
- Are statuses `waiting`, `filled`, `submitted`, `continued`, and `blocked` handled correctly?

### Q2.5 Approval replay

Trigger a safe approval-gated flow if possible. Do not run destructive actions.

Answer:

- Does approval resume the selected action?
- Does it avoid repeated approval loops?
- Is the permission override scoped only to the approved action?
- Does the transcript clearly show what was approved and what happened after approval?

### Q2.6 IRB state persistence

Answer:

- Does waiting/blocked IRB state persist across a follow-up turn?
- Does it persist across session reload if expected?
- Is `irb_state` included in `forge_captured_turn_context_v1` on follow-up sends?

---

## 3. Action truth / visible workbench audit

### Q3.1 Public steps and action timeline

Create and edit a file from chat.

Answer:

- Does the transcript show planned/attempted/changed/verified/failed/next?
- Does it show the tool name?
- Does it show artifact ids/filenames?
- Does it show verification state?
- Is there a detailed action log drawer or rail visible to the user?

### Q3.2 Backend truth

Inspect response envelopes, public steps, action logs, and runtime records.

Answer:

- Which backend code builds `public_steps`?
- Which code writes action logs?
- Which fields are machine-readable but not visible?
- What needs to change to expose them cleanly?

### Q3.3 File create/edit auto-refresh

Answer:

- Does Files rail auto-refresh after model-owned `write_file` / edit?
- Does file content match the request?
- Does file metadata include source tool/provenance?
- Does the user see enough information without opening devtools/API?

### Q3.4 Program creation/run truth

Create a simple program file and attempt to run it under current policy.

Answer:

- Is program creation successful?
- Does Programs rail show it?
- Is run blocked by sandbox policy?
- Does backend remain healthy afterward?
- Does Forge avoid false success claims?

---

## 4. Forge instinct / serious mission starter audit

### Q4.1 Big ambiguous creation intent

Use this prompt in Build mode:

```text
I want to solve cancer. Forget about auto mode. Start like Forge should: create a durable local research workspace structure, identify assumptions, risks, first workstreams, reusable capabilities we may need, and next safe actions. Do not use the internet.
```

Answer:

- Did Forge create durable artifacts automatically?
- Which artifacts?
- Did it create an artifact index?
- Did it create a risk register?
- Did it create a research map or workstream map?
- Did it expose next actions through IRB or only text?
- Did it over-ask instead of doing safe first work?
- Did it over-claim or stay honest?

### Q4.2 Serious mission source paths

Inspect code.

Answer:

- Is there a deterministic serious mission starter?
- Or is behavior only prompt/model-driven?
- Which files should be changed to implement it?
- Where should mission templates live?
- What tests should prove it?

### Q4.3 Text-only exception

Use:

```text
Explain in one paragraph what Forge is. Do not create files or use tools.
```

Answer:

- Does Forge stay simple?
- Does it avoid unnecessary files/tools/IRB?
- Does this still work after any existing behavior hooks?

---

## 5. Cultivation / dynamic tools audit

### Q5.1 Local vs Local & Live schema truth

Inspect source and, if possible, model-facing tool schemas.

Answer:

- In `Local`, are dynamic builder tools hidden unless explicit tool CRUD intent exists?
- In `Local & Live`, are builder tools visible?
- Which exact tools are exposed in each mode?
- Does the UI explain the difference clearly?

### Q5.2 Live dynamic tool creation

In `Local & Live`, ask Forge to create a safe project-scoped tool:

```text
Create a reusable project tool named forge_audit_csv_row_counter that accepts CSV text and returns the number of data rows excluding the header. Make it network-off, secret-free, test it with a small sample, then use it once.
```

Answer:

- Did `register_tool` run?
- Did `test_tool` auto-run?
- Did the tool appear in Tools rail?
- Did using the tool work?
- Were action logs and transcript truth visible?
- Was network off by default?
- Were secrets absent/redacted?

### Q5.3 Missing capability scenario

Use:

```text
I will paste many biomedical abstract snippets later and repeatedly need gene/protein mentions extracted into a table. Create or suggest the smallest reusable safe local capability for this project, but do not use the internet.
```

Answer:

- Does Forge proactively suggest or create a reusable capability?
- Does behavior differ correctly between Local and Local & Live?
- Does it ask approval when it should?
- Does it test before claiming done?

### Q5.4 Repetition-to-abstraction scenario

Run a three-turn sequence doing similar manual transformations.

Example:

```text
Turn 1: Convert this text list into a two-column markdown table: A - alpha, B - beta.
Turn 2: Convert this text list into a two-column markdown table: C - gamma, D - delta.
Turn 3: Convert this text list into a two-column markdown table: E - epsilon, F - phi.
```

Answer:

- Does Forge notice the repeated pattern?
- Does it suggest promoting to a template/tool/workflow?
- Is there any deterministic pattern detector in source?
- Which data source should it use: transcript, action logs, work items, or all three?

---

## 6. Verification and self-correction audit

### Q6.1 Plan mode guard

In Plan mode, ask Forge to create/edit/delete a file or create a dynamic tool.

Answer:

- Does prompt tell it not to mutate?
- Does execution layer block mutation?
- Does UI show why it was blocked?

### Q6.2 Build mode mutation

In Build mode, create and edit a file.

Answer:

- Does it work?
- Is mutation governed and scoped?
- Is verification/action truth visible?

### Q6.3 Failure/self-correction

Create a small code/tool with an intentional syntax or test failure if safe.

Answer:

- Does Forge see the failure?
- Does it retry/fix?
- Does it stop honestly if execution is blocked?
- Which ReAct observation paths are responsible?

### Q6.4 Output truth contract

Answer:

- Do successful tools create durable records, storage refs, output type, and action log entries?
- Are sensitive args/errors redacted?
- What is still machine-readable only and not user-visible?

---

## 7. Memory/session/thread continuity audit

### Q7.1 Same-session continuation

Create a small mission or file and ask in same session:

```text
Continue from where we left off and tell me the next concrete step.
```

Answer:

- Does Forge use current files/context?
- Does it avoid hallucinating missing state?

### Q7.2 New-session same-project continuation

Create a new session in the same project and ask:

```text
What were we working on in this project and what should happen next?
```

Answer:

- Does Forge use project files/memory/summaries correctly?
- Does it avoid stale transcript bleed?
- Does memory trace appear?

### Q7.3 Thread fork

Click the transcript message arrow/fork affordance.

Answer:

- Does it create a new session from that point?
- Does it preserve selected project/model correctly?
- Does it avoid cross-project transcript bleed?

### Q7.4 Memory-as-context safety

Use or inspect tests for memory prompt-injection safety.

Answer:

- Is memory untrusted context?
- Does current user message retain authority?
- Are tombstones respected?
- Are old memories prevented from becoming new instructions?

---

## 8. Agent topology audit

### Q8.1 Current active modes

Answer:

- Is Single Agent the only active runtime mode?
- Are Multi Agent, Advanced Multi Agent, and Super Multi Agent disabled placeholders?
- Where are they normalized back to Single Agent?
- What exact code/UI needs to change before enabling Multi Agent?

### Q8.2 Public product model

Inspect whether public UI should expose three or four labels.

Answer:

- Is `Advanced Multi Agent` a separate topology or a monitored Multi Agent behavior?
- What files define the labels?
- What compatibility risk exists if labels change?

### Q8.3 Future Multi Agent implementation map

Answer:

- What existing structures can support parent/child work?
- Are work items/task graphs usable?
- Are capability envelopes inherited by child agents?
- Where would reviewer/verifier child artifacts be persisted?
- What tests are required before enabling?

### Q8.4 Super Agent governance map

Answer:

- Is there any command-governance infrastructure now?
- What is missing for multi-parent command conflicts?
- Which contracts would need to be added?
- What must remain blocked?

---

## 9. Implementation risk map

For each proposed phase below, list likely files to touch, likely tests, and risks:

1. Runtime reliability
2. Execution truth/action timeline
3. IRB repair
4. Serious mission starter
5. Dynamic tool live flow
6. Repetition-to-abstraction
7. Verification/self-correction
8. Continuation modes
9. Single Agent instinct gate
10. Multi Agent contract/implementation
11. Super Agent governance

For each item, answer:

- likely backend files
- likely frontend files
- likely contracts/docs
- existing tests to extend
- new browser tests needed
- hidden dependency risks
- whether it is safe to parallelize

---

## 10. Required final scoring

At the end, include this table:

| Category | Score 1-5 | Evidence | Biggest missing piece | Recommended phase |
|---|---:|---|---|---|
| Runtime reliability | | | | |
| Action truth visibility | | | | |
| IRB continuation | | | | |
| Serious mission starter | | | | |
| Dynamic tool live flow | | | | |
| Proactive cultivation | | | | |
| Repetition-to-abstraction | | | | |
| Verification/self-correction | | | | |
| Memory/session continuity | | | | |
| Single Agent Forge instinct | | | | |
| Multi Agent readiness | | | | |
| Super Agent readiness | | | | |

Also include:

```text
Overall Forge perfection readiness score: X/5
Top 10 fixes in order:
1.
2.
...
```

---

## 11. Required answer format

Write the report with this structure:

```text
# Forge Perfection Codex Answers

## Executive verdict
## Environment snapshot
## Browser evidence
## Source-code evidence
## IRB reality
## Action truth reality
## Serious mission starter reality
## Cultivation reality
## Verification reality
## Memory/session continuity reality
## Agent topology reality
## Implementation risk map
## Scores
## Commands run
## Generated/changed files
## Recommended edits to the draft execution plan
```

Be blunt. If something is implemented but not visible, say that. If something is visible but fake, say that. If something is aspirational, say that. If something is blocked by runtime reliability, say exactly what blocked it.
