# Forge Memory Phase 11 Release Notes

- Generated: `2026-04-27`
- Status: `PASS - documentation synchronized`
- Source plan: `extra/plans/forge-memory-system-plan.md`
- Verification source: `extra/reports/forge-memory-phase10-gate-latest.md` (`PASS`, generated `2026-04-26T20:51:38+00:00`)

## Release Summary

Forge memory is implemented locally end to end through Phase 11. The active path is Forge-owned: saved context notes, durable memories, structured summaries, tombstones, candidates, compaction jobs, and assembly traces are stored behind `MemoryService`, compiled by `MemoryContextBuilder`, and injected into ReAct as quoted context rather than authority.

The user-facing memory model is:

- `Current Session` reads the active session context and summaries.
- `Current Project` reads the active project memory plus active session context.
- `All Projects` reads durable all-project memories and does not read raw saved context notes from unrelated projects.
- Saved context writes always attach to the current project, current session, and assistant message.
- `/compact` uses Forge memory compaction, not embedded-engine summarization as the authoritative path.
- Memory Manager exposes project memories, all-project memories, saved context notes, summaries, deleted/history records, tombstones, and dev/debug assembly traces.

## API And Contract Notes

The authenticated `/api/memory` router is the active memory API boundary:

- `GET/POST/PATCH/DELETE /api/memory/saved-context-notes`
- `POST /api/memory/remember`
- `POST /api/memory/forget`
- `GET/POST/PATCH/DELETE /api/memory/durable-memories`
- `GET/POST/DELETE /api/memory/summaries`
- `POST /api/memory/compact`
- `GET/POST /api/memory/assembly-traces`
- `GET /api/memory/assembly-traces/{turn_id}`
- `GET /api/memory/tombstones`
- `GET/POST /api/memory/candidates`
- `POST /api/memory/candidates/extract`
- `POST /api/memory/candidates/{candidate_id}/accept`
- `POST /api/memory/candidates/{candidate_id}/reject`
- `POST /api/memory/resolve`

Legacy `/api/agent/memory` is compatibility-only. It bridges to Forge durable memories or saved context notes where safe and no longer defines prompt-critical memory behavior. Embedded-engine provider state and summaries are also non-authoritative for Forge chat memory.

The Phase 0 contract remains the architecture reference for records, ownership, tombstones, privacy, prompt ordering, evaluation, and observability. `GLANCE.md` and this release note are the current status references.

## Verification

The repeatable memory gate is:

```powershell
python dev/scripts/verify.py --only-forge-memory-gate
python dev/scripts/dev.py forge-memory-gate
make forge-memory-gate
```

Latest recorded gate:

- Backend memory phase pack: `23 passed, 5 warnings`
- Scoped memory ruff: passed
- Scoped memory `py_compile`: passed
- Frontend Memory Manager pack: `79 passed`
- Frontend typecheck: passed

The gate covers cross-session/project/user isolation, prompt-injection wrapping, archived/deleted/expired/secret/disabled/low-relevance exclusions, compaction jobs and summaries, conservative extraction and secret redaction, tombstones, assembly trace observability, cross-user API denial, and Memory Manager create/edit/delete controls.

## Known Risks And Boundaries

- Phase 11 is documentation sync only; it intentionally adds no new runtime behavior.
- The current implementation is local WIP on a dirty tree, not a separate production data migration or hosted rollout.
- Local/dev storage remains profile/file-backed under `user/profiles/local/forge_memory/v1` or `JULIA_MEMORY_STATE_ROOT`; PostgreSQL, pgvector, Redis, and specialized search tiers remain future deployment options.
- Vector-first retrieval, marketplace memory packages, multi-agent memory sharing, and advanced analytics are still out of scope.
- The broad beta release gate is separate from the memory gate and has unrelated dirty-tree/provider caveats recorded in `GLANCE.md`.
