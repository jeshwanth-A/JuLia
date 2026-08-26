# Ask GPT-5.5 Pro About Non-Stop Self-Directed Auto Agent

This is a single self-contained prompt. Paste the whole `Copy This Prompt` block into ChatGPT GPT-5.5 Pro. Do not attach repo files. The prompt includes the relevant local context, code facts, design goal, and questions.

## Copy This Prompt

```text
You are GPT-5.5 Pro acting as a senior AI agent systems architect and implementation reviewer.

I need your help designing a self-directed, non-stop AI agent mode for an OpenCode/opfocus-style coding agent. You do not have repo access. Everything you need is in this prompt. Do not ask me to upload files. Answer from this document alone, and be concrete enough that a coding assistant can implement your recommendation.

## Core Goal

I do not want a heavily controlled planner with many fixed modes. I want an AI that can explore, decide, use tools, and keep improving work by itself.

The core idea is:

- The AI should be free to explore and take decisions itself.
- The AI can use current tools available in the OpenCode/opfocus session.
- The AI should continue indefinitely until paused/stopped.
- The AI should store durable memory in `memory.md` and always refer back to it.
- The AI should write its own next prompt/query before continuing.
- The runtime, command, or external runner should call it again with that next prompt.
- The goal is not to finish a task. The goal is continuous development: make the best work possible over time through exploration, reflection, tool use, and memory.

I want fewer rules, not more rules. Do not turn this into a rigid Planner/Explorer/Critic/Judge workflow unless you think it is absolutely necessary. The only hard structure I want is memory, tools, and continuation.

The minimal loop I am imagining is:

1. Read `memory.md`.
2. Inspect available tools if needed.
3. Decide what matters next.
4. Use any allowed tools.
5. Append what happened and what was learned to `memory.md`.
6. Write `next_prompt.md`.
7. The runtime calls the agent again with `next_prompt.md`.
8. Repeat until the user pauses/stops it.

## Target Project

The implementation target is `opfocus`, which is an OpenCode-style repo.

Important user intent:

- First make a practical v1 in `opfocus`.
- Eventually integrate with the existing Shift+Tab agent switching / build mode flow.
- Start simple if possible: agent file, command file, memory files, and maybe a simple runner.
- Avoid runtime code changes in v1 if a useful v1 can be built with project config.
- But if runtime changes are truly needed for non-stop behavior, say so clearly.

There was also a Python GUI prototype called Research Sprite. Ignore it for implementation except conceptually. The new target is simpler and closer to OpenCode: one memory file, one next prompt file, available tools, and a non-stop loop.

## Relevant `opfocus` Repo Facts

### Repo-Level Rules

The repo has `AGENTS.md` instructions with these important rules:

- Default branch is `dev`.
- Prefer automation; execute requested actions without confirmation unless blocked by missing info or safety/irreversibility.
- Always use parallel tools when applicable.
- TypeScript style prefers Bun APIs, minimal `try/catch`, type inference, `const`, early returns, no unnecessary destructuring.
- Tests cannot run from repo root. Run from package directories like `packages/opencode`.
- Always run `bun typecheck` from package directories, never `tsc` directly.

The package-specific `packages/opencode/AGENTS.md` adds:

- Use Effect patterns if editing runtime code.
- Do not use `export namespace Foo`; use flat exports plus `export * as Foo from "./foo"`.
- Prefer Effect services over raw platform APIs inside runtime services.
- For background loops/scheduled tasks, use Effect repeat/schedule/forkScoped in layer definitions.

### Built-In OpenCode Concepts

OpenCode supports:

- Built-in tools: `read`, `write`, `edit`, `apply_patch`, `bash`, `grep`, `glob`, `webfetch`, `task`, `skill`, `todowrite`, and more.
- Project custom tools in `.opencode/tools/` or `.opencode/tool/`.
- Project agents in `.opencode/agent/*.md`.
- Project commands in `.opencode/command/*.md`.
- Instruction files loaded into context, especially `AGENTS.md`, `CLAUDE.md`, and deprecated `CONTEXT.md`.
- Tool permissions can be allow/ask/deny through config.
- Tools are enabled by default unless permissions/config disable them.

### Existing `.opencode` Layout In `opfocus`

Observed `.opencode` includes:

```text
.opencode/
  opencode.jsonc
  agent/
    triage.md
    duplicate-pr.md
  command/
    learn.md
    issues.md
    commit.md
    ai-deps.md
    translate.md
    spellcheck.md
    rmslop.md
    changelog.md
  tool/
    github-triage.ts
    github-pr-search.ts
  skills/
    effect/SKILL.md
```

Current `.opencode/opencode.jsonc` roughly:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {},
  "permission": {
    "edit": {
      "packages/opencode/migration/*": "deny",
    },
  },
  "mcp": {},
  "tools": {
    "github-triage": false,
    "github-pr-search": false,
  },
}
```

### Agent File Example

`opfocus/.opencode/agent/triage.md` shows agents are markdown files with frontmatter:

```md
---
mode: primary
hidden: true
model: opencode/gpt-5.4-nano
color: "#44BA81"
tools:
  "*": false
  "github-triage": true
---

You are a triage agent responsible for triaging github issues.

Use your github-triage tool to triage issues.
```

This suggests a `continuum.md` agent can likely be created at `.opencode/agent/continuum.md` with frontmatter such as `mode: primary`, `model`, `color`, and `tools`.

### Command File Example

`opfocus/.opencode/command/learn.md` shows command files are markdown prompt templates:

```md
---
description: Extract non-obvious learnings from session to AGENTS.md files to build codebase understanding
---

Analyze this session and extract non-obvious learnings to add to AGENTS.md files.

... command instructions ...

$ARGUMENTS
```

This suggests a `nonstop.md` command can be created at `.opencode/command/nonstop.md` that starts or continues the autonomous loop.

### Tool System Facts

OpenCode docs say:

- Tools let the LLM perform actions in the codebase.
- Built-in tools include `bash`, `edit`, `write`, `read`, `grep`, `glob`, `lsp`, `apply_patch`, `skill`, `todowrite`, etc.
- `write`, `edit`, and `apply_patch` are controlled by the `edit` permission.
- Custom tools live in `.opencode/tools/` or global config tools.
- Custom tools are TypeScript/JavaScript files and can invoke scripts in any language.
- Tool filename becomes tool name.
- Multiple exports in one tool file become `<filename>_<exportname>` tools.
- Custom tools receive context such as `agent`, `sessionID`, `messageID`, `directory`, and `worktree`.

Example custom tool shape:

```ts
import { tool } from "@opencode-ai/plugin"

export default tool({
  description: "Query the project database",
  args: {
    query: tool.schema.string().describe("SQL query to execute"),
  },
  async execute(args) {
    return `Executed query: ${args.query}`
  },
})
```

### Tool CRUD System In `opfocus`

`opfocus/packages/opencode/src/tool/crud.ts` exposes managed custom tool operations. The important tools are:

- `list_tools`: list every visible OpenCode tool, including built-in, custom, plugin, and MCP tools. Should be used before creating/updating tools to avoid collisions.
- `get_tool`: inspect one tool by id. For editable custom tools, returns source path and contents.
- `create_tool`: create a project/global custom OpenCode tool by writing a TypeScript module under `.opencode/tools`. Built-in ids cannot be overwritten.
- `update_tool`: replace source for an existing managed custom tool. Non-managed files require `force=true`.
- `delete_tool`: delete an existing managed custom tool. Built-in tools are never deleted.
- `test_tool`: run a custom tool with JSON arguments as a smoke test. Built-in tool testing disabled by default unless `allowBuiltin=true`.

Important implementation details:

- Managed tools get a header: `// opfocus-tool-crud:v1`.
- `create_tool` writes to `.opencode/tools/<name>.ts` for project scope or global config tools for global scope.
- Tool names must match `/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/` and cannot contain parent directory traversal.
- `create_tool` validates the source exports a tool and then checks it loads.
- Existing non-managed tool files are not overwritten unless forced.

This means the autonomous agent could potentially improve its own toolset using tool CRUD, if allowed.

### Instruction Loading

`opfocus/packages/opencode/src/session/instruction.ts` has these key behaviors:

- It looks for instruction files named `AGENTS.md`, `CLAUDE.md`, and deprecated `CONTEXT.md`.
- It loads global instruction files and project-level instruction files.
- It also loads configured instruction paths/URLs from config.
- The first project-level match wins so it does not stack every ancestor instruction file.
- When a file is read, nearby instruction files can be attached once per assistant message.

Implication: a root `AGENTS.md` or configured instruction path can inject durable system guidance. But for this autonomous mode, an agent file may be cleaner than changing global `AGENTS.md`.

### Prompt Loop / Session Facts

`opfocus/packages/opencode/src/session/prompt.ts` roughly builds each model turn like this:

- Resolve skills, environment prompt, instruction files, and model messages.
- Compose `system = [...env, ...instructions, ...(skills ? [skills] : [])]`.
- Pass system, messages, tools, model, agent, permission, and session IDs to the model handler.
- Continue the loop while the model returns tool calls or compaction is needed.
- Break when the assistant message has a finished stop state.

Important implication:

- Inside a single prompt, OpenCode already loops tool calls until the model stops.
- But non-stop across many turns likely needs either an external runner or runtime logic that creates another user prompt after a completed assistant turn.

### LLM/System Prompt Facts

`opfocus/packages/opencode/src/session/llm.ts` does these things:

- Uses the selected agent prompt if present, otherwise provider prompt.
- Adds custom system instructions.
- Adds custom system from last user message if present.
- Applies provider/model options and variant/thinking settings.
- Resolves active tools.

Implication: a custom agent prompt can strongly define the behavior without editing runtime code.

### Task Tool Facts

`opfocus/packages/opencode/src/tool/task.ts` exposes a `task` tool with parameters:

```ts
{
  description: string,
  prompt: string,
  subagent_type: string,
  task_id?: string,
  command?: string,
}
```

It can:

- Create a child session for a subagent.
- Resume a previous subagent if `task_id` is supplied.
- Pass prompt parts to that subagent.
- Return the child session id as `task_id` so it can be resumed.

Question: should non-stop self-calling use `task` recursion, or should continuation be an external runner / runtime loop? My suspicion is external runner is safer for v1.

## External References Summarized

### Karpathy `autoresearch`

Core idea:

- Give an AI agent a real LLM training setup.
- Agent modifies `train.py`, trains for 5 minutes, checks whether validation bits-per-byte improved, keeps/discards, repeats overnight.
- Human mainly edits `program.md`, which is a lightweight skill/instruction file.
- Strong design choices: single file to modify, fixed time budget, objective metric, experiment log.

Relevance:

- Shows autonomous research can be driven through markdown instructions and iterative tool use.
- But it is metric/hill-climb oriented, while my goal is more open-ended self-directed work.

### evo-hq/evo

Core idea:

- Plugin for agentic frameworks that optimizes code through experiments.
- Discovers metrics, sets up evaluation, runs experiments in a loop.
- Uses tree search, multiple subagents, worktrees, shared traces, gating, dashboard, frontier selection.

Relevance:

- Shows a robust agent exploration system needs state, logs, failure traces, and a continuation engine.
- But I do not want evo-level orchestration in v1. I want a minimal autonomous memory/tools loop first.

## Design Philosophy To Respect

The most important thing is autonomy.

Do not over-constrain the AI. Do not make a planner with 20 steps. Do not force evaluation tables unless truly needed. The system should feel like:

```text
Here is your memory.
Here are your tools.
Hard rule: keep improving the work.
Decide what to do next.
Before stopping, update memory and write your next prompt.
```

It is acceptable to have minimal guardrails around irreversible/destructive actions, but the answer should avoid paternalistic over-control.

## Candidate V1 Shape

My current best guess is a no-runtime-code-change v1:

```text
opfocus/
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
      PAUSE.md or PAUSE flag maybe optional
```

Possible `continuum.md` concept:

```md
---
mode: primary
model: openai/gpt-5.5
color: "#8b5cf6"
tools:
  "*": true
---

You are Continuum, a self-directed non-stop development agent.

Your durable mind is `.opencode/continuum/memory.md`.
Your available powers are the tools exposed by this OpenCode session.

Hard rule: keep improving the work. Do not treat the work as finished.

On every turn:
1. Read memory if it is not already in context.
2. Decide for yourself what matters next.
3. Use tools as needed.
4. Update memory with what changed, what you learned, and what you intend next.
5. Write `.opencode/continuum/next_prompt.md` with the exact prompt that should be sent to you next.

Prefer concrete work over discussion. If unsure, inspect tools and the project, then continue.
```

Possible `nonstop.md` command concept:

```md
---
description: Continue the self-directed Continuum loop from durable memory
agent: continuum
---

Continue the non-stop autonomous work loop.

Use `.opencode/continuum/memory.md` as your durable memory.
If it does not exist, create it with a short self-contract and initial state.

If `.opencode/continuum/next_prompt.md` exists and contains useful instructions, treat that as the immediate next prompt.
Otherwise decide what to do next from memory and current project state.

Use available tools freely to improve the work.
Before stopping this turn, update memory and write the next prompt to `.opencode/continuum/next_prompt.md`.

$ARGUMENTS
```

But I want you to critique and improve this.

## Questions To Answer

Please answer these directly. If you think some questions collapse into one recommendation, group them, but do not ignore important decisions.

1. What should this system be, in one concise thesis?
2. What is the cleanest v1 architecture in `opfocus`?
3. Can v1 be implemented with only `.opencode/agent`, `.opencode/command`, and memory files, or does it need runtime code changes?
4. If no runtime code changes are needed for v1, what exact files should be created?
5. If runtime code changes are needed, which modules are likely involved and what is the minimal change?
6. Should non-stop mode be a primary agent selectable via Shift+Tab, a command, or both?
7. How should this relate to existing build mode?
8. How should the non-stop loop be triggered in v1?
9. Should continuation be done by an external runner repeatedly invoking `opencode run`, by a command manually invoked repeatedly, by the `task` tool, or by runtime integration?
10. How can the AI call itself without brittle recursion inside one LLM response?
11. Should v1 use one long OpenCode session or fresh cycles that reread memory?
12. What are the tradeoffs between one long session and fresh cycles?
13. Where should `memory.md` live?
14. Where should `next_prompt.md` live?
15. Should there be `journal.md`, `current.md`, or `output.md` in addition to `memory.md`?
16. Should memory be append-only, rewriteable, or a mix?
17. What exact starting contents should `memory.md` have?
18. What exact starting contents should `next_prompt.md` have?
19. What exact prompt should be in `.opencode/agent/continuum.md`?
20. What exact prompt should be in `.opencode/command/nonstop.md`?
21. What should the self-generated next prompt contain every cycle?
22. What is the smallest hard rule set that preserves autonomy but avoids useless loops?
23. Should the prompt explicitly say "never treat the work as finished"?
24. Should the agent be told to use `list_tools` regularly or only when uncertain?
25. Should it be allowed to create/update custom tools using `create_tool` and `update_tool`?
26. If yes, what minimal boundary prevents it from corrupting existing tools?
27. Should it be allowed to edit its own agent prompt and command prompt?
28. If yes, should self-modifications be direct or proposed in memory first?
29. Should it be allowed to edit `AGENTS.md` or only its own `.opencode/continuum/*` files?
30. Should it be allowed to run shell commands freely?
31. What minimal safety boundary should exist for destructive shell/git actions?
32. Should it be allowed to commit automatically?
33. Should it be allowed to install dependencies?
34. Should it be allowed to access the web?
35. Should it use the `task` tool/subagents in v1?
36. If using subagents, how should their outputs be folded into memory?
37. How should pause/stop/resume work in v1?
38. Should pause be a file flag, command, UI state, or runtime state?
39. How should crashes and power loss be handled?
40. What should be written to memory before every possible stop point?
41. What should happen if `memory.md` becomes very large?
42. Should the agent compact/summarize memory itself, or should runtime do it?
43. How can it avoid forgetting older important context?
44. How can it explore creatively without devolving into random low-quality text?
45. Is the hard rule "make the best work possible" enough quality pressure?
46. If some quality pressure is useful, what is the least controlling version?
47. Should the user supply an initial broad north star, or should the agent define one from the first prompt?
48. What initial user query should start the loop?
49. What should happen if `next_prompt.md` is empty or invalid?
50. What should the runtime/runner do if the model produces only text and no tool calls?
51. Should every cycle require a memory update?
52. Should every cycle require a next prompt update?
53. Should every cycle have an id?
54. Should every tool call be logged into memory, or only summarized?
55. Should `memory.md` include failed attempts and why they failed?
56. Should `memory.md` include a self-contract section that the agent can revise?
57. Should there be an immutable sentence or rule that the agent cannot revise?
58. How should it detect loops or stagnation without becoming a rigid planner?
59. Should the prompt say "if stuck, change your own strategy"?
60. Should the agent be able to switch models or thinking levels itself?
61. How should model and thinking settings be configured initially?
62. Should the model used per cycle be recorded?
63. What should the user see as output? `memory.md`, `current.md`, `journal.md`, OpenCode chat, or something else?
64. Should the system ever produce a final answer, or only evolving work files?
65. Should `.opencode/continuum/*` be committed to git or partly ignored?
66. Should non-stop mode be per-project, global, or both?
67. What telemetry/logging is needed to debug it?
68. How should it interact with OpenCode compaction?
69. How should it interact with OpenCode permission prompts?
70. Should non-stop mode run with yolo/allow permissions or normal permissions?
71. What are the biggest failure modes of this design?
72. What is the first v1 that is actually worth building?
73. What should be deferred to v2?
74. What exact acceptance criteria prove v1 works?
75. What exact implementation steps should the coding assistant take in `opfocus`?

## Required Output Format

Please output the following sections:

1. Thesis
2. Recommended V1 Architecture
3. Exact File Layout
4. Exact Contents For Each New File
5. Non-Stop Loop Mechanism
6. Pause/Resume/Crash Strategy
7. Minimal Guardrails
8. Tool Autonomy Recommendation
9. Memory Design
10. Whether Runtime Code Changes Are Needed Now
11. Step-By-Step Implementation Plan
12. V1 Acceptance Criteria
13. V2/V3 Roadmap
14. Risks And What To Avoid

Be practical. Prefer the smallest implementation that proves the idea while preserving the user's main desire: the AI explores and decides for itself.
```

## Notes For Me After GPT-5.5 Answers

Paste GPT-5.5 Pro's response back into the coding assistant conversation. Do not implement until the response is reviewed.

The likely implementation target is:

```text
C:\Users\jeshw\Downloads\dev\opfocus
```

Likely v1 files, if GPT-5.5 agrees:

```text
.opencode/agent/continuum.md
.opencode/command/nonstop.md
.opencode/continuum/memory.md
.opencode/continuum/next_prompt.md
.opencode/continuum/current.md
.opencode/continuum/journal.md
```

If runtime code changes are recommended, remember:

- Follow `opfocus` TypeScript style.
- Do not run tests from repo root.
- Run `bun typecheck` from `packages/opencode` if editing runtime TypeScript.
- Do not commit unless explicitly asked.
