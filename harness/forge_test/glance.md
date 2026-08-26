# forge_test — Definitive Project Context

> Thin harness for working on Forge. Not Fora UI. Not the agent. Not the engine.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-08-16 |
| Folder | `JuLia/harness/forge_test/` |
| Kind | harness |
| Listen | **7300** |
| Primary run | `python3 __main__.py --host 127.0.0.1 --port 7300` from this folder |
| Hub name | `forge_test` |
| Latest change | UI v6: click a node → center overlay (info + in/out mail). Right rail is the full event order. Drag gutters to resize columns. No agent/engine chrome. |

## Part 1: What This Actually Is

A small host that speaks `host_letter_v1` JSON. Own codec: `letter.py`. Does not import Fora. Does not import Forge as a library for turns — HTTP to the agent URL.

## Part 4: Flow

Top bar: mode, searchable model list, thinking. Stack (agent/engine) is behind **Stack**. The workspace is the tree; reply sits in a bottom dock.

Chat → `POST {agent}/v1/letter` with `mode`, `thinking`, `model_token` in the brief. Forge still forces node completes to `cp/gemini-3.7-flash-high`. Models → `GET {agent}/v1/models`. Cards show codes; activations stay in the right rail.
