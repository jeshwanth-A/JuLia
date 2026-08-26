# Glancing — AGENTS.md + glance.md at a folder root

**Origin:** JuLia pair (contract + living context).  
**Applies to:** any folder that needs durable agent context.  
**Trigger:** glance this, glancing, set up agents/glance, AGENTS.md + glance.md, “keep context current”.

Use this skill when the user points at a folder and wants the pair installed or refreshed.

---

## One sentence

At the **root of that folder**: **`AGENTS.md`** (contract) + **`glance.md`** (living context). Agents read `glance.md` first, then keep it current in the same pass when truth moves.

---

## The pair

| File | Job | Where |
|------|-----|--------|
| `AGENTS.md` | What to read, when to update, do/don’t | Folder root |
| `glance.md` | This folder’s context | Folder root — **always this name** |

`AGENTS.md` **always** names `glance.md`. It may also name **extra** files that folder needs. Extra files do not replace `glance.md`. This workspace does **not** auto-read `docs/mysituation.md`.

Do **not** put `glance.md` under `docs/`. Do **not** use `GLANCE.md` / `workspace.md` / `CONTEXT.md` for new folders.

---

## Resolve the folder

1. Target = the path the user named, else cwd / git root.
2. Detect existing `AGENTS.md` and `glance.md`.
3. Ask only if needed: overwrite vs merge; display name. Default = **merge**.
4. Write **inside that folder**. Do not replace another folder’s pair.

---

## How to install

1. Bootstrap from the tree: README, manifests, entrypoints, scripts, layout. Prefer “unknown / not verified” over fiction.
2. Snapshot from live facts when possible: date, HEAD, dirty/clean, primary run command.
3. Write or merge `AGENTS.md` + `glance.md` at the folder root.
4. Tell the user both paths and the same-pass rule.

### Merge

- **AGENTS exists:** keep project-specific extras; ensure Step 0 reads `glance.md`, extras are listed separately, update rule + sync checklist exist.
- **glance.md exists:** refresh Snapshot if stale; add missing sections only when empty; do not delete large accurate blocks without asking.
- **Only README:** extract identity into `glance.md`; leave README; AGENTS points at `glance.md`.

---

## Write `AGENTS.md`

Keep it short. Must include:

### glance.md

State that `glance.md` is this folder’s context file. List any **extra** files after that.

### Step 0

Read `glance.md` first. Then read any extras this folder needs. If `glance.md` conflicts with stale docs, trust `glance.md`, then verify against the live tree.

### Core rule

Meaningful change → update `glance.md` in the same pass. Update an extra file only when *that* extra’s truth moved.

### What counts as meaningful (for glance.md)

Identity/naming · folder/subsystem map · architecture · APIs/routes/UI surfaces · run/install/verify/env · deploy · status/risks/WIP · settings/capabilities · providers/models.

Trim if the folder is tiny.

### How to maintain glance.md

**Do:** stable baseline vs labeled WIP · write for zero code access · summarize, don’t dump code · verify paths before citing them · consolidate truth here when old docs die · refresh Snapshot on audit.

**Do not:** secrets · missing files · aspirational design as shipped · too terse to reason from · a code dump · a changelog of every historical pass.

### Sync checklist

A table of **this** `glance.md` section names.

### Priority

Stale glance vs a few minutes of update → **update glance.md.**

---

## Write `glance.md`

Scale to the folder. A small tool needs a few sections. A platform can grow. Do not clone JuLia’s 20-part book unless the folder is that large.

```markdown
# <Name> — Definitive Project Context

> This folder’s context file. Written so a model with **zero code access**
> can answer almost any question about product, architecture, behavior, and status.
> Agents: read this first, then verify against the live tree.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | YYYY-MM-DD |
| Folder / repo | … |
| Product name | … |
| Branch / HEAD | … |
| Working tree | clean / dirty (one line) |
| Primary run command | … |
| Latest change | one or two real facts — not a history dump |

## How To Read This File

1. **Stable baseline** — what the system is built to be.
2. **Current local snapshot** — what is true in the tree right now, including WIP.
If they conflict, say so.

## Part 1: What This Actually Is
## Part 2: Who Uses This
## Part 3: Core Concepts
## Part 4: How The Main Flow Works
## Part 5: Architecture / Map
## Development Workflow
## Environment Variables   (names + purpose only)
## Current Local Working-Tree State
## Known Risks And Caveats
## Quick Reference
```

Add domain parts only when they exist. Drop empty parts.

**Snapshot rule:** a few live facts + the latest real change. Not a pass-by-pass diary.

---

## After it exists

1. Read `glance.md` (then any extras AGENTS names).
2. Do the work.
3. If this folder’s truth moved, edit `glance.md` in the same pass.
4. Bump Snapshot date / HEAD / dirty line.

---

## Do / Don’t

| Do | Don’t |
| --- | --- |
| `AGENTS.md` + `glance.md` at folder root | Glance living under `docs/` |
| Always name `glance.md` | Invent `GLANCE.md` / `workspace.md` for new folders |
| List extras in AGENTS after glance | Treat extras as a second glance file |
| Merge good existing content | Wipe a working pair |
| Verify paths before citing | Invent features or cite missing files |
| Keep Snapshot short | Secrets, tokens, `.env` values |

---

## Done

- [ ] `AGENTS.md` and `glance.md` at the target folder root
- [ ] AGENTS Step 0 reads `glance.md`
- [ ] Extra files (if any) listed separately in AGENTS
- [ ] Same-pass update rule
- [ ] glance.md has Snapshot + enough parts for this folder
- [ ] No secrets
- [ ] User told both paths

Attach this file (`@work/skills/glancing.md`) and name the folder.
