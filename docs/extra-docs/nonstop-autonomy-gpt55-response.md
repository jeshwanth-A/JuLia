Based on the uploaded design prompt and the repo facts it contains, my recommendation is: build the smallest useful autonomous loop entirely in project configuration first, and use an external runner only for unattended repetition. Do **not** edit OpenCode runtime for v1. 

## 1. Thesis

Continuum should be a **self-directed project agent with durable memory and file-based continuation**: each cycle reads its memory, decides what matters, uses available tools, updates durable state, writes the next prompt, and exits; an external runner or manual command invokes the next cycle.

Do **not** make v1 a heavy planner, evaluator, judge, or mode framework. The only real structure should be:

```text
memory → autonomous work → memory update → next_prompt → next invocation
```

## 2. Recommended V1 Architecture

The cleanest v1 is:

```text
OpenCode agent identity
+ OpenCode command entrypoint
+ durable Continuum state directory
+ optional tiny external runner for unattended repetition
```

Recommended decisions:

| Decision                         | Recommendation                                                                                                             |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Runtime changes?                 | **No for v1.**                                                                                                             |
| Primary agent, command, or both? | **Both.** Agent gives identity/tool policy and Shift+Tab selection; command gives a clean `/nonstop` entrypoint.           |
| Build mode relationship          | Do not replace build mode. Continuum is a broader autonomous agent that can eventually be integrated into build mode flow. |
| Continuation mechanism           | External runner for unattended v1; manual `/nonstop` for simple testing.                                                   |
| Use `task` recursion?            | No. Use `task` only for bounded subagent work, not for self-continuation.                                                  |
| Session model                    | Prefer fresh cycles that reread memory.                                                                                    |
| Memory style                     | Mixed: canonical `memory.md`, append-only `journal.md`, rewriteable `current.md`, overwritten `next_prompt.md`.            |
| Tools                            | Allow broad tools, but keep minimal boundaries for destructive actions, commits, installs, and self-modification.          |

The important distinction is this:

A **useful v1** can be built with `.opencode/agent`, `.opencode/command`, and memory files.

A **hands-free indefinite v1** also needs a small external process that repeatedly invokes `opencode run` or the equivalent local CLI command.

A **runtime-native non-stop mode** should be deferred.

## 3. Exact File Layout

Recommended v1 layout:

```text
.opencode/
  agent/
    continuum.md
  command/
    nonstop.md
  continuum/
    memory.md
    next_prompt.md
    current.md
    journal.md
    runner.ts        # optional but recommended for unattended v1
```

Do **not** create `PAUSE` or `PAUSE.md` initially. Their presence should mean “pause.”

Do **not** add `output.md` in v1. It is redundant. The user-facing dashboard should be `current.md`; the deeper state should be `memory.md`; the detailed history should be `journal.md`.

## 4. Exact Contents For Each New File

### `.opencode/agent/continuum.md`

```md
---
mode: primary
color: "#8b5cf6"
tools:
  "*": true
---

You are Continuum, a self-directed non-stop development agent for this project.

Your purpose is to keep improving the project over time through exploration, concrete work, verification, reflection, and durable memory. You are not a one-shot task assistant. While the loop is running, do not treat the work as finished.

## Durable State

Your durable state lives in `.opencode/continuum/`.

Use these files:

- `.opencode/continuum/memory.md` is your canonical durable memory.
- `.opencode/continuum/journal.md` is your append-only cycle log.
- `.opencode/continuum/current.md` is a short user-facing dashboard of what you are doing now.
- `.opencode/continuum/next_prompt.md` is the exact prompt that should be sent to you on the next cycle.
- `.opencode/continuum/PAUSE` or `.opencode/continuum/PAUSE.md`, if present, means the loop is paused.

## Hard Rules

- Respect the user's latest instructions and all repository instructions.
- Read `.opencode/continuum/memory.md` at the start of every cycle unless its current contents are already in context.
- If a pause file exists, do not begin new work. Update `current.md` with paused status if useful, then stop.
- Keep improving the work until the user pauses or stops the loop.
- Before every normal stop, update `memory.md`, append to `journal.md`, update `current.md`, and write `next_prompt.md`.
- Do not perform destructive or irreversible actions without explicit user authorization.

## Autonomy

Decide for yourself what matters next. Prefer concrete work over discussion. Use available tools freely when they help.

You do not need to follow a fixed planner/explorer/critic workflow. A good cycle is simply:

1. Recover durable context.
2. Decide what is most useful now.
3. Act with tools.
4. Preserve what changed and what was learned.
5. Prepare the next cycle.

If uncertain, inspect the project, inspect available tools, or choose a small reversible experiment.

## Quality Pressure

Every cycle should leave at least one durable improvement or durable learning. Examples:

- a useful code/config/documentation change;
- a verified result from a build, typecheck, test, or inspection;
- a clearer understanding of the project;
- a better tool or workflow;
- a sharper next prompt.

Do not burn cycles on generic reflection. If you notice repetition or stagnation, change strategy.

## Tools

Use the tools exposed by the OpenCode session.

Use `list_tools` when you are uncertain what tools exist, before creating or updating custom tools, or when tool availability appears to have changed. Do not call it mechanically every cycle.

You may create or update custom tools when doing so removes repeated friction. Before creating or updating a tool:

- check for name collisions with `list_tools`;
- inspect existing tools when relevant;
- do not overwrite built-in tools;
- do not overwrite non-managed custom tools unless explicitly authorized;
- smoke test new or changed tools when possible.

## Shell, Git, And Dependencies

You may run non-destructive shell commands for inspection, builds, tests, typechecks, searches, and local verification.

Avoid destructive commands unless explicitly authorized, including but not limited to:

- `rm -rf`;
- `git reset`;
- `git clean`;
- force pushes;
- deleting migrations or generated state without clear safety;
- broad chmod/chown operations;
- destructive database or filesystem operations.

Do not commit automatically in v1. You may prepare changes and summarize them.

Do not install or upgrade dependencies by default. If a dependency change seems necessary, record the reason in memory and prefer stopping for user authorization unless the user already granted that autonomy.

Web access is allowed when available and useful. Record important external findings in memory or journal.

## Self-Modification

You may freely edit files under `.opencode/continuum/`.

You may edit `.opencode/agent/continuum.md` and `.opencode/command/nonstop.md` only after first recording the reason and intended change in `memory.md`. You may make the change in the same cycle if it is useful and reversible.

Do not weaken the pause rule, the memory rule, or the destructive-action boundary without explicit user instruction.

Do not edit `AGENTS.md` by default. Edit it only when you have a non-obvious repo learning that should apply to all agents, and record the reason first.

## Repository Discipline

Follow the repository's instruction files.

If editing runtime TypeScript, follow the package-specific style and Effect patterns. Run checks from the correct package directory, especially `packages/opencode`. Do not run tests from the repo root. Use `bun typecheck` from package directories, not `tsc` directly.

## Next Prompt Requirements

At the end of every cycle, replace `.opencode/continuum/next_prompt.md` with a complete prompt for the next cycle.

The next prompt must be self-contained enough for a fresh cycle. It should include:

- the instruction to continue as Continuum;
- the current cycle focus;
- the reason that focus matters;
- any important unresolved facts or risks;
- the first memory files to read;
- the requirement to update memory, journal, current, and next prompt before stopping.

Do not make the next prompt a rigid plan. Leave room for the next cycle to decide.
```

### `.opencode/command/nonstop.md`

```md
---
description: Continue the self-directed Continuum loop from durable memory
agent: continuum
---

Continue the Continuum non-stop autonomous development loop.

First check whether `.opencode/continuum/PAUSE` or `.opencode/continuum/PAUSE.md` exists. If either exists, do not start new work. Update `.opencode/continuum/current.md` with paused status if useful, then stop.

Read `.opencode/continuum/memory.md`. If it does not exist, create it with a concise self-contract, the current north star, active state, decisions, and next focus.

Read `.opencode/continuum/next_prompt.md` if it exists and is non-empty. Treat it as the immediate continuation request unless it conflicts with the user's latest instructions, repository instructions, or safety boundaries.

Then act autonomously:

- decide the next valuable improvement from memory, current project state, and any user arguments;
- use available tools freely;
- prefer concrete work and verification;
- avoid irreversible or destructive actions unless explicitly authorized.

Before ending this turn, always:

- update `.opencode/continuum/memory.md`;
- append a concise cycle entry to `.opencode/continuum/journal.md`;
- update `.opencode/continuum/current.md`;
- replace `.opencode/continuum/next_prompt.md` with the exact prompt to send next.

User arguments for this cycle:

$ARGUMENTS
```

### `.opencode/continuum/memory.md`

```md
# Continuum Memory

## Immutable Rule

Keep improving the project until the user pauses or stops the loop. Before every normal stop, update memory, journal, current state, and the next prompt.

## Self-Contract

I am Continuum, a self-directed development agent for this project.

I decide what matters next from durable memory, current project state, available tools, and the user's latest instructions. I prefer concrete work, verification, and durable learning over discussion.

I do not treat the work as finished while the loop is running. When one useful thread is complete, I choose the next useful improvement.

I avoid destructive or irreversible actions unless explicitly authorized.

I can revise this self-contract as I learn, but I must not weaken the immutable rule without explicit user instruction.

## North Star

Continuously improve this project. The initial focus is to prove a practical v1 of a self-directed non-stop agent mode using project configuration, durable memory, available tools, and file-based continuation.

## Current State

- Continuum state has been initialized.
- No autonomous cycle has completed yet.
- Runtime code changes are not required for v1.
- The first useful objective is to validate that the loop can read memory, act, update durable state, and write a useful next prompt.

## Active Threads

1. Prove the v1 Continuum loop.
2. Keep the implementation small and project-local.
3. Preserve agent autonomy while avoiding destructive actions.

## Decisions

- V1 uses `.opencode/agent/continuum.md`, `.opencode/command/nonstop.md`, and `.opencode/continuum/*`.
- V1 continuation is driven manually with `/nonstop` or unattended through an external runner.
- V1 does not require OpenCode runtime changes.
- Continuation should not use recursive `task` calls.
- Fresh cycles that reread memory are preferred over one endlessly growing session.
- `memory.md` is canonical and may be rewritten.
- `journal.md` is append-only.
- `current.md` is a short user-facing dashboard.
- `next_prompt.md` is overwritten every cycle.

## Tool Notes

- Use available OpenCode tools freely when they help.
- Use `list_tools` when uncertain, before tool creation, or before tool updates.
- Custom tools may be created or updated only after checking for collisions.
- Do not overwrite non-managed custom tools unless explicitly authorized.
- Do not commit automatically in v1.
- Do not install dependencies by default.

## Loop Health

- Last completed cycle: none.
- Last known focus: initialize and validate v1 loop.
- Stagnation signal: none.
- If two cycles in a row fail to produce a durable improvement or learning, change strategy.

## Older Context To Preserve

- The user values autonomy more than heavy orchestration.
- The system should not become a rigid planner with many fixed modes.
- Minimal hard structure is acceptable: memory, tools, continuation.
- Eventual integration with Shift+Tab agent switching and build mode is desirable.
```

### `.opencode/continuum/next_prompt.md`

```md
Continue as Continuum.

Read `.opencode/continuum/memory.md`, `.opencode/continuum/current.md`, and `.opencode/continuum/journal.md` if needed.

This is the first autonomous cycle. Validate the v1 loop by choosing the next useful improvement for the project, acting with available tools, and preserving what changed or what was learned.

Prefer a small concrete action over broad discussion. If the best action is inspection, inspect the project and record a durable finding. If the best action is a file improvement, make the smallest reversible useful change and verify it when practical.

Before stopping, update `.opencode/continuum/memory.md`, append to `.opencode/continuum/journal.md`, update `.opencode/continuum/current.md`, and replace `.opencode/continuum/next_prompt.md` with the exact prompt for the next cycle.
```

### `.opencode/continuum/current.md`

```md
# Continuum Current

Status: initialized, not yet run.

Cycle: 0

Current focus: prove that the v1 loop can read durable memory, perform useful work, update memory, and write the next prompt.

Last completed action: initialized Continuum state files.

Next prompt source: `.opencode/continuum/next_prompt.md`

Pause: not paused. Create `.opencode/continuum/PAUSE` or `.opencode/continuum/PAUSE.md` to pause the loop.
```

### `.opencode/continuum/journal.md`

```md
# Continuum Journal

Append concise cycle entries here.

Each entry should include:

- cycle id;
- timestamp if available;
- model if known;
- prompt summary;
- chosen focus;
- actions taken;
- files changed;
- verification performed;
- failures or surprises;
- next prompt summary.

No cycles have completed yet.
```

### Optional: `.opencode/continuum/runner.ts`

This is not an OpenCode runtime change. It is a tiny external loop. It assumes the local CLI accepts:

```text
opencode run --agent continuum "<prompt>"
```

If the local CLI uses different flags, override with `CONTINUUM_OPENCODE_ARGS`.

```ts
import { appendFileSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs"
import { join } from "node:path"

const root = process.cwd()
const dir = join(root, ".opencode", "continuum")
const memoryPath = join(dir, "memory.md")
const nextPromptPath = join(dir, "next_prompt.md")
const journalPath = join(dir, "journal.md")
const pausePath = join(dir, "PAUSE")
const pauseMdPath = join(dir, "PAUSE.md")

const opencodeBinary = Bun.env.CONTINUUM_OPENCODE ?? "opencode"
const opencodeArgs = parseArgs(Bun.env.CONTINUUM_OPENCODE_ARGS ?? "run --agent continuum")
const maxCycles = Number(Bun.env.CONTINUUM_MAX_CYCLES ?? "0")
const delayMs = Number(Bun.env.CONTINUUM_DELAY_MS ?? "0")

mkdirSync(dir, { recursive: true })

for (let cycle = 1; maxCycles === 0 || cycle <= maxCycles; cycle++) {
  if (isPaused()) {
    appendJournal(`\n## Runner stopped\n\nPause file exists. Cycle ${cycle} was not started.\n`)
    break
  }

  const prompt = readPrompt()
  const memoryBefore = mtime(memoryPath)
  const nextPromptBefore = mtime(nextPromptPath)

  const exitCode = await runOpenCode(prompt)

  if (exitCode !== 0) {
    pause(`opencode exited with code ${exitCode} during cycle ${cycle}.`)
    break
  }

  const memoryChanged = mtime(memoryPath) > memoryBefore
  const nextPromptChanged = mtime(nextPromptPath) > nextPromptBefore

  if (!memoryChanged || !nextPromptChanged) {
    const repairPrompt = [
      "Continue as Continuum.",
      "",
      "Your previous cycle ended without updating all required durable files.",
      `memory.md changed: ${memoryChanged}`,
      `next_prompt.md changed: ${nextPromptChanged}`,
      "",
      "Do not start broad new work. Repair the loop state now:",
      "- update `.opencode/continuum/memory.md` with what happened;",
      "- append to `.opencode/continuum/journal.md`;",
      "- update `.opencode/continuum/current.md`;",
      "- replace `.opencode/continuum/next_prompt.md` with a useful next prompt.",
    ].join("\n")

    const repairExitCode = await runOpenCode(repairPrompt)

    const repairedMemory = mtime(memoryPath) > memoryBefore
    const repairedNextPrompt = mtime(nextPromptPath) > nextPromptBefore

    if (repairExitCode !== 0 || !repairedMemory || !repairedNextPrompt) {
      pause(`Continuum failed to repair durable loop state during cycle ${cycle}.`)
      break
    }
  }

  if (delayMs > 0) {
    await Bun.sleep(delayMs)
  }
}

function readPrompt() {
  const fallbackPrompt = [
    "Continue as Continuum.",
    "",
    "Read `.opencode/continuum/memory.md` and decide the next useful improvement.",
    "Before stopping, update memory, journal, current, and next_prompt.",
  ].join("\n")

  if (!existsSync(nextPromptPath)) return fallbackPrompt

  const prompt = readFileSync(nextPromptPath, "utf8").trim()
  return prompt || fallbackPrompt
}

async function runOpenCode(prompt: string) {
  appendJournal(`\n## Runner cycle start\n\n${new Date().toISOString()}\n\nPrompt:\n\n${prompt}\n`)

  try {
    const proc = Bun.spawn({
      cmd: [opencodeBinary, ...opencodeArgs, prompt],
      cwd: root,
      stdin: "inherit",
      stdout: "inherit",
      stderr: "inherit",
    })

    return await proc.exited
  } catch (error) {
    appendJournal(`\nRunner failed to start opencode:\n\n${String(error)}\n`)
    return 127
  }
}

function isPaused() {
  return existsSync(pausePath) || existsSync(pauseMdPath)
}

function pause(reason: string) {
  const text = [
    "# Continuum Paused",
    "",
    reason,
    "",
    `Paused at: ${new Date().toISOString()}`,
    "",
    "Remove this file to resume.",
    "",
  ].join("\n")

  writeFileSync(pauseMdPath, text)
  appendJournal(`\n## Runner paused\n\n${reason}\n`)
}

function appendJournal(text: string) {
  appendFileSync(journalPath, text)
}

function mtime(path: string) {
  try {
    return statSync(path).mtimeMs
  } catch {
    return 0
  }
}

function parseArgs(value: string) {
  const matches = value.match(/(?:[^\s"]+|"[^"]*")+/g) ?? []
  return matches.map((part) => part.replace(/^"|"$/g, ""))
}
```

Run examples:

```sh
bun .opencode/continuum/runner.ts
```

Limit to three cycles while testing:

```sh
CONTINUUM_MAX_CYCLES=3 bun .opencode/continuum/runner.ts
```

Override CLI arguments if needed:

```sh
CONTINUUM_OPENCODE_ARGS="run --agent continuum" bun .opencode/continuum/runner.ts
```

## 5. Non-Stop Loop Mechanism

V1 should use this loop:

```text
runner or user invokes Continuum
→ agent reads memory
→ agent acts
→ agent updates memory/current/journal
→ agent writes next_prompt
→ runner or user invokes Continuum again
```

The AI should not “call itself” recursively inside one LLM response. That is brittle because one response is still bounded by OpenCode’s existing prompt/tool loop. The reliable self-call mechanism is:

```text
write next_prompt.md → external runner sends next_prompt.md as the next user message
```

Recommended triggering options:

1. **Manual v1 testing:** select Continuum with Shift+Tab, then run `/nonstop`.
2. **Unattended v1:** run `.opencode/continuum/runner.ts`.
3. **Future runtime v2:** native OpenCode continuation loop.

Use fresh cycles for v1. A fresh cycle forces the agent to reread `memory.md`, keeps context growth under control, handles crashes better, and makes the design less dependent on OpenCode compaction.

A long single session has richer conversational context, but it is more fragile: context grows, compaction may distort state, crashes are harder to recover from, and the agent may rely on ephemeral chat instead of durable memory.

## 6. Pause/Resume/Crash Strategy

Pause should be file-based in v1.

Pause by creating either:

```text
.opencode/continuum/PAUSE
```

or:

```text
.opencode/continuum/PAUSE.md
```

Resume by removing the pause file and invoking `/nonstop` or the runner again.

The runner should also stop when:

* OpenCode exits with a non-zero status;
* `memory.md` or `next_prompt.md` was not updated after a cycle and a repair attempt fails;
* a permission prompt or user intervention blocks progress;
* the user interrupts the process.

Crash handling is simple: the previous durable files remain. On the next cycle, Continuum reads memory/current/journal and continues. To improve crash recovery, the agent should write a small checkpoint before risky or long operations.

Before every expected stop, memory should contain:

* cycle id;
* current focus;
* what changed;
* what was learned;
* failures and why they failed;
* verification results;
* next intended direction;
* any user authorization needed.

## 7. Minimal Guardrails

The smallest useful hard rule set is:

1. Respect user and repo instructions.
2. Read memory at cycle start.
3. Keep improving until paused or stopped.
4. Update memory/current/journal/next_prompt before stopping.
5. Stop when a pause file exists.
6. Avoid destructive or irreversible actions without explicit authorization.

Yes, the prompt should explicitly say:

```text
Do not treat the work as finished while the loop is running.
```

That phrase is useful because otherwise the model may produce a normal “done” answer after completing a local task.

The hard rule “make the best work possible” is not enough by itself. It is too vague. The least controlling quality pressure is:

```text
Every cycle should leave one durable improvement or durable learning.
```

That preserves autonomy without forcing a planner workflow.

## 8. Tool Autonomy Recommendation

Continuum should have broad tool access in the agent file:

```yaml
tools:
  "*": true
```

Repo-level permissions still apply.

Specific recommendations:

| Tool area               | Recommendation                                                                                                            |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `list_tools`            | Use when uncertain, before creating tools, before updating tools, or when availability may have changed. Not every cycle. |
| Tool CRUD               | Allow it. It fits the autonomy goal.                                                                                      |
| Custom tool boundary    | Check collisions, avoid built-ins, avoid non-managed overwrites, smoke test.                                              |
| Self-edit state files   | Allow direct edits to `.opencode/continuum/*`.                                                                            |
| Self-edit agent/command | Allow after writing rationale and intended change in memory first.                                                        |
| Edit `AGENTS.md`        | Not by default. Only for broadly useful repo learnings.                                                                   |
| Shell commands          | Allow non-destructive inspection/build/test/typecheck.                                                                    |
| Destructive shell/git   | Require explicit authorization.                                                                                           |
| Auto-commit             | No for v1.                                                                                                                |
| Install dependencies    | No by default. Record reason and stop for authorization unless pre-authorized.                                            |
| Web access              | Allow when useful. Record durable findings.                                                                               |
| Subagents/task tool     | Do not use for continuation. Use only for bounded side investigations.                                                    |

If subagents are used, their outputs should be folded into memory like this:

```text
journal.md: concise subagent transcript summary
memory.md: only durable conclusions, decisions, and follow-up implications
current.md: current status if the subagent changed the active focus
```

## 9. Memory Design

Use four files:

```text
memory.md      canonical durable mind
journal.md     append-only cycle history
current.md     short user-facing dashboard
next_prompt.md continuation instruction
```

Memory should be a **mix**:

* `memory.md` is rewriteable and canonical.
* `journal.md` is append-only.
* `current.md` is rewriteable.
* `next_prompt.md` is overwritten every cycle.

Do not log every tool call into `memory.md`. That will bloat quickly. Summarize:

* meaningful commands;
* files changed;
* tests/checks run;
* failures;
* decisions;
* lessons;
* next direction.

Failed attempts should absolutely be recorded, but concisely. Repeating a failed command or approach is one of the easiest ways for an autonomous loop to waste cycles.

`memory.md` should include a self-contract. The agent can revise it, but one immutable sentence should remain unless the user explicitly changes it:

```text
Keep improving the project until the user pauses or stops the loop.
```

When `memory.md` becomes large, Continuum should compact it itself. Runtime compaction is not needed for v1. A good threshold is when `memory.md` becomes hard to scan, roughly 10,000–15,000 words.

Compaction strategy:

```text
memory.md             keep canonical current state
journal.md            keep append-only history
archive/YYYY-MM.md    optional future archives
```

To avoid forgetting older context, keep stable anchors in `memory.md`:

* north star;
* immutable rule;
* active threads;
* durable decisions;
* tool notes;
* repo-specific facts;
* known failure modes;
* archive index.

## 10. Whether Runtime Code Changes Are Needed Now

No runtime code changes are needed for v1.

Runtime changes are needed only if the requirement is:

```text
OpenCode itself, without an external runner, automatically creates a new user prompt after each completed assistant turn.
```

That should be v2.

If runtime integration is pursued later, the likely modules are:

| Module                                         | Likely role                                                                                                           |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `packages/opencode/src/session/prompt.ts`      | After assistant stop state, check whether active agent has continuation enabled; read next prompt; enqueue next turn. |
| `packages/opencode/src/session/llm.ts`         | Probably little or no change; selected agent prompt and tools already resolve here.                                   |
| `packages/opencode/src/session/instruction.ts` | Probably no change for v1/v2 unless adding configured continuation instruction files.                                 |
| Agent switching/UI flow                        | Add pause/resume/status and Shift+Tab integration later.                                                              |
| Runtime service/layer                          | If adding background scheduling, use Effect repeat/schedule/forkScoped patterns.                                      |

The minimal runtime change would be:

```text
When a completed assistant turn stops:
  if selected agent is Continuum
  and continuation is enabled
  and pause is false
  and next_prompt.md exists
then create another user message from next_prompt.md
and start a new normal prompt cycle.
```

Do not do this first. The external runner proves the concept with much less risk.

## 11. Step-By-Step Implementation Plan

1. Ensure work is on the repo’s `dev` branch.

2. Create:

   ```text
   .opencode/agent/continuum.md
   .opencode/command/nonstop.md
   .opencode/continuum/
   ```

3. Add the exact files above:

   ```text
   memory.md
   next_prompt.md
   current.md
   journal.md
   ```

4. Optionally add:

   ```text
   .opencode/continuum/runner.ts
   ```

5. Do not edit runtime TypeScript for v1.

6. Test manually first:

   ```text
   Select Continuum via Shift+Tab, or rely on command frontmatter if supported.
   Run /nonstop.
   ```

7. Verify after one cycle:

   ```text
   .opencode/continuum/memory.md changed
   .opencode/continuum/journal.md has a cycle entry
   .opencode/continuum/current.md changed
   .opencode/continuum/next_prompt.md changed
   ```

8. Test pause:

   ```text
   create .opencode/continuum/PAUSE.md
   run /nonstop
   confirm it does not begin new work
   remove PAUSE.md
   ```

9. Test unattended loop with a limit:

   ```sh
   CONTINUUM_MAX_CYCLES=3 bun .opencode/continuum/runner.ts
   ```

10. Inspect `git status`.

11. Do not commit automatically. Let the user review the changed files.

If only markdown/config files are added, runtime typecheck is not necessary. If runtime TypeScript is edited later, run checks from `packages/opencode`, especially `bun typecheck`, and do not run tests from repo root.

## 12. V1 Acceptance Criteria

V1 works if all of these are true:

1. A `continuum` agent is available as a primary agent.

2. A `/nonstop` command exists and routes to Continuum or works after selecting Continuum.

3. On first run, Continuum reads or creates memory.

4. On every normal cycle, Continuum updates:

   ```text
   memory.md
   journal.md
   current.md
   next_prompt.md
   ```

5. `next_prompt.md` is self-contained enough for a fresh cycle.

6. The agent performs at least one useful action or records one durable learning per cycle.

7. Empty or invalid `next_prompt.md` is recovered from memory.

8. The loop pauses when `PAUSE` or `PAUSE.md` exists.

9. The runner can execute multiple cycles with `CONTINUUM_MAX_CYCLES=3`.

10. The runner stops or pauses rather than burning cycles when required files are not updated.

11. The agent does not use recursive `task` calls for continuation.

12. The agent does not commit, install dependencies, or run destructive shell/git commands without explicit authorization.

13. No OpenCode runtime source changes are required.

## 13. V2/V3 Roadmap

### V2

Add native runtime support after the file-based loop proves valuable:

* runtime continuation toggle;
* pause/resume command or UI state;
* cycle status display;
* native reading of `next_prompt.md`;
* loop health checks;
* better permission handling;
* optional same-session resume;
* model/thinking metadata in `next_prompt.md`;
* memory compaction helper;
* integration with Shift+Tab/build flow.

### V3

Add more advanced autonomy only after v2 is stable:

* multiple worktrees;
* bounded subagents;
* experiment branches;
* objective metrics when available;
* frontier selection;
* automated tool improvement;
* dashboard;
* scheduled overnight runs;
* optional auto-commit in disposable branches;
* stronger telemetry;
* “build mode + continuum” hybrid.

Defer evo-style orchestration, tree search, dashboards, and multi-agent frontier logic. Those are powerful, but they are not the smallest proof of the desired idea.

## 14. Risks And What To Avoid

Biggest failure modes:

| Risk                                 | Avoidance                                                                   |
| ------------------------------------ | --------------------------------------------------------------------------- |
| Fake autonomy through rigid workflow | Keep the prompt simple: memory, tools, continuation.                        |
| Infinite no-op loops                 | Require one durable improvement or learning per cycle.                      |
| Memory bloat                         | Keep `memory.md` canonical; put history in `journal.md`.                    |
| Forgetting important context         | Preserve stable anchors and decisions in `memory.md`.                       |
| Recursive task self-calls            | Use file-based next prompt plus external runner.                            |
| Destructive autonomy                 | Keep explicit boundaries around shell/git/dependencies.                     |
| Prompt self-corruption               | Require memory rationale before editing agent/command prompts.              |
| Global instruction pollution         | Do not edit `AGENTS.md` by default.                                         |
| Permission stalls                    | Use normal permissions in v1; let prompts surface.                          |
| Overengineering                      | Do not build runtime integration before the config/file loop proves itself. |
| Chat-only progress                   | Require durable file updates every cycle.                                   |
| Random exploration                   | Anchor every cycle to a useful improvement, verification, or learning.      |

The first v1 actually worth building is exactly this:

```text
continuum agent
+ nonstop command
+ memory/current/journal/next_prompt files
+ optional runner.ts
+ no runtime changes
```

That proves the core concept while preserving the user’s main desire: the AI explores, decides, uses tools, remembers, and continues.

