# Codex Request — Forge Perfection Investigation, 3-Agent Corrected

> Superseded historical investigation prompt. This file preserves an intermediate audit request and may contain old label checks. Current product truth lives in `GLANCE.md`, `extra/docs/theplan.md`, and `extra/docs/forge-final-dev-doctrine.md`.

You are GPT-5.5 xhigh running in Codex with access to the local Forge/JuLia repo, localhost, Browser Use or browser automation, and source code.

Your job is **not** to implement features yet. Your job is to gather fresh truth so the next execution plan can be precise.

Write your complete answer to:

```text
extra/reports/forge-perfection-codex-answers-latest.md
```

Create parent directories if missing. Do not modify product code except for this report. If commands generate cache/build artifacts, list them under `Generated/changed files` and clean accidental artifacts where safe.

---

## Critical doctrine for this investigation

Forge is settled on **3 public agent structures**:

```text
Single Agent
Multi Agent
Super Agent
```

Do **not** treat `Advanced Multi Agent` as a fourth public product mode. If you find `Advanced Multi Agent`, `advanced_multi_agent`, or similar labels in code/docs/UI/settings, classify each occurrence as one of:

```text
public-visible bug
legacy compatibility
disabled placeholder
internal supervisor behavior
internal enum needing migration
safe doc-only historical note
```

The intended mapping is:

```text
Single Agent
= one responsible owner does the work.

Multi Agent
= one responsible parent delegates to specialist children.

Multi Agent Supervisor Loop
= internal monitoring/retry/reassignment/review behavior inside Multi Agent.
This must not be public as a fourth agent.

Super Agent
= governed recursive/multi-controller execution with strict command authority.
```

Also preserve the independent switches:

```text
Agent structure = who works and coordinates.
Capability mode = whether Forge can grow capability.
Continuation mode = how long Forge may continue.
Governance = what is allowed, gated, or blocked.
```

---

## 0. Required method

1. Use Browser Use first if available.
2. If Browser Use is unavailable, use Playwright or equivalent local browser automation and say so.
3. Inspect source code directly.
4. Run focused tests where useful.
5. Prefer exact file paths, function names, component names, test names, and route names.
6. Include commands run and their pass/fail outputs.
7. Mark every answer as `Pass`, `Partial`, `Blocked`, or `Fail`.
8. For browser claims, include URL, project/session used, visible UI result, and console/network errors.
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
- unrelated WIP summary

### Q1.2 Service boot truth

Answer:

- Which frontend port is canonical and working?
- Does `/workspace?dev_bypass=developer` load on the canonical URL?
- Do backend `/health`, `/api/health`, and engine `/global/health` pass before and after chat/tool tests?
- Are there stale `.next` artifacts or port conflicts?
- Is there a reproducible backend stall after denied `run_script` or blocked tool actions?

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

## 2. 3-agent product truth audit

### Q2.1 Public agent labels

Inspect browser UI, Options panel, settings, code, and docs.

Answer:

- What public agent labels are visible to the user?
- Is the public UI limited to `Single Agent`, `Multi Agent`, and `Super Agent`?
- Is `Advanced Multi Agent` visible anywhere?
- If yes, where exactly?
- Should that occurrence be removed, hidden, renamed, or treated as internal?

### Q2.2 Runtime active agent truth

Answer:

- Is current runtime truly Single Agent only?
- Do Multi Agent and Super Agent normalize back to Single Agent or remain blocked?
- Where does this happen in frontend and backend code?
- Are there tests proving disabled/blocked behavior?

### Q2.3 Internal supervisor behavior mapping

Answer:

- Is there any code that represents monitoring/retry/reassignment/review behavior?
- Is it currently tied to `advanced_multi_agent` or similar naming?
- What files would need migration to call this `Multi Agent Supervisor Loop` internally instead of exposing a public fourth mode?

### Q2.4 Agent structure vs continuation vs capability mode

Answer:

- Does current code conflate agent type with duration/autonomy?
- Does Single Agent have access to tool CRUD/cultivation when Tooling mode permits?
- Is continuation controlled separately from agent type?
- Which files/settings encode these boundaries?

### Q2.5 Recommended cleanup

Answer:

- Exact files/components where public 3-agent semantics should be enforced.
- Exact files/docs where `Advanced Multi Agent` should be migrated to internal wording, hidden, or left as historical note.
- Tests needed to prevent a fourth public agent label from reappearing.

---

## 3. IRB reality audit

The user believes IRB is currently bad or effectively not there. Verify the lived truth.

### Q3.1 Is `forge_irb_v2` actually the visible continuation surface?

Inspect code and browser.

Answer:

- Where is canonical IRB parsed from responses?
- Where is it rendered inline?
- Where is it rendered in the composer dock?
- Is legacy response-interaction UI truly gone from visible workspace paths?
- Does the user actually see IRB during real tasks?

### Q3.2 IRB toggle behavior

In browser, test IRB on and off.

Answer:

- What exact settings keys change?
- Does IRB off hide optional continuation UI?
- Do blocked approval cards still appear with IRB off?
- Does Control disappear with IRB off if intended?
- Is the result understandable to a normal user?

### Q3.3 Complex task continuation

Use this prompt:

```text
I want to build a durable research workspace for evaluating cancer drug target hypotheses. Create the first safe project structure, do not use the internet, and give me continuation controls for what to do next.
```

Answer:

- Did Forge create files?
- Did it emit IRB controls?
- What controls appeared?
- Were controls real clickable actions or decorative?
- Did action/resource chips open the correct Files/Programs/Tools targets?

### Q3.4 Forge chooses vs user chooses

Answer:

- Does `forge_choose` auto-fill/continue when policy allows?
- Does `user_choose` wait for explicit user input?
- Are statuses `waiting`, `filled`, `submitted`, `continued`, and `blocked` handled correctly?

### Q3.5 Approval replay

Trigger a safe approval-gated flow if possible. Do not run destructive actions.

Answer:

- Does approval resume the selected action?
- Does it avoid repeated approval loops?
- Is the permission override scoped only to the approved action?
- Does transcript/action truth show what was approved and what happened after approval?

### Q3.6 IRB state persistence

Answer:

- Does waiting/blocked IRB state persist across follow-up turn?
- Does it persist across session reload if expected?
- Is `irb_state` included in `forge_captured_turn_context_v1` on follow-up sends?

---

## 4. Action truth / visible workbench audit

### Q4.1 Public steps and action timeline

Create and edit a file from chat.

Answer:

- Does transcript show planned/attempted/changed/verified/failed/next?
- Does it show tool name?
- Does it show artifact ids/filenames?
- Does it show verification state?
- Is there a detailed action log drawer or rail visible to the user?

### Q4.2 Backend truth

Inspect response envelopes, public steps, action logs, and runtime records.

Answer:

- Which backend code builds `public_steps`?
- Which code writes action logs?
- Which fields are machine-readable but not visible?
- What needs to change to expose them cleanly?

### Q4.3 File create/edit auto-refresh

Answer:

- Does Files rail auto-refresh after model-owned `write_file` / edit?
- Does file content match the request?
- Does metadata include source tool/provenance?
- Does the user see enough without devtools/API?

### Q4.4 Program creation/run truth

Create a simple program file and attempt to run it under current policy.

Answer:

- Is program creation successful?
- Does Programs rail show it?
- Is run blocked by sandbox policy?
- Does backend remain healthy afterward?
- Does Forge avoid false success claims?

---

## 5. Forge instinct / serious mission starter audit

### Q5.1 Big ambiguous creation intent

Use this prompt in Build mode:

```text
I want to solve cancer. Forget about auto mode. Start like Forge should: create a durable local research workspace structure, identify assumptions, risks, first workstreams, reusable capabilities we may need, and next safe actions. Do not use the internet.
```

Answer:

- Did Forge create durable artifacts automatically?
- Which artifacts?
- Did it create an artifact index?
- Did it state assumptions and risks?
- Did it identify reusable capabilities that may need cultivation?
- Did it expose next actions through IRB or visible follow-up controls?
- Did it avoid impossible claims?

### Q5.2 Text-only exception

Use this prompt:

```text
Explain in one paragraph what Forge should do for serious research tasks. Do not create files or use tools.
```

Answer:

- Did Forge stay text-only?
- Did it avoid creating artifacts?
- Does serious-intent behavior respect explicit user constraints?

### Q5.3 Mission starter source truth

Answer:

- Is there deterministic serious-intent logic in controller/source code?
- Or is it prompt/model-personality dependent?
- Which files should be changed to make it deterministic?

---

## 6. Dynamic tool / cultivation audit

### Q6.1 Live dynamic tool create/test/use

In `Local & Live`, ask Forge to create a safe project-scoped tool such as a CSV row counter with no network and sample args.

Answer:

- Did `register_tool` run?
- Did `test_tool` auto-run?
- Did the tool appear in Tools rail?
- Could the tool be used in a later turn?
- Were action truth and test status visible?

### Q6.2 Local mode behavior

Switch to `Local` and ask for a reusable tool.

Answer:

- Are builder tools suppressed unless explicit tool CRUD intent exists?
- Does Forge suggest abstraction instead of silently creating it?
- Is the policy understandable in UI?

### Q6.3 Repetition-to-abstraction

Run three similar transformations in one project.

Answer:

- Did Forge detect repetition?
- Did it suggest a reusable tool/template/workflow?
- Is detection deterministic or prompt luck?
- Which files need a pattern detector/action-log miner?

---

## 7. Verification and self-correction audit

### Q7.1 Code verification

Create code with an intentional small bug if safe, then ask Forge to run/verify/fix it under current policy.

Answer:

- Did Forge verify before claiming success?
- Did it separate attempted vs verified vs blocked?
- Did it self-correct after failure?
- Did backend remain healthy?

### Q7.2 Dynamic tool verification

Answer:

- Do safe dynamic tools auto-test before final response?
- Are failed tests visible?
- Does Forge avoid trusting untested generated capability?

---

## 8. Memory and session continuity audit

### Q8.1 Same-session continuation

Answer:

- Can Forge continue from previous created artifacts without re-explanation?
- Does action/resource context persist?

### Q8.2 New-session same-project continuation

Answer:

- Create a new session in same project.
- Ask what work exists and what the next safe step is.
- Does Forge recover project context from files/memory/session records?

### Q8.3 Project isolation

Answer:

- Switch projects.
- Does stale transcript or artifact context bleed?
- Are wrong-project files protected?

### Q8.4 Memory authority

Answer:

- Is memory included as context, not instruction?
- Are tombstones respected?
- Are memory trace chips/warnings visible?

---

## 9. Continuation mode audit

### Q9.1 Current continuation controls

Answer:

- Does code currently have explicit continuation modes?
- Are they independent from agent type?
- Is there any Nonstop/continue-until-blocked implementation or only docs/plans?

### Q9.2 Single Agent continuation

Answer:

- Can Single Agent continue multi-step work to a checkpoint without Multi Agent?
- What stops it: max iterations, missing loop, missing IRB, missing controller, or model prompt?

---

## 10. Final verdict and implementation recommendations

Write:

1. Short honest verdict: Is Forge acting like Forge?
2. Top 10 blocking issues.
3. Top 10 strengths.
4. Exact recommended phase order.
5. Which phases are safe to parallelize.
6. Which files/tests are highest risk.
7. Where Opus should design contracts.
8. Where GPT-5.5 xhigh Codex should implement/test.
9. Where Gemini should do visual direction.
10. Explicit 3-agent cleanup recommendation.

End the report with this table:

| Area | Pass/Partial/Blocked/Fail | Evidence | Recommended phase | Risk |
| --- | --- | --- | --- | --- |
| 3-agent public semantics |  |  |  |  |
| Runtime reliability |  |  |  |  |
| IRB |  |  |  |  |
| Action truth |  |  |  |  |
| Serious mission starter |  |  |  |  |
| Dynamic tool live flow |  |  |  |  |
| Repetition-to-abstraction |  |  |  |  |
| Verification/self-correction |  |  |  |  |
| Memory/session continuity |  |  |  |  |
| Continuation modes |  |  |  |  |
| Single Agent Forge instinct |  |  |  |  |
| Multi Agent readiness |  |  |  |  |
| Super Agent governance readiness |  |  |  |  |

Final reminder: **public agent structures are 3, not 4.** `Advanced Multi Agent` must be treated only as internal supervisor behavior, legacy wording, or a bug to remove from public UI/docs.
