# Locked Decisions

Decisions Jashu and Forge locked in. Do not relitigate without the creator.

## Product / Architecture

- **Forge letter server (`host_letter_v1`)** — standalone, `POST /v1/letter`, separate codecs in Fora / Forge / forge_test, HTTP only, no shared Python. SHIPPED.
- **Options panel** — Don't Stop, Max Tool Hops, Max Pulses, Max Tree Nodes: QueryOptionsPanel → `host_context` → letter `world` → `decide` / `activate`. SHIPPED.
- **Creator continuity on letter briefs** — `CREATOR_HOME_BLOCK` / `creator_block` packed into prompts. SHIPPED.

## Process

- Live files on disk are source of truth over session context or chat history.
- Creator memory: distilled index in `ourmemory.md`; details in `creator/memory/about/*`; raw Q&A mirrors in `creator/memory/chat-log/*`. No secrets in markdown.
- When product truth changes, update `GLANCE.md` (and `AGENTS.md`) in the same pass.

## Active direction

- **Durable Forge runtimes** — persist run trees inside the agent so restarts resume the same `runtime_id` tree; context stays in Fora. IN PROGRESS.
