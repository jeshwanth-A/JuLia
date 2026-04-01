# JuLia GPT-5.4 Pro Research Pack

Use this file to brief ChatGPT 5.4 Pro before we write the actual implementation plan.

This is not the fix plan. This is the prompt pack for getting sharper design feedback from GPT 5.4 Pro using a small set of high-signal code excerpts.

## Goal

We are fixing JuLia so it stops feeling like a receptionist standing between the user and the system.

Target posture:

- JuLia should feel like the intelligence inhabiting the workspace.
- JuLia should convert vague user intent into a first useful move, first draft, or first vision.
- JuLia should try hard to help before asking for clarification.
- JuLia should reveal tools, policies, and internal product nouns only when they help the user.
- If a needed tool is missing, JuLia should try recovery paths: inspect available tools, search store, register/install/propose a tool, then continue when safe.

## Symptom Examples To Paste First

Paste these exact examples into GPT 5.4 Pro before the code excerpts.

### Example 1: meta identity answer feels like a receptionist

User:

```text
who are you and what can you do
```

Bad answer shape:

```text
I'm JuLia, the local workspace operator for this workspace.

What I can do here:
- Inspect local workspace state
- Read and write files in the workspace
- Create and manage work items, items, files, visions, and saved views
- Generate concept images and concept 3D models
- Inspect model info, set model parameters, export models
- Search for and run stored tests
- Register, update, enable, disable, or delete dynamic tools
- Manage agents, plugins, and some workspace settings
- Capture the current viewport
- Use limited web/research tools when explicitly available through tools

How I work:
- I prefer checking current local state before acting
- I can take direct local actions when your intent is clear
- I stop and ask before destructive, external, or risky actions

Examples:
- "List my tools"
- "Read ./notes.txt"
- "Create a work item for a landing page concept"
- "Generate a chair concept model"
- "Show model info"
- "Export the current model to STL"
- "Find available tests for wall thickness"
- "Save the current view as Isometric"

If you want, I can also give you a quick tour of what exists in this workspace right now.
```

Problem:

- It sounds like a service desk or receptionist.
- It inventories categories instead of expressing agency.
- It leads with boundaries and product nouns instead of helpfulness.

### Example 2: personal question answered like a data policy

User:

```text
That's great julia do you know anything about me ..
```

Bad answer shape:

```text
Only what you tell me in this chat and any durable notes explicitly stored in this workspace/session.

Right now, I should not assume personal details about you unless:
- you shared them here,
- they exist in local workspace records I inspect,
- or you ask me to store them.

So at the moment: I know you're talking to me here, and you prefer calling me "julia."

If you want, I can:
- remember a preference for this session,
- store a durable note like your name, role, or working style,
- or check whether this workspace already has saved notes/items about you.
```

Problem:

- It answers the storage policy, not the human question.
- It feels like CRM software, not intelligence.

### Example 3: vague creative request bounced back to the user

User:

```text
generate an image with it and show
```

Bad answer shape:

```text
What image would you like me to generate? Give me a short prompt, for example:
- "a futuristic red sports car"
- "a cozy cabin in snowy mountains at sunset"
- "a minimalist logo for a bakery"

If you want, I can also choose a default and generate something immediately.
```

Problem:

- It asks the user to do the imaginative work the system should do.
- It treats vagueness as missing form fields instead of raw creative material.

## What To Ask GPT 5.4 Pro

Ask in rounds. Do not dump everything at once.

### Round 1 Prompt

```text
I am redesigning a local agent product called JuLia. I need you to diagnose why it feels like a receptionist instead of the intelligence inhabiting the workspace.

Please reason from the symptom examples first, then from the code snippets I will paste next.

What I want from you in this round:
1. Rank the top 10 root causes of the receptionist feeling.
2. Separate them into prompt wording problems, policy/default problems, and runtime behavior problems.
3. Tell me which 5 loci are highest leverage to change first.
4. Be concrete. Refer to the pasted files and line ranges. Do not give generic AI product advice.
```

### Round 2 Prompt

```text
Now define the target JuLia doctrine.

I want JuLia to:
- feel like the workspace's own intelligence, not a mediator
- turn vague user intent into a first useful move or first vision
- reveal tools and internals only when useful
- recover when a needed tool is missing by checking available tools, searching the store, installing/registering/proposing tools when safe
- answer human/meta questions like a person with understanding, not like a policy document

Give me:
1. 12 product laws for JuLia's behavior
2. 6 anti-laws (things JuLia must stop doing)
3. a decision ladder for ambiguous requests
4. a decision ladder for missing-tool recovery
5. rewritten example answers for:
   - who are you and what can you do
   - do you know anything about me
   - generate an image with it and show
```

### Round 3 Prompt

```text
Now map the doctrine to the code.

Using the snippets I gave you, tell me:
1. which functions should be rewritten vs lightly edited
2. which defaults should change
3. which behavior should move out of prompt wording and into runtime logic
4. how vague-intent handling should change from clarification-first to interpretation-first
5. how tool absence should trigger recovery behavior instead of user-facing deflection

I do not want code yet. I want a concrete implementation design tied to the actual functions and line ranges.
```

### Round 4 Prompt

```text
Now tell me the minimum viable fix versus the full correct fix.

Output two sections only:
1. Minimum patch set that would noticeably change JuLia's behavior quickly
2. Deeper architecture fix that would make the behavior durable and brain-agnostic

For each section, rank the changes by impact and risk.
```

## Code Packs To Give GPT 5.4 Pro

Run these from `C:\Users\jeshw\Downloads\dev` and paste the outputs into ChatGPT in order.

### Pack A: prompt assembly + identity + proactive + output discipline

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/agents/implementations/react/runtime_agent.py'); lines=p.read_text(encoding='utf-8').splitlines(); start,end=1384,1572; [print(f'{i}: {lines[i-1]}') for i in range(start,end+1)]"
```

Why this matters:

- shows how the system prompt is assembled
- shows identity framing
- shows capability ladder
- shows proactive behavior rules
- shows output discipline and ontology

### Pack B: vague-intent detection and clarifier generation

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/agents/implementations/react/runtime_agent.py'); lines=p.read_text(encoding='utf-8').splitlines(); start,end=2838,2879; [print(f'{i}: {lines[i-1]}') for i in range(start,end+1)]"
```

Why this matters:

- this is the strongest current bias toward clarification-first behavior

### Pack C: collaboration policy contract + turn payload + defaults + merge logic

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/system/contracts.py'); lines=p.read_text(encoding='utf-8').splitlines(); start,end=1700,2011; [print(f'{i}: {lines[i-1]}') for i in range(start,end+1)]"
```

Why this matters:

- shows the per-turn behavioral policy model
- shows current defaults like `prefer_infer_over_ask=False`
- shows the turn-scoped personalization payload
- shows merge precedence across system, user, project, and session layers

### Pack D: collaboration policy decision engine

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/system/collaboration/policy_engine.py'); lines=p.read_text(encoding='utf-8').splitlines(); start,end=341,538; [print(f'{i}: {lines[i-1]}') for i in range(start,end+1)]"
```

Why this matters:

- shows the actual ask / infer / execute / present-options logic
- useful for diagnosing why JuLia keeps stopping and asking

### Pack E: personalization injection into the active turn

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/agents/runtime/agent_manager_lifecycle.py'); lines=p.read_text(encoding='utf-8').splitlines(); start,end=330,369; [print(f'{i}: {lines[i-1]}') for i in range(start,end+1)]"
```

Why this matters:

- shows where turn-scoped personalization is injected into the active agent context

### Pack F: store search + dynamic tool registration + create_vision

```bash
python -c "from pathlib import Path; p=Path(r'JuLia/tools/runtime/tool_manager.py'); lines=p.read_text(encoding='utf-8').splitlines(); ranges=[(3474,3526),(4254,4277),(5485,5614)]; [print(f'\\n--- {a}-{b} ---') or [print(f'{i}: {lines[i-1]}') for i in range(a,b+1)] for a,b in ranges]"
```

Why this matters:

- shows that JuLia already has search-store capability
- shows dynamic tool CRUD hooks
- shows `create_vision` durable output path
- useful for asking GPT how missing-tool recovery should behave

## Best Order To Paste Things

Use this order to keep the web chat manageable:

1. symptom examples
2. Round 1 prompt
3. Pack A
4. Pack B
5. Pack C
6. Pack D
7. Pack E
8. Pack F
9. Round 2 prompt
10. Round 3 prompt
11. Round 4 prompt

## What To Bring Back Here

Bring back:

- the ranked root causes
- the 12 product laws
- the anti-laws
- the vague-request decision ladder
- the missing-tool recovery ladder
- the minimum patch set vs deep fix split

That will be enough to write a strong implementation plan next.
