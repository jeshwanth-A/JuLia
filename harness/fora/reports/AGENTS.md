# AGENTS.md — Fora session reports

## glance.md

**`glance.md`** in this folder is this inbox’s context. Extras (do not replace `glance.md`):

| Extra | When |
| --- | --- |
| [`../glance.md`](../glance.md) | Any Fora code change while fixing a report |
| [`../../glance.md`](../../glance.md) | Fix crosses Forge or the engine |

## Step 0

Read `glance.md` first. Then the extras the task needs. If `glance.md` conflicts with stale docs, trust `glance.md`, then verify the live tree.

## Why you are here

This folder is **not** a new agent. It is a pile of Dev feedback files. Jashu files them from the Fora session heading. You are an existing agent asked to work the pile.

## Issue loop (binding)

For each `inbox/*.md` report **except** `inbox/README.md`:

1. **Read** the note and the attached session.
2. **See if it is still there.** Reproduce against the live tree (and the running app when the report is about UI). Do not trust the transcript alone.
3. **If it is gone** (already fixed, or cannot be found after an honest check): **delete that report file.** Do not invent a fix.
4. **If it is still there:** fix it in the real product (`harness/fora`, or Forge/engine if the report is about those). Verify the fix.
5. **If the fix holds:** **delete that report file.**
6. **If you cannot reproduce or cannot finish the fix:** **leave the file.** Say what you tried.

Never delete a report because it is inconvenient. Delete only when the issue is gone or you proved the fix.

## Core rule

Meaningful change to *this inbox* (how reports are filed, where they live, this loop) → update this folder’s `glance.md` in the same pass. A Fora product fix → also update [`../glance.md`](../glance.md).

## What counts

Inbox path · report file shape · Dev **feedback** button · `POST /api/dev/session-reports` · this verify-fix-delete loop.

## How to maintain glance.md

**Do:** say where reports live, how they are filed, how an agent should drain them.

**Do not:** secrets · paste full transcripts into glance · treat leftover `report_generator.py` as this inbox.

## Sync checklist

| Section | Covers |
| --- | --- |
| Snapshot | Date, inbox path, latest fact |
| What this is | Files, not an agent |
| Flow | File → verify → fix → delete |
| Map | inbox vs leftover manufacturing code |

## Priority

Stale glance vs a few minutes of update → **update glance.md.**
