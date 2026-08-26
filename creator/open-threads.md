# Open Threads

Active work list for JuLia / Forge co-development.

Closed in the live tree (do not treat as unsolved):

- Standalone Forge Letter Server (`host_letter_v1`) — Forge `POST /v1/letter`, separate codecs in Fora / Forge / forge_test, HTTP only, no shared Python.
- Options panel — Don't Stop, Max Tool Hops, Max Pulses, Max Tree Nodes: QueryOptionsPanel → `host_context` → letter `world` → `decide` / `activate`.
- Creator continuity on letter briefs — `CREATOR_HOME_BLOCK` / `creator_block` packed into prompts.

## Active

### Durable Forge runtimes

Goal: restart ayina taruvatha same `runtime_id` tree resume avvali; context stays in Fora.

Verified this session (G0):

- `agent/forge/runtime/run_store.py` exists; contains disk persistence (`_save_to_disk` / `_load_from_disk`) and a `default_runtime_root()` helper (`FORGE_RUNTIME_DIR` env → `~/.forge/agent/runtimes`).
- Suspected bug (code-read level): `RunStore.__init__` sets `self._root = None` when caller passes no root AND env var unset — so saves silently skip. Fix candidate: fall back to `default_runtime_root()` in `__init__`.

Unverified (G0 file tools were scoped to `creator/`; needs a session with full repo access):

- Whether anything imports/constructs `RunStore` at all — searches returned zero hits outside continuity docs; if true the module is unwired dead code.
- Actual wiring path from Forge agent loop into RunStore (construct site, runtime_id flow).

Next concrete steps:

1. In a session with repo-wide access: grep for `RunStore` / `run_store` imports; confirm construct sites or absence.
2. Apply `default_runtime_root()` fallback fix in `RunStore.__init__` (or pass explicit root from construct site).
3. Add a persistence smoke test: create tree → new RunStore instance with same root → assert nodes/mail/activations restored.
4. Update `GLANCE.md` once durability is actually wired.
