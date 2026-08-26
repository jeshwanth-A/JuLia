# OpenCode engine — Definitive Project Context

> Provider / complete server. Not Fora. Not Forge. Not a harness.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-08-24 |
| Folder | `JuLia/engine/opencode/` |
| Kind | engine |
| Listen | **4096** (`JULIA_OPENCODE_PORT`) |
| Primary run | `bun run serve.ts` from this folder |
| Latest change | OpenRouter whitelist is `stealth/ox-alpha` only. `/provider/chat` sends `reasoning: {enabled, effort}`. APICallErrors now surface the real upstream status (e.g. 429) + `metadata.raw` / remedy hint instead of a flattened 400. Default `timeoutSeconds` is still 300 (max 600). |

## Part 1: What This Actually Is

Catalog + auth + **one completion**. `POST /provider/chat`. `GET /global/health`. `GET /provider`.

Not an agent. Do not use OpenCode’s own session/agent loop as Forge. Fora does not call this for turns.

## Part 5: Map

| Path | What |
| --- | --- |
| `serve.ts` | Listen |
| `src/server/routes/provider.ts` | `/provider/chat` |
| `MANIFEST.json` | Supervisor start |

## Environment Variables

`JULIA_OPENCODE_PORT`, `OPENROUTER_API_KEY` (ox-alpha). Provider tokens stay in engine auth files — never paste them into glance.

## Known Risks

Gemini 3.x (CLIProxy/Antigravity) rejects a `/provider/chat` body whose last message is `assistant`. The route pads `Continue.` or a stub tool result. Forge should still send a completable transcript; this pad is last-ditch.

`stealth/ox-alpha` runs on OpenRouter's free shared upstream pool: bursts of 429 "temporarily rate-limited upstream" are normal and clear in seconds. Callers must retry with backoff (Forge does). The route passes the raw 429 + remedy hint through since the APICallError surfacing change.
