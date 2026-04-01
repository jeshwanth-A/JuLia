# JuLia GPT-5.4 Pro Research Brief

Status: Draft for external research
Owner: JuLia core team
Mode: Browser ChatGPT research handoff

---

## 0) Purpose

Use this brief with ChatGPT GPT-5.4 Pro extended thinking to research the current JuLia runtime gaps and propose a practical implementation plan.

This is not a generic brainstorming prompt.
It is a targeted architecture and product-behavior review for JuLia.

---

## 1) Attach These Files

Give ChatGPT these files as context:

- `extra/docs/julia.md`
- this file: `extra/plans/gpt54-research-brief.md`

Optional but useful if needed later:

- `README.md`
- any relevant screenshots of the current UI

---

## 2) Fill These Before Sending

Replace the placeholders below before sending to ChatGPT.

- Current branch or build label: `<fill>`
- Main product goal for this phase: `<fill>`
- What JuLia should feel like to the user in one sentence: `<fill>`
- Top 3 frustrations right now:
  1. `<fill>`
  2. `<fill>`
  3. `<fill>`
- What is already working well:
  1. `<fill>`
  2. `<fill>`
  3. `<fill>`
- What level of autonomy you want from the agent:
  - `<conservative | balanced | proactive>`
- What actions must always require confirmation:
  1. `<fill>`
  2. `<fill>`
  3. `<fill>`

---

## 3) Current Problems To Research

Treat the following as real observed product/runtime issues in JuLia.

### Problem A - Agent identity is weak

The runtime can behave like a generic assistant instead of clearly acting as JuLia.

Observed concern:

- it does not strongly understand what JuLia is
- it does not strongly understand what JuLia can do unless explicitly asked
- it may wait for precise instructions instead of taking the next reasonable action

### Problem B - Capability exists in code, but exposure is uneven

JuLia has system-level capabilities and tool/runtime authority, but not every capability is surfaced cleanly through agent tools or UI.

Observed concern:

- permissions may be broad, but missing tool/API exposure still blocks actual use
- views/runtime behavior exists, but view CRUD is not exposed as clearly as tools and visions
- vision behavior, file behavior, and view behavior are easy to confuse

### Problem C - Vision vs file vs view mental model is muddy

Observed concern:

- a file created by the agent is not automatically a vision asset
- a vision preview overlay in UI is not the same thing as a runtime `view`
- users can think something was "created" in Visions when it was only written as a file

### Problem D - Tooling surface is not obvious enough

Observed concern:

- the agent can read/write files and run sandboxed scripts, but this may not be obvious in UX or prompting
- the system may lack a strong capability manifest that the agent sees every turn

### Problem E - Output promotion is inconsistent

Observed concern:

- if the agent creates something like `love.pdf`, users may expect it to appear in Visions
- there is no clear policy for when normal files should stay files vs become vision/context assets

---

## 4) Exact Questions For ChatGPT

Ask ChatGPT to answer all of the following clearly and practically.

### A. Identity and behavior

1. How should JuLia define the agent's identity so it consistently behaves as JuLia rather than as a generic assistant?
2. What should the system prompt, capability prompt, and runtime context include so the agent knows what it can do without being explicitly reminded each time?
3. How do we make the agent more usefully proactive without making it reckless or annoying?
4. What should JuLia's "default initiative policy" be?

### B. Capability model and exposure

5. Given a system with broad permissions, what is the best architecture pattern for separating:
   - permission
   - tool exposure
   - UI exposure
   - confirmation policy
6. What is the best way to represent a live capability matrix for JuLia so both agent and user understand what actions are currently possible?
7. How should JuLia decide whether something should be:
   - a system capability
   - an agent tool
   - a backend API
   - a frontend interaction only

### C. Vision vs file vs view model

8. What clean product model should JuLia use to separate:
   - files
   - visions
   - views
   - responses
9. Should JuLia introduce a stronger concept such as `artifact`, `context asset`, or `intent vision` to unify these concepts, or should it keep them separate?
10. What naming model would reduce user confusion the most?

### D. Vision lifecycle and CRUD

11. What should full vision CRUD look like in JuLia?
12. What fields should be editable on a vision asset?
13. Should a normal created file ever be auto-promoted into Visions? If yes, under what rules?
14. Should there be an explicit `promote_to_vision` action? If yes, what should it do?
15. How should PDFs, generated documents, exported models, screenshots, and fetched media be classified?

### E. View lifecycle and UI behavior

16. Is the current concept of UI preview overlay best treated as a viewer for files/visions rather than as a `view`?
17. What should actual view CRUD mean in JuLia if `view` is about model/camera/state?
18. What should be agent-controlled vs user-controlled for views?

### F. Shell and action execution

19. If JuLia already has sandboxed script execution, what is the best UX and architecture to expose this clearly without turning the product into a raw terminal?
20. Should JuLia provide:
   - hidden internal execution only
   - a visible command runner
   - a terminal-like panel
   - a task/action log with execution details
21. How should confirmation, logging, and recovery work for shell-like actions?

### G. Output and user expectations

22. When the agent says it created something, what exact contract should JuLia enforce so users can trust where it went?
23. What should the assistant response include after creating any artifact, file, vision, export, or view change?
24. What should be shown in chat vs context panel vs activity log?

### H. Implementation planning

25. Based on the problems above, what should the implementation order be over the next 3-5 phases?
26. Which changes are prompt-only, which are backend/runtime, which are frontend UX, and which require data model changes?
27. Which parts can be done incrementally with low risk, and which need a deliberate migration?

---

## 5) Output Format Required From ChatGPT

Ask ChatGPT to answer in this format:

1. `Problem framing`
   - restate the real product problem in plain language
2. `Recommended product model`
   - define the clean concepts JuLia should use
3. `Recommended runtime model`
   - define permissions, tools, APIs, confirmation, and storage boundaries
4. `Prompt and behavior strategy`
   - explain how JuLia should make the agent act like JuLia
5. `UX strategy`
   - explain what users should see and how confusion is reduced
6. `Implementation phases`
   - phase-by-phase plan with low-risk order
7. `Tradeoffs and rejected alternatives`
   - explain what not to do and why
8. `Concrete next actions`
   - list the first 5-10 engineering tasks

Also ask it to:

- be opinionated, not generic
- call out ambiguities explicitly
- propose defaults where JuLia should choose one
- separate quick wins from foundational changes
- avoid assuming unknown code that is not stated in the docs

---

## 6) Copy/Paste Prompt For ChatGPT

Use the block below as the actual message.

```text
I am working on a product called JuLia. Read the attached files first:

- extra/docs/julia.md
- extra/plans/gpt54-research-brief.md

Please treat this as a real product/runtime architecture review, not generic brainstorming.

Context for this run:

- Current branch/build: <fill>
- Main product goal for this phase: <fill>
- JuLia should feel like: <fill>
- Top 3 frustrations:
  1. <fill>
  2. <fill>
  3. <fill>
- Already working well:
  1. <fill>
  2. <fill>
  3. <fill>
- Desired autonomy level: <conservative | balanced | proactive>
- Actions that must always require confirmation:
  1. <fill>
  2. <fill>
  3. <fill>

I want you to answer every research question in the brief and give me a practical, opinionated plan.

Important constraints:

- Do not assume JuLia is a generic chatbot.
- Treat identity, capability exposure, files vs visions vs views, proactive behavior, and execution clarity as the core problems.
- If something is ambiguous, explicitly call it out and propose the best default.
- Be concrete enough that I can hand your answer back to my coding agent and implement it.

Required output format:

1. Problem framing
2. Recommended product model
3. Recommended runtime model
4. Prompt and behavior strategy
5. UX strategy
6. Implementation phases
7. Tradeoffs and rejected alternatives
8. Concrete next actions
```

---

## 7) What To Paste Back Here Later

When ChatGPT responds, paste back:

- the full answer if possible
- or at minimum the sections:
  - `Recommended product model`
  - `Recommended runtime model`
  - `Prompt and behavior strategy`
  - `Implementation phases`
  - `Concrete next actions`

Then we can convert it into a JuLia-native execution plan and implement it step by step.
