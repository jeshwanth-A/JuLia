# AGENTS.md — Operating Contract For AI Agents In This Repository

This is the **binding operating contract** for any AI agent working in the JuLia/Forge repository.
It tells you what to read, what rules to follow, and how to keep project truth alive.

---

## Step 0: Before You Touch Anything

Read `GLANCE.md`. It is the canonical project context file. It contains:

- What this project is (an AI workspace platform, not just a chatbot)
- How the full request lifecycle works (turn kernel → orchestrator → agent → tools → persistence → response envelope)
- Where every subsystem lives (with file sizes so you know complexity)
- What every core concept means (response controls, action truth, work items, capability envelopes, confirmation policy, etc.)
- The complete API surface, frontend routes, and deployment topology
- Current working-tree state (what's changed, what's deleted, what's new)

If `GLANCE.md` conflicts with a stale or deleted legacy doc, trust `GLANCE.md` and then verify against the live repo tree.

---

## Core Rule

**Whenever you make a meaningful change, update `GLANCE.md` in the same pass if that change affects project truth.**

This is not optional. This is not aspirational. This is a rule.

---

## What Counts As A Meaningful Change

Update `GLANCE.md` when your change affects any of these:

- Product identity, positioning, or naming
- Repo structure or subsystem ownership
- Runtime architecture, agent model, tool model, or package model
- API routes, WebSocket surfaces, or major frontend routes
- Workspace behavior or major UI surfaces
- Local run commands, install commands, verification commands, or env expectations
- Deployment topology, production paths, or operator workflow
- Status, risks, current working-tree realities, or documentation consolidation
- Sensitive material warnings that future agents should know
- Settings schema, confirmation policy, or capability envelope changes
- Provider/model support changes
- Personalization or collaboration policy changes

---

## How To Maintain GLANCE.md

### Do

- Keep stable baseline facts separate from current local working-tree facts
- Label local WIP clearly — do not present uncommitted changes as shipped truth
- Write so a model with **zero code access** can understand the product, personas, workflows, terminology, architecture, data flow, and current status
- Summarize behavior, structure, and status — do not dump code
- Before referencing a file, verify it exists in the local workspace
- When old docs become stale or deleted, consolidate truth into `GLANCE.md`
- Update file sizes if a module grows or shrinks significantly
- Update the Snapshot section with the current audit date and HEAD

### Do Not

- Include secrets, tokens, private keys, or sensitive file contents
- Reference files that don't exist in the current workspace
- Describe aspirational architecture as current reality
- Make GLANCE.md so terse that a web-only model can't reason about the system
- Make GLANCE.md so verbose that it's a code dump

---

## Minimum Sync Checklist

After a meaningful change, check whether `GLANCE.md` needs updates to any of these sections:

| Section | What It Covers |
| --- | --- |
| `Snapshot` | Audit date, HEAD, working tree state |
| `Part 1: What This Project Actually Is` | Product identity, mental model |
| `Part 2: Who Uses This And What They Experience` | Personas, user journey |
| `Part 3: Core Concepts` | Vocabulary additions or changes |
| `Part 4: How A Request Actually Flows` | Lifecycle changes |
| `Part 5: Architecture In Detail` | Layer stack, repo map, "where to find" table |
| `Part 6: The Agent Model` | Adapters, providers, ReAct loop, model routing |
| `Part 7: The Tool System` | Tool execution, confirmation policy, sandboxing |
| `Part 8: The Settings System` | Settings schema, personalization |
| `Part 9: Frontend Architecture` | Routes, components, hooks |
| `Part 10: Backend API Surface` | Routers, services, middleware |
| `Part 11: The Embedded Engine` | Engine behavior, connection model |
| `Part 12: Marketplace & Economy` | Package lifecycle, financial model |
| `Part 13: Development Workflow` | Commands, verification pipeline, tests |
| `Part 14: Production / Deployment` | Hosting, routing, release model |
| `Part 15: Environment Variables` | Env var additions or changes |
| `Part 16: Naming & Compatibility` | Naming migrations |
| `Part 17: Sensitive Material` | New sensitive files |
| `Part 18: Current Local Working-Tree State` | Changed/deleted/new files |
| `Part 19: Documentation State` | Doc additions or deletions |
| `Part 20: Known Risks And Caveats` | New risks or resolved ones |
| `Quick Reference` | If any common Q&A changes |

---

## Complexity Awareness

These are the highest-complexity modules in the repo. Changes to any of them deserve extra care, extra testing, and an explicit `GLANCE.md` update if behavior changes:

| Module | Size | Why It Matters |
| --- | --- | --- |
| `tools/runtime/tool_manager.py` | 243KB | Every tool execution flows through here |
| `agents/implementations/react/runtime_agent.py` | 170KB | The primary agent brain |
| `dev/backend/services/persistence_service.py` | 167KB | The core storage layer |
| `dev/backend/services/auth_service.py` | 106KB | All auth flows |
| `system/kernel/turn_orchestrator.py` | 100KB | The central nervous system of the runtime |
| `dev/backend/services/personalization_service.py` | 82KB | Preference learning and policy evaluation |
| `system/contracts/` | split package | All system-level contracts and schemas |
| `dev/frontend/src/lib/api.ts` | 78KB | All frontend API calls |
| `dev/backend/services/agent_service.py` | 77KB | Agent orchestration bridge |
| `agents/runtime/agent_manager.py` | 66KB | Agent adapter lifecycle |
| `dev/backend/services/plugin_service.py` | 58KB | Package marketplace |
| `dev/backend/services/runtime_backbone_service.py` | 54KB | Runtime records (files, views, work items, etc.) |
| `dev/backend/services/billing_service.py` | 53KB | Stripe integration |
| `dev/backend/services/connector_service.py` | 50KB | External connector protocol |
| `system/kernel/task_graph_service.py` | 49KB | Task planning and graph execution |

---

## Priority Rule

If a choice must be made between leaving `GLANCE.md` stale and spending a few extra minutes updating it:

**Update `GLANCE.md`.**

---

## For External Agents With No Code Access

If you are an AI model working on this project through a chat interface (e.g., ChatGPT, Claude) and you only have `GLANCE.md` as context:

1. Read it thoroughly before answering questions
2. Trust it over any older docs the user may paste
3. If `GLANCE.md` says something conflicts with the user's description of current state, say so — the user may be ahead of the last audit
4. Use the "Quick Reference" table at the bottom for common questions
5. Use the "Where To Find Specific Things" table to direct users to the right files
6. Remember: Forge is NOT a stateless chatbot — it's a governed workspace with turn continuity, task graphs, response controls, action truth, and durable records

---

*This file and `GLANCE.md` together form the complete agent operating context for the JuLia/Forge repository.*
