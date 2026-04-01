# JuLia Current-State Failure Report

Date: 2026-03-20
Author: OpenCode analysis pass
Scope: Current JuLia runtime/orchestration quality, especially inventory queries, follow-up behavior, tool selection, and the path toward an OpenCode-like orchestrator.

## Purpose

This report explains why JuLia currently feels weak and inconsistent even though the platform already exposes rich runtime primitives.

The goal is not to insult the system. The goal is to give a brutally honest, evidence-backed snapshot of:

- what JuLia is trying to be,
- what is actually happening today,
- why it feels bad in conversation,
- which architectural seams are causing the failures,
- and what must be redesigned so JuLia can become a smooth orchestrator rather than a brittle tool-using chatbot.

## Intended Product Shape

Based on the product docs and the current platform surface, JuLia is trying to become:

- a workspace-native operator, not just a chatbot,
- a governed authority over tools, files, views, work items, visions, and agents,
- a multi-brain platform where different brains can drive the same runtime safely,
- an orchestrator that can inspect the workspace, decide what is needed, ask the user for tool/agent choices when needed, allocate work, execute, and explain the result truthfully.

The docs say this clearly:

- `extra/docs/hopeofjulia.md:13` - JuLia should own state, tools, permissions, memory, and execution truth.
- `extra/docs/hopeofjulia.md:59` - the brain should decide what to do next and how to break work into steps.
- `extra/docs/hopeofjulia.md:100` - attached brains should be able to CRUD agents, tools, visions, files, items, and saved views.
- `extra/docs/julia.md:37` - work items should reference files, visions, tools, actions, and clarifications.
- `extra/docs/julia.md:182` - successful tool execution should imply durable truth surfaces and action logs.

In short: the foundation JuLia wants is correct.

The problem is that the current orchestration layer is not yet worthy of that foundation.

## Executive Summary

JuLia is not failing because it has no primitives. It is failing because the controller/orchestrator layer is weak and because control-plane state leaks into user-plane behavior.

The most important problems are:

1. `list_tools` is lossy by default.
   - The agent gets `count=73` but only the first 20 tool records unless it explicitly asks for more.
   - Follow-up categorization can therefore operate on a 20-item subset while still speaking as if it knows all 73.

2. Follow-up turns do not reliably reuse structured tool truth.
   - JuLia writes work items and steps, but the next turn does not reload that structured observation state in a governed way.
   - Instead it often relies on prose memory or prompt hints.

3. Internal runtime instructions leak into chat.
   - The user should never see raw `<system-reminder>` content such as plan/build mode text.
   - This is a hard boundary violation.

4. Tool/category questions are routed too brittly.
   - Semantically similar prompts like `categorise them`, `tools per category`, `which tool categories are there`, and `how many per each` do not resolve to one consistent operation.
   - Some hit deterministic logic, some hit LLM free-form behavior, some use cached truncated data, and some hallucinate.

5. Tool selection exists only as a prompt hint, not as a real orchestration state machine.
   - The frontend can pass selected tool IDs.
   - The agent prompt can mention them.
   - But there is no real runtime flow like: inspect need -> propose tools -> user chooses -> lock selection -> execute under that selection.

6. Multi-agent orchestration is mostly capability exposure, not controller behavior.
   - JuLia already exposes `spawn_agent`, `switch_agent`, `list_agents`, etc.
   - But the current React orchestrator is still basically a single-loop model/tool runner, not a supervisor with a task graph, child agent lifecycle, parallel lanes, or deterministic merge logic.

That is why JuLia feels worse than an OpenCode-like orchestrator even though it already has more raw capabilities than many simple assistants.

## What I Inspected

I used four kinds of evidence:

1. Product and architecture docs
   - `extra/docs/julia.md`
   - `extra/docs/hopeofjulia.md`

2. Runtime/orchestration code
   - `agents/implementations/react/runtime_agent.py`
   - `tools/runtime/tool_manager.py`
   - `system/kernel/summarized_memory.py`
   - `dev/backend/services/agent_service.py`
   - `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
   - `dev/frontend/src/hooks/useAgent.ts`
   - `dev/engine/src/tool/read.ts`
   - `dev/engine/src/session/prompt/plan.txt`

3. Live runtime inspection of the real tool inventory
   - direct `ToolManager` inspection
   - actual category counts
   - actual behavior of the built-in `list_tools` tool

4. Prompt-level exercises against the current React agent
   - direct queries such as `how many tools do we have`, `categorise them`, and `tools per category`
   - user-provided field transcript showing reminder leakage and follow-up failure

## Live Runtime Facts

### Actual full tool inventory

From the live runtime tool manager, the current full tool surface contains 73 tools.

Actual category counts from the real tool inventory:

| Field: category | Count |
| --- | ---: |
| agent | 40 |
| vision | 14 |
| test | 4 |
| model | 3 |
| execution | 2 |
| store | 2 |
| filesystem | 2 |
| research | 2 |
| design | 2 |
| utility | 1 |
| memory | 1 |

Actual `tool_type` counts from the same inventory:

| Field: tool_type | Count |
| --- | ---: |
| system | 63 |
| vision | 10 |

Actual `interaction_type` counts from the same inventory:

| Field: interaction_type | Count |
| --- | ---: |
| configure | 62 |
| choose | 8 |
| toggle | 3 |

This matters because JuLia sometimes answers category questions with `system`, which is not a `category` at all. It is a `tool_type`.

That means the current system does not robustly distinguish:

- category
- tool type
- interaction type

when users ask vague grouping questions.

### The critical truncation bug

The built-in `list_tools` tool currently returns:

- the full count of tools, but
- only the first `limit` items,
- with a default limit of 20.

Code:

- `tools/runtime/tool_manager.py:3879`-`3883`

Actual behavior from the live tool runtime:

- `count = 73`
- returned `tools` length = 20
- category distribution of that default 20-item subset:
  - agent: 14
  - vision: 4
  - model: 1
  - utility: 1

That subset distribution is exactly the kind of wrong answer JuLia later gives on some follow-up prompts.

## Reproduced Prompt Failures

### 1. User-provided field transcript

Observed from the real product path:

```text
hwo many tools do we have
We have 73 enabled tools in this workspace.

categorise them
From the current tool list, the tools are categorized as:
- agent
- vision
- system
- model
- utility

no i mean tools per category
From the current observed tool list snippet, I can confirm these categories are present:
- agent
- vision
- model
- utility
...
If you want an exact "tools per category" breakdown, I need a fresh category count from the full tool list.

yeah do it
I need a fresh full category breakdown from the current tool list. I can do that, but I need to inspect the full current tool list first to compute exact per-category counts.

... later ...
I’m blocked by the current turn constraints: I’m instructed not to call more tools in this reply...
```

And separately:

```text
<system-reminder>
Your operational mode has changed from plan to build.
...
</system-reminder>
```

What this proves:

- JuLia is leaking internal orchestration text into user-visible output.
- JuLia is not treating `73 total tools` as enough reason to fetch the full inventory immediately for follow-up categorization.
- JuLia narrates its internal constraints instead of just doing the needed next tool call.

### 2. Direct React agent prompt exercise

Direct prompts against the current React agent produced the following behavior:

```text
USER: how many tools do we have
ASSISTANT: There are 73 tools.

USER: categorise them
ASSISTANT: I found 73 tools: apply_saved_view, capture_viewport, create_item, create_vision, create_work_item, delete_agent, delete_file, delete_item, ....

USER: no i mean tools per category
ASSISTANT: Here’s the count by category from the current workspace tool surface:
- agent: 38
- filesystem: 2
- utility: 1
- vision: 15
- model: 5
- test: 4
- execution: 2
- store: 2
- memory: 1
- research: 2
- design: 2
Total: 73

USER: yeah do it
ASSISTANT: Per category:
- agent: 38
- vision: 15
- model: 5
- test: 4
- filesystem: 2
- execution: 2
- store: 2
- research: 2
- design: 2
- utility: 1
- memory: 1
Total: 73

USER: can you categorise how many per each ?
ASSISTANT: There are 73 tools. By category: agent (14), vision (4), model (1), utility (1).
```

Why these outputs are damning:

- `categorise them` did not categorize anything. It listed tool names.
- `tools per category` produced counts that are close to reality but still wrong.
- `can you categorise how many per each ?` produced counts that sum to 20, not 73, because it used the truncated subset returned by the default `list_tools` tool.
- Small wording changes route to different behaviors and different truth surfaces.

### 3. Another direct prompt variant

```text
USER: which tool categories are there
ASSISTANT: Tool categories present in this workspace:
- agent
- design
- execution
- filesystem
- memory
- model
- research
- store
- test
- utility
- vision
11 categories total.
```

This is much closer to the truth.

That means the issue is not that JuLia cannot know the answer. The issue is that semantically similar prompts are not normalized into a single deterministic inventory/categorization flow.

## Root Causes

### 1. `list_tools` has lossy semantics by default

Relevant code:

- `tools/runtime/tool_manager.py:3879`-`3883`
- `agents/implementations/react/runtime_agent.py:1027`-`1085`
- `dev/backend/services/tools_service.py:29`-`33`

What happens:

- The backend tools service returns the full tool list from `manager.list_tools(include_disabled=True)`.
- The agent-side `list_tools` tool returns `{\"count\": len(items), \"tools\": items[:limit]}` with default `limit=20`.
- The count route in the React agent calls `list_tools` with `{}`.
- That means the agent gets `count=73` but only 20 tool records.

Impact:

- Follow-up grouping/categorization can be computed over 20 tools while speaking about 73.
- The same logical resource (`list_tools`) behaves differently depending on which surface is called.
- It becomes easy for the model/controller to speak confidently with incomplete data.

This is one of the most important bugs in the whole system.

### 2. Follow-up state is not a proper structured observation store

Relevant code:

- `system/kernel/summarized_memory.py:30`-`60`
- `dev/backend/services/agent_service.py:302`-`327`
- `dev/frontend/src/hooks/useAgent.ts:346`-`387`
- `dev/frontend/src/hooks/useAgent.ts:682`-`721`

What happens:

- `SummarizedMemory` stores text turns, not authoritative structured observation state.
- `AgentService.query()` writes a work item with steps, tool IDs, and action IDs.
- But the next turn does not reload that work item truth into the agent context in any deterministic way.
- The frontend locally persists messages and steps to localStorage, but `sendQuery()` only sends the new user text plus the current lightweight context.

Impact:

- Follow-up prompts like `categorise them` do not reliably resolve to `use the last full tool inventory result`.
- The runtime has truth, but the next turn often acts like it only has prose memory.
- JuLia feels forgetful even when it technically stored the right data.

This is why JuLia does not feel like a real operator with state continuity.

### 3. Internal reminder/control text leaks into user output

Relevant code:

- `dev/engine/src/tool/read.ts:118`
- `dev/engine/src/tool/read.ts:219`-`220`
- `dev/engine/src/session/prompt/plan.txt:1`-`26`

What happens:

- The engine resolves instruction prompts during read operations.
- If there are active instructions, it appends them into the tool output under `<system-reminder>`.
- The plan prompt itself contains explicit operational instructions like `Plan mode ACTIVE` and `you MUST NOT make edits`.

Impact:

- Raw system control text can surface to the model as tool output.
- In some product paths it is then leaked to the user.
- Users see internal orchestration state, which destroys trust and makes the system look broken.

This is a hard separation bug.

Internal control-plane text must never be renderable as user content.

### 4. Tool selection exists only as a hint, not as a runtime selection flow

Relevant code:

- `dev/frontend/src/components/workspace/AgentChatPanel.tsx:116`-`139`
- `agents/implementations/react/runtime_agent.py:1242`-`1260`

What happens:

- The frontend can parse `#tool` references and pass them as `selected_tool_ids`.
- The React agent includes those IDs in runtime state and tells the model to prefer those tools when appropriate.

What does not happen:

- No deterministic controller actually narrows candidate tools to that set.
- No explicit negotiation phase is created.
- No locked selection state exists after the user chooses.
- No plan/execution graph records `these are the approved tools for this job`.

Impact:

- The feature exists in transport, but not in orchestration.
- The user experience of `JuLia proposes tools -> user selects -> JuLia executes under that selection` is not yet a real system behavior.

This is directly relevant to the workflow you described.

### 5. Multi-intent and follow-up routing is too brittle

Relevant code:

- `agents/implementations/react/runtime_agent.py:927`-`993`
- `agents/implementations/react/runtime_agent.py:995`-`1019`
- `agents/implementations/react/runtime_agent.py:2251`-`2279`

What happens:

- Inventory pre-routing is regex-based.
- Some prompts hit deterministic count/list handlers.
- Some follow-ups hit the cached-inventory helper only if they match narrow tokens.
- Slightly different wording can bypass deterministic handling and fall back to LLM behavior.

Impact:

- `how many tools do we have`
- `categorise them`
- `tools per category`
- `how many per each`
- `which tool categories are there`

are not normalized into one stable operation.

This is why the system produces different answers for essentially the same request.

### 6. The current orchestrator is still basically a single-loop model/tool runner

Relevant code:

- `agents/implementations/react/runtime_agent.py:789`-`921`
- `tools/runtime/tool_manager.py:3825` and related CRUD handlers

What exists:

- JuLia already exposes powerful runtime tools such as:
  - agent management: `spawn_agent`, `list_agents`, `switch_agent`, `update_agent`, `delete_agent`
  - tool management: `list_tools`, `register_tool`, `update_tool`, `delete_tool`, `toggle_tool`
  - file management: `list_files`, `get_file`, `register_file`, `update_file`, `delete_file`
  - view operations: `save_view`, `apply_saved_view`, `update_saved_view`, `update_view_state`

What is missing:

- a real supervisor/executor model,
- subtask graph creation,
- child-agent lifecycle supervision,
- parallel allocation lanes,
- deterministic merge/summarize of child results,
- explicit negotiation phases before execution.

A search through `agents/implementations/react/` does not show a real child-agent or parallel task orchestration layer. The capabilities exist as tools, but the controller does not yet behave like an orchestrator.

Impact:

- JuLia can expose CRUD and spawn primitives, but it does not yet feel like a system that naturally uses them to manage work.
- This is a major reason it feels far from OpenCode.

### 7. The same logical concept is exposed with different semantics across layers

Examples:

- `/api/runtime/tools`-style listing path returns full tool arrays.
- The agent-side `list_tools` tool returns count + truncated list.
- Work item steps are stored durably, but follow-up turns mostly use prompt/memory state instead of authoritative step reload.
- Selected tool IDs cross the frontend/backend boundary, but stop becoming meaningful once they enter the prompt.

Impact:

- JuLia often knows more than the active brain effectively uses.
- The product has truth surfaces, but the controller does not consistently consume them.

This creates a recurring feeling of: `the system should be able to do this, but somehow still acts dumb.`

### 8. Minor but telling polish issue: output encoding quality is inconsistent

Direct prompt exercise produced:

```text
Hi � I�m JuLia.
```

That is not the most important bug, but it is a visible quality defect and contributes to the impression that the system is unstable.

## Why JuLia Feels Worse Than OpenCode

An OpenCode-like system typically keeps these channels separate:

- internal controller state,
- model reasoning state,
- structured tool observations,
- user-visible final response.

JuLia currently lets these channels bleed together.

The result:

- internal instructions appear in user chat,
- tool observations become prose summaries instead of stable state,
- follow-up turns cannot reliably reuse the last authoritative result,
- phrasing differences trigger different truth surfaces,
- the controller stops too early or narrates its own constraints.

So the problem is not simply `the model is bad.`

The problem is that the orchestration contract is not yet strong enough.

## What JuLia Already Has That Is Worth Saving

This is not a blank-slate project. JuLia already has meaningful building blocks:

- rich runtime nouns and truth surfaces (`work_item`, `vision`, `saved_view`, `action_log`)
- action logging and execution truth metadata
- strong CRUD coverage across agents, tools, files, views, visions, and items
- child-agent spawn capability at the tool layer
- selected tool references in the frontend payload
- work item persistence with related tool/action/file/vision IDs
- explicit capability and confirmation vocabulary in the docs

The platform foundation is better than the current conversational experience suggests.

The controller layer is what needs to catch up.

## What Must Exist for JuLia to Feel Smooth

The target is not just `better prompts.` The target is a real orchestration architecture.

JuLia should eventually have a runtime turn state machine like this:

1. Intake
   - parse user request
   - resolve references (`@file`, `#tool`, selected agents, attached views)

2. Clarify or inventory
   - determine what facts are missing
   - run deterministic inventory tools when the answer depends on real counts/state

3. Proposal/selection phase
   - if multiple tools or agents are relevant, show a structured proposal
   - let the user choose or approve
   - persist that choice as governed turn state

4. Planning phase
   - break work into subtasks
   - decide whether they should be handled by tools directly or by child agents
   - create a task graph, not just a loose prose plan

5. Execution phase
   - execute tools or child-agent tasks
   - collect structured observations and action truth
   - update progress deterministically

6. Consolidation phase
   - merge child/tool results
   - create/update work item truth
   - answer the user cleanly

7. Follow-up continuity
   - next turn can reuse the last authoritative observation store, not just prose memory

That is the difference between `assistant with tools` and `workspace-native orchestrator.`

## Recommended Redesign Goals for GPT-5.4 Pro

If this report is handed to GPT-5.4 Pro for solution design, the most valuable questions to solve are these:

### A. Observation state and follow-up continuity

Design a proper turn-state/observation store so that:

- every tool result can be reused in follow-up turns,
- structured truth survives beyond the last assistant prose response,
- the agent can answer `categorise them` by resolving `them` to the last relevant authoritative inventory result.

### B. Inventory tool contract cleanup

Redesign `list_tools` and related inventory tools so that they are never ambiguous.

Options:

- full list by default,
- strict pagination with explicit page metadata,
- or dedicated aggregate tools such as `count_tools_by_category`.

The current count-plus-truncated-items contract should be considered unsafe for orchestration.

### C. Hard channel separation

Create a hard non-renderable boundary between:

- internal runtime/controller state,
- prompt-injection text,
- tool debug/trace payloads,
- and user-visible final responses.

`<system-reminder>` and similar payloads must never leak to users.

### D. Tool selection as a first-class orchestration state

Design the `selected_tool_ids` flow as a real runtime phase, not a hint.

Desired experience:

- JuLia detects the task,
- JuLia proposes candidate tools,
- user selects one or more,
- the selection is persisted and enforced during execution,
- JuLia explains what it will do with those selected tools.

### E. Multi-agent orchestration model

Design how JuLia should:

- spawn child agents,
- inherit permissions safely,
- allocate subtasks in parallel where appropriate,
- monitor child progress,
- collect child outputs,
- merge into one work item/result.

Today the raw tools exist, but the supervisor/controller behavior does not.

### F. Intent normalization and deterministic routing

Design a robust intent layer so that semantically similar prompts map to the same operation.

Examples that should normalize together:

- `categorise them`
- `tools per category`
- `how many per each`
- `which tool categories are there`
- `group tools by type`

This layer should explicitly distinguish:

- category
- tool type
- interaction type

and not let the model mix them casually.

## Bottom Line

JuLia is not bad because it lacks capability.

JuLia is bad today because:

- it often has the right primitives but the wrong controller behavior,
- it stores truth but does not reliably reuse it,
- it exposes internal runtime text to the user,
- and it still behaves more like a prompt-driven tool chatbot than a governed orchestrator.

The good news is that the platform underneath is already substantial.

The right redesign can make JuLia much stronger without throwing away the existing runtime model.

The foundation is there.
The orchestration layer is the part that needs to grow up.
