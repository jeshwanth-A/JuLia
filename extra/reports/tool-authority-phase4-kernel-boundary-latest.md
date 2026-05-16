# Forge Tool Authority Phase 4 OpenCode Kernel Boundary

Status: Phase 4 complete locally.
Date: 2026-04-30.
Scope: current local workspace only.

This report implements Phase 4 of `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.
It decides the local OpenCode primitive boundary without exposing raw primitives as Forge product tools, without pulling upstream OpenCode changes, and without replacing Forge wrappers before scope, persistence, confirmation, and audit semantics are preserved.

## Boundary Summary

All 18 current local OpenCode primitive candidates remain hidden `kernel_primitive` names. Phase 4 records each primitive in `tools/runtime/tool_authority.py` and keeps Forge-owned product paths authoritative.

| Primitive | Behavior area | Phase 4 decision | Forge owner / path | Bridge status |
| --- | --- | --- | --- | --- |
| `invalid` | Tool error repair | Keep hidden unused | Forge tool validation | Hidden engine marker only |
| `question` | Clarification | Wrap behind Forge domain | `forge_irb_v2`, `/api/agent/irb/actions` | Forge-owned |
| `bash` | Shell execution | Defer | `run_script` | Candidate after sandbox/scope/audit bridge |
| `read` | File read | Defer | `read_file` | Candidate after persistence audit |
| `glob` | File search | Defer | `list_files_v2`, `/api/runtime/files` | Candidate after record mapping |
| `grep` | File search | Defer | `list_files_v2`, `/api/runtime/files` | Candidate after record mapping |
| `edit` | File edit | Defer | `/api/runtime/files/{file_id}/content` | Candidate after patch audit |
| `write` | File write | Defer | `write_file` | Candidate after persistence audit |
| `task` | Agent tasking | Keep hidden unused | `spawn_agent` | Hidden; Forge orchestration owns product behavior |
| `webfetch` | URL fetch | Defer | `read_url` | Candidate after policy/audit bridge |
| `todowrite` | Work tracking | Keep hidden unused | `/api/runtime/work-items` | Hidden; Forge work items own durability |
| `websearch` | Web search | Defer | `web_search` | Candidate after provider/cost/source policy audit |
| `codesearch` | Code search | Defer | `list_files_v2`, `/api/runtime/files` | Candidate after record mapping |
| `skill` | Skill loading | Keep hidden unused | `/api/packages`, `/api/plugins` | Hidden; Forge packages own capability lifecycle |
| `apply_patch` | File patch | Defer | `/api/runtime/files/{file_id}/content` | Candidate after patch audit |
| `lsp` | Language server | Defer | None yet | Experimental flag only |
| `batch` | Batch execution | Defer | None yet | Experimental flag only |
| `plan_exit` | Planning control | Keep hidden unused | `forge_irb_v2`, `/api/agent/irb/actions` | Hidden; Forge IRB owns continuation control |

## Ownership Decisions

- File read remains Forge-owned through `read_file`; OpenCode `read` is a hidden candidate only.
- File write remains Forge-owned through `write_file`; OpenCode `write` is a hidden candidate only.
- File edit and patch behavior remains Forge-owned through `/api/runtime/files/{file_id}/content`; OpenCode `edit` and `apply_patch` are hidden candidates only.
- File/code search remains Forge-owned through `list_files_v2` and `/api/runtime/files`; OpenCode `glob`, `grep`, and `codesearch` are hidden candidates only.
- Shell behavior remains Forge-owned through the gated `run_script` tool; OpenCode `bash` is a hidden candidate only.
- Web fetch/search behavior remains Forge-owned through `read_url` and `web_search`; OpenCode `webfetch` and `websearch` are hidden candidates only.
- Tasking, skill/package lifecycle, work tracking, and plan control remain Forge-owned through IRB, work items, package/plugin APIs, and governed agent/tool paths.

No OpenCode primitive replaces a Forge wrapper in Phase 4. The current Forge wrappers already preserve scope, persistence, confirmation, and audit behavior that the raw engine primitives do not expose as Forge product contracts.

## Runtime Changes

- `tools/runtime/tool_authority.py` now records a canonical `OPENCODE_KERNEL_BOUNDARY_BY_ID` table and helper functions for future bridge work.
- Kernel primitive metadata can identify the Forge owner/replacement target if a primitive appears in a debug/developer payload.
- `dev/backend/routers/opencode_runtime.py` now filters hidden kernel primitive IDs and schemas from proxied `GET /api/runtime/opencode/experimental/tool/ids` and `GET /api/runtime/opencode/experimental/tool` responses.
- The backend proxy still binds authenticated user scope and backend-owned runtime directory/profile root for ordinary engine session/provider paths.

## Verification

Passed:

- `python -m py_compile tools/runtime/tool_authority.py dev/backend/routers/opencode_runtime.py dev/tests/test_tool_authority_phase4_kernel_boundary.py`
- `python -m pytest dev/tests/test_tool_authority_phase4_kernel_boundary.py -q` (`5 passed, 5 warnings`)
- `python -m pytest dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py -q` (`17 passed, 5 warnings`)
- `python -m pytest dev/tests/test_opencode_runtime_isolation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py -q` (`11 passed, 5 warnings`)
- `python -m ruff check tools/runtime/tool_authority.py dev/backend/routers/opencode_runtime.py dev/tests/test_tool_authority_phase4_kernel_boundary.py`

## Phase 4 Gate

Phase 4 is complete because:

- Every current local OpenCode primitive has one explicit boundary decision.
- File read/write/search/shell/patch/web behavior has a named Forge owner.
- No raw OpenCode primitive becomes a public Forge tool or normal browser-visible tool catalog entry.
- Project/package/generated tools still cannot shadow Forge built-ins or OpenCode kernel primitive names.
- No browser-direct engine calls were introduced; product traffic still goes through Forge authority or authenticated `/api/runtime/opencode/*`.

Deferred to later phases:

- Phase 5: Tools rail UI alignment using backend authority metadata.
- Phase 6: model-facing tool exposure alignment.
- Phase 7: full catalog/UI/agent/runtime verification gate.
