# AGENTS.md — Forge (agent)

## glance.md

**`glance.md`** in this folder is Forge’s context. Claude Code loads it with the line below as soon as you read a file here; other agents, read it first. Extra: [`../../glance.md`](../../glance.md) for the repo map.

@glance.md

## Core rule

Meaningful Forge change → update `glance.md` in the same pass. Replace, don't append: one `Latest change` row, and the commit is the history. Keep it under 2,000 words (`wc -w glance.md`); cut before you add.

## What counts

Letter contract · `runtime_id` · decide loop · node lifecycle · compaction · engine client · listen port · no Fora imports · no tool execution.

## Sync checklist

Snapshot · Part 1 What this is · Part 4 Flow · Part 4b Node lifecycle · Part 5 Map · Environment Variables · Known Risks.
