# Hope Of Memory

This document captures the implemented memory model in JuLia / Forge as of Phase 11 of `extra/plans/forge-memory-system-plan.md`, plus the remaining aspirations that are deliberately still future work. It explains how memory should feel to the user, how it behaves inside the runtime now, and why it matters for Forge as a governed workspace.

Forge memory should not feel like a mysterious black box. It should feel like the workspace understands what is happening, keeps the right continuity, and lets the user inspect or correct what matters.

The core phrase is:

```text
remember the work, not the noise
```

## Current Implementation Snapshot

The local Forge memory system is implemented through Phase 11. The active path is no longer a prompt helper or embedded-engine summary. Forge persists saved context notes, durable memories, structured summaries, tombstones, candidates, compaction jobs, and assembly traces behind `MemoryService`; compiles turn context through `MemoryContextBuilder`; and injects memory into the ReAct prompt as quoted, untrusted context with recorded provenance.

The current user-facing surfaces are:

- saved context notes under assistant responses
- composer Memory read scope: `Current Session`, `Current Project`, and `All Projects`
- `/compact` for Forge-owned session/project compaction
- trace-backed `Memory used` chips
- Memory Manager at `/memory` and the centered `?panel=memory` overlay
- Memory Debug trace inspection when trace data is available

The current verification gate is `python dev/scripts/verify.py --only-forge-memory-gate`, also exposed through `python dev/scripts/dev.py forge-memory-gate` and `make forge-memory-gate`. The latest recorded gate passed backend memory tests, scoped lint/compile checks, focused frontend memory tests, and frontend typecheck.

## The Goal

Memory makes Forge better at continuing work without making it creepy, noisy, or unpredictable.

Forge now remembers through governed records:

- the project it is working inside
- the instructions that should guide the work
- the response style the user prefers
- the active session and its compacted history
- saved context notes attached to important responses
- durable project facts and preferences
- useful summaries of long-running work

Forge does not treat every sentence as a permanent fact. It preserves continuity, extracts useful memory carefully, and keeps provenance so the user can understand where a memory came from.

## What Memory Is Not

Memory is not a random dump of all chats.

Memory is not global by default.

Memory is not a hidden authority that overrides user intent, project instructions, safety, permissions, or tool policy.

Memory is not the same thing as a follow-up message. A saved follow-up is context attached to the conversation. It may later influence summaries or durable memories, but it should not be treated as a submitted chat message unless the user sends it.

## The Human Model

The user should be able to think about memory like this:

- Workspace instructions tell Forge how to behave everywhere.
- Project instructions tell Forge how to behave in this project.
- Response style tells Forge how detailed or concise to be.
- Saved context notes are notes attached to specific assistant responses.
- Current Session, Current Project, and All Projects control what Forge may read.
- New saved context belongs to the current project.
- Compacting summarizes old work so the session can continue cleanly.
- The Memory manager lets the user inspect and fix durable memories.

That is enough. The user should not need to understand internal stores, prompt builders, compaction windows, embeddings, or extraction policies to trust the behavior.

## Memory Is An Operating Layer

Forge memory is not one store and is not a prompt hack.

It is a governed context pipeline with clear layers:

- hot session context for what is happening now
- durable project-owned memory for stable facts, rules, and preferences
- summaries for compacted long-running work
- artifact retrieval for files, docs, code, and tool outputs
- audit history for what Forge did and why

The storage can evolve. Local development currently uses profile/file-backed storage under `user/profiles/local/forge_memory/v1` or `JULIA_MEMORY_STATE_ROOT`. A production-grade deployment may eventually use PostgreSQL, pgvector, Redis, and a specialized vector/search tier if needed. The user-facing contract should not depend on those details.

## Read Scope Vs Write Scope

The composer Memory control is a read scope.

```text
Current Session -> read this active session context and summaries
Current Project -> read this project memory plus this session context
All Projects -> read durable memories across projects
```

The composer Memory control is not a write destination.

New saved follow-up context writes to the current project, attached to the current session and assistant message. This keeps writing predictable. The user does not accidentally create all-project memory just because they temporarily wanted Forge to read across projects.

## Instructions Are Separate From Memory

Workspace and project instructions are not controlled by the Memory dropdown.

They are behavior guidance. They should apply every turn.

Project instructions are more specific than workspace instructions, so they should win when the two conflict.

Example:

```text
Workspace instruction: prefer concise answers.
Project instruction: for this project, explain security-sensitive changes in detail.
Result: this project gets detailed security explanations.
```

## Response Style

Response style is not just a visual option. It is an answer policy.

The UI should explain it plainly:

```text
Controls how Forge is instructed to answer.
```

The implementation may use a system prompt or collaboration policy internally, but the user-facing language should stay simple.

## Saved Follow-Up Context

After an assistant response, the user can add a follow-up or save context under that response.

Saved context notes now:

- remain visibly attached to the assistant message
- support edit, save, cancel, and delete
- preserve order relative to the conversation
- be included in compacted summaries as context notes
- be available to the memory process with provenance
- not appear as a submitted user message unless the user sends it

This lets the user add important missing context without immediately triggering an AI turn.

## Durable Memory

Durable memories are stronger than saved context notes.

A durable memory is a project-owned fact, preference, rule, or useful observation that Forge can reuse later.

Durable memories have:

- project ownership
- source/provenance
- creation time and update time
- confidence or reason when extracted automatically
- edit/delete support
- safe prompt formatting

All Projects should read durable memories across projects. It should not read every raw saved follow-up note from every project, because that would be noisy and surprising.

Durable memory should be retrieved by type and scope first, then by relevance. Not everything needs embeddings. Explicit project rules, profile fields, response policy, and instructions should be fetched deterministically before semantic search is considered.

## Summaries And Compacting

Compaction means turning old context into a shorter summary.

Forge compacting is Forge-owned. The embedded engine may have its own summarization, but that is not the authoritative memory path for Forge chat.

Current compaction:

- keeps recent turns available
- summarizes older turns
- preserves saved context notes as notes, not fake messages
- persists summaries across reloads and backend restarts
- stays scoped to the current project/session
- is transparent enough that the user can understand why Forge remembers something

The `/compact` command compacts the active Forge session memory.

Auto compact uses the same Forge-owned memory path when context gets old or too large.

## Automatic Memory Extraction

Forge now has the memory process beyond manual saved notes.

The memory process can look at submitted chat, saved context, tool results, and summaries to extract useful durable memories.

Extraction is conservative. It prefers project facts, stable user preferences, recurring constraints, and explicit corrections. It does not turn every casual sentence into a permanent memory.

Good extraction examples:

- The user repeatedly says they prefer minimal diffs.
- A project has a fixed verification command.
- A project must avoid client-side secrets.
- The user corrects Forge about a recurring naming rule.

Bad extraction examples:

- A one-off mood comment.
- A temporary instruction for a single turn.
- A guess made by Forge.
- A tool result with uncertain or failed status.

## Memory Manager

The Memory Manager has started small.

It lets the user:

- view project memories
- view all-project readable durable memories
- edit incorrect memories
- delete stale memories
- see where a memory came from
- inspect useful summaries if needed

It should not become a huge separate product before the core behavior works.

## Safety And Trust

Memory text is user-authored or system-derived context. It is not higher authority than runtime policy.

Saved instructions, memories, summaries, and context notes must not override:

- safety policy
- capability envelopes
- confirmation policy
- access scope
- tool permissions
- developer/system instructions
- current explicit user intent

Prompt formatting should make that boundary clear.

Deletion must also be trustworthy. When the user deletes or forgets a memory, Forge should stop using it immediately and keep only the minimum tombstone needed to prevent the same memory from being recreated from old chat, summaries, or extraction jobs.

Memory should be observable. Forge should be able to explain why a memory was saved, why it was used, why another memory was excluded, and what scope was active for that turn.

## Evaluation

Memory quality is tested, not assumed.

Forge measures and gates:

- whether memory improves grounded follow-up quality
- whether project scope leaks ever happen
- whether deleted memories stay deleted
- whether summaries preserve decisions, corrections, files, and open tasks
- whether extraction avoids secrets, guesses, one-off moods, and temporary instructions
- whether memory adds acceptable latency and token cost

Phase 10 added the repeatable memory gate for isolation, deletion, privacy, prompt-injection wrapping, compaction, extraction, tombstones, assembly traces, and Memory Manager controls.

## Remaining Aspirations

The implemented local memory system does not mean every memory ambition is finished. Remaining future work includes production-grade data-tier migration, richer searchable retrieval infrastructure, marketplace memory packages, multi-agent memory sharing, advanced analytics dashboards, and larger offline quality datasets. Those are not required for the current single-agent Forge memory contract.

The best memory system is not the one that stores the most. It is the one that improves work continuity while remaining inspectable, scoped, and correct.

## What Good Feels Like

Good memory feels like this:

- Forge remembers the project without being told again.
- Forge keeps the active task coherent after many turns.
- Forge does not leak random context from unrelated projects.
- Forge uses saved notes naturally but does not pretend they were sent messages.
- Forge can compact old work and still continue correctly.
- Forge lets the user inspect and fix what it remembers.
- Forge's memory improves quality without making the workspace unpredictable.

## North Star

Forge is not trying to remember everything.

Forge is trying to remember the right things, at the right scope, with the right provenance, in a way the user can control.
