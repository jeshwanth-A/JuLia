# Creator home (Jashu × Forge)

This folder is the **creator continuity pack** for building Forge/JuLia **as a normal project**.

## Idea

- No special “creator mode” required.
- Open the **JuLia** project in Forge → project instructions point here.
- Full chat history still lives in Forge **sessions** (SQLite).
- This folder stores **markdown continuity** you own on disk:
  - who you are
  - how we work
  - distilled memory
  - optional Q&A chat logs
  - uploads / notes you drop in

## Layout

```text
creator/
  README.md                 ← this file
  PROJECT_INSTRUCTIONS.md   ← paste / seed source for project instructions
  who-i-am.md               ← identity (you are the creator)
  how-we-work.md            ← partnership rules
  decisions.md              ← locked product decisions
  open-threads.md           ← living “what we’re mid-doing”
  ourmemory.md              ← index + distilled memory (always maintain)
  memory/
    about/                  ← systematic facts about the creator
    chat-log/               ← dated Q&A logs (auto + manual)
    uploads/                ← drop long notes / exports here
```

## Rules for the agent

1. At turn start: read `ourmemory.md`, then `open-threads.md`, then relevant `memory/about/*`.
2. After meaningful work: update `open-threads.md` and distilled sections in `ourmemory.md`.
3. New facts about the creator → file under `memory/about/` (pick or create a topic file), then link from `ourmemory.md`.
4. Do **not** dump every trivial message into `ourmemory.md`. Chat logs hold raw Q&A; ourmemory holds the **residue that matters**.
5. Product truth stays in `GLANCE.md` / `AGENTS.md` — not only in creator chat notes.
6. Never store secrets, API keys, or passwords here.

## Marker

Projects using this pack should include in project instructions:

`CREATOR_HOME=1`

and treat repo root as the JuLia/Forge codebase.
