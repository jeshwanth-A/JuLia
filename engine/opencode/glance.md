# OpenCode engine — Definitive Project Context

> Provider / complete server. Not Fora. Not Forge. Not a harness.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-09-16 |
| Folder | `JuLia/engine/opencode/` |
| Kind | engine |
| Listen | **127.0.0.1:4096** (`JULIA_OPENCODE_PORT`; bind host `JULIA_OPENCODE_BIND_HOST`, default loopback, `0.0.0.0` only in the container Dockerfile) |
| Primary run | `bun run serve.ts` from this folder |
| Latest change | **Grok token self-heal (2026-11-05)**: the Grok Build token expires after about 6 h but the provider SDK keeps the one it started with. `serve-secrets.ts` `withGrokTokenRefresh` (used by `getSDK` in `src/provider/provider.ts`) re-reads `auth.json` once when an upstream call carrying that token returns 401, retries the request once with the new token (no loop) and keeps sending the new token afterwards. Other providers' keys are untouched. Tests: `serve-secrets.test.ts`. |
| Latest change | **`/provider/chat` failures (2026-11-04)**: every failure is `{ message }` JSON (`routes/chat-errors.ts`, tests `chat-errors.test.ts`, `chat-route.test.ts`): bad JSON or schema miss 400, unknown provider/model 404, upstream status passed through (unreachable upstream 502), timeout 504, client disconnect 499 and the upstream call is cancelled. A config model without `id` and a models.dev model without `modalities` no longer crash provider state. Typecheck: `bunx tsc --noEmit` (about 1,090 errors, nearly all vendored; `bun-types` is not installed, so `Bun`/`bun:test` show as errors). |
| Latest change | **Secrets by reference (2026-11-04)**: `opencode.json` holds no key values. `cp`/`cliproxyapi`, `gb`/`grok_build`, `th` and `tokenharbor` use `{env:CLIPROXYAPI_API_KEY}`, `{env:GROK_BUILD_SESSION_TOKEN}` and `{env:TOKENHARBOR_API_KEY}`. `serve-secrets.ts` fills any that are unset at start (Grok: first `key` in `~/.grok/auth.json`, or `GROK_BUILD_AUTH_JSON`; CLIProxy: `JULIA_CLIPROXY_API_KEY`, else top-level `api-keys` in `.cli-proxy-api/config.yaml`, else the `sk-dummy` placeholder; Token Harbor: `tokenharbor.env`) and logs only `NAME=set` or `NAME=missing`. `GROK_BUILD_SESSION_TOKEN=missing` means no Grok login: run `grok` to sign in, then restart the engine. |
| Latest change | **Claude 5.5 models in the CLIProxy catalog (2026-10-08)**: `opencode.json` gained `claude-opus-5-5`, `claude-sonnet-5-5` and `claude-haiku-5-5` under both `cp` and `cliproxyapi` (variants low/medium/high/xhigh, default high). Before this, `/provider/chat` answered `ProviderModelNotFoundError` for them and Fora's picker did not list them. The engine reads the file at start, so restart it after editing. **Variant (2026-11-04):** `/provider/chat` accepts an optional `variant` (thinking level); the model's catalog variant options are merged into the provider options (`routes/chat-variant.ts`, test beside it). Missing, `default` or unknown = ignored. |
| Latest change | **Multimodal audio normalization & `@ai-sdk/openai-compatible` routing in `/provider/chat` (2026-09-16)**: `routes/provider.ts` normalizes `audio`/`input_audio`/`file` parts with audio media types. `provider.ts` routes `@ai-sdk/openai-compatible` through `createOpenaiCompatible` and enables audio/image capabilities for `cp`/multimodal models. `transform.ts` preserves audio parts for multimodal models without stripping. `convert-to-openai-compatible-chat-messages.ts` and `convert-to-openai-responses-input.ts` map `audio/*` parts to OpenAI/CLIProxy `input_audio` objects (`data` base64 + `format`) for direct multimodal audio processing on Gemini CLIProxy models. Previous: **Token Harbor Auth & Secret Fallback (2026-09-15)**: `serve.ts` auto-loads `/mnt/data/.cli-proxy-api/tokenharbor.env` if `TOKENHARBOR_API_KEY` is missing in runtime env. |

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

`JULIA_OPENCODE_PORT`, `JULIA_OPENCODE_BIND_HOST` (where the engine listens; not `JULIA_OPENCODE_HOST`, which is where Fora/Forge dial it), `OPENROUTER_API_KEY` (ox-alpha), `TOKENHARBOR_API_KEY` (`opencode.json` refers to it as `{env:TOKENHARBOR_API_KEY}`; `serve-secrets.ts` loads it from `.cli-proxy-api/tokenharbor.env` if unset), `GROK_BUILD_SESSION_TOKEN`, `CLIPROXYAPI_API_KEY` / `JULIA_CLIPROXY_API_KEY` (same loader; see Latest change). The server has no password by default, so keep it on loopback. Provider tokens stay in engine auth files — never paste them into glance.

## Known Risks

Gemini 3.x (CLIProxy/Antigravity) rejects a `/provider/chat` body whose last message is `assistant`. The route pads `Continue.` or a stub tool result. Forge should still send a completable transcript; this pad is last-ditch.

`stealth/ox-alpha` runs on OpenRouter's free shared upstream pool: bursts of 429 "temporarily rate-limited upstream" are normal and clear in seconds. Callers must retry with backoff (Forge does). The route passes the raw 429 + remedy hint through since the APICallError surfacing change.
