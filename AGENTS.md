# AGENTS.md — Operating Contract For JuLia

This is the binding contract for agents working in `JuLia/`.

## glance.md

**`glance.md`** (this folder’s root) is the living context file. Claude Code loads it with the line below as soon as you read a file in `JuLia/`; other agents, read it first. Update it in the same pass when this repo’s truth moves.

@glance.md

**“audit glance”** → follow § Audit in [`../workspace/skills/glancing.md`](../workspace/skills/glancing.md).

**Extras** (do not replace `glance.md`):

| Extra | When |
| --- | --- |
| [`workspace/docs/mysituation.md`](../workspace/docs/mysituation.md) | Life / house strategy (workspace file; only if asked/attached) |
| workspace [`glance.md`](../glance.md) | Host / CLIProxy / ports |
| `harness/fora/glance.md` | Fora harness only |
| `harness/fora/reports/AGENTS.md` + `harness/fora/reports/glance.md` | Drain Fora session-feedback reports: verify still there, fix, delete only if fixed |
| `harness/foracli/glance.md` | Fora CLI harness only |
| `harness/forge_test/glance.md` | forge_test harness only |
| `agent/forge/glance.md` | Forge agent only |
| `engine/opencode/glance.md` | Engine only |
| [`workspace/tools/server-hub/glance.md`](../workspace/tools/server-hub/glance.md) | Hub start/stop |

## Step 0

Read `glance.md` first. Then any extras the task needs. If `glance.md` conflicts with stale docs under `extra/` or `hopeofjulia.md`, trust `glance.md`, then verify the live tree.

## Core rule

Meaningful change → update `glance.md` in the same pass. If you only changed Fora, Forge, or the engine, update **that instance’s** `glance.md` too.

## What counts as meaningful

Identity/naming · the three-folder map · host letter / complete wires · ports · run commands · UI Dev/Fora labels · stack picker · **no import across harness / agent / engine**.

## How to maintain glance.md

**Do:** stable vs labeled WIP · zero-code-access prose · verify paths · refresh Snapshot.

**Do not:** secrets · cite missing files · describe unmoved trees as moved · dump `extra/reports`.

## Sync checklist

| Section | Covers |
| --- | --- |
| Snapshot | Date, run commands, latest fact |
| Part 1–3 | Identity, users, letters |
| Part 4–5 | Flow, folder map, ports |
| Workflow / env | Commands and env names |
| Risks / Quick Reference | Leftovers, caveats |

## Priority

Stale glance vs a few minutes of update → **update glance.md.**
