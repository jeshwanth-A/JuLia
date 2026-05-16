# Codex Nightly Dynamic Tools Authority Security

Run date: 2026-05-05

## Inventory Counts Observed

Live runtime probe against a fresh `ToolManager` observed:

| Surface | Count |
| --- | ---: |
| Built-in catalog rows | 75 |
| `get_tool_schemas(include_hidden=True)` | 75 |
| Normal visible/model-facing schemas | 66 |
| Local mode without explicit dynamic-tool intent | 62 |
| Local mode with explicit dynamic-tool intent | 66 |
| Reserved OpenCode kernel primitive names | 18 |

Authority class counts:

| Class | Built-in count | Normal model-facing count |
| --- | ---: | ---: |
| `locked_base` | 7 | 7 |
| `forge_domain` | 36 | 36 |
| `gated_risky` | 23 | 23 |
| `compatibility_hidden` | 8 | 0 |
| `deprecated_remove` | 1 | 0 |

Local mode suppresses `register_tool`, `update_tool`, `delete_tool`, and `test_tool` unless explicit dynamic-tool CRUD intent is present.

## Threat / Edge-Case Checklist

- Reserved-name shadowing: covered for locked base, Forge domain, gated risky, compatibility hidden, deprecated, and OpenCode primitive names.
- Cross-project dynamic tool access: covered through `/api/tools` list/update/test/delete.
- User/project ownership enforcement: covered by project access checks and direct tool scoping regressions.
- Hidden compatibility aliases: covered by authority Phase 2/3/6 packs.
- OpenCode primitive leakage: covered by Phase 4 proxy filtering and Phase 6 model-facing exposure tests.
- Secret ref storage: covered by public `tool.json` / private `secrets.json` assertions.
- Tool-scoped secret env injection: covered with two dynamic tools proving no cross-tool secret env bleed.
- Network disabled by default: covered with a socket probe returning the sandbox denial.
- Filesystem writes limited to allowed scope: covered with allowed `os.open` inside scope and blocked `os.open` / `os.remove` outside scope.
- Dangerous handler process execution: covered by blocked `subprocess.run`.
- Update/delete/test stale or wrong-scope behavior: covered by cross-project API negative tests.
- Dynamic builder visibility: covered by Phase 6 Local mode schema tests.
- `include_hidden` compatibility inventory: covered by Phase 2/3/6 tests and the fresh inventory probe.

## Tests Added

Added `dev/tests/test_dynamic_tool_authority_security.py` with 15 adversarial tests:

- Public API rejects reserved dynamic tool names including `read_file`, `write_file`, `run_script`, `web_search`, compatibility aliases, deprecated aliases, and OpenCode primitive names.
- Project A cannot list/update/test/delete Project B's dynamic tool.
- Public dynamic tool definitions contain secret refs but not raw secret values.
- Secret environment variables are injected only for the dynamic tool being executed.
- Dynamic handler network access is disabled by default.
- Python sandbox blocks low-level `os.open`, `os.remove`, and `subprocess.run` bypasses while preserving allowed-scope writes.
- Tool execution action logs redact sensitive argument fields in summaries, stored payloads, and failure error strings when the error includes a sensitive argument value.

## Implementation Changes

- `system/kernel/sandbox.py`
  - Hardened the Python sandbox wrapper by guarding low-level `os.open`, remove/unlink, rename/replace, mkdir/rmdir, and chdir paths against the existing allowed-path roots.
  - Blocked handler process escapes through `os.system`, `os.popen`, `os.spawn*`, `os.startfile`, and common `subprocess` entrypoints.
  - Kept network default-off behavior intact.

- `tools/runtime/tool_audit.py`
  - Sanitizes sensitive fields before writing tool execution `input_summary` and `input_payload` into action logs.
  - Redacts sensitive argument values from stored tool execution error strings.

- `dev/tests/test_dynamic_tool_authority_security.py`
  - New focused authority/security regression pack.

No frontend files or API route contracts were changed, so no frontend tests, typecheck, browser smoke, or OpenAPI export were required.

## Commands And Results

Diagnostic run:

- `python -m pytest dev/tests/test_dynamic_tool_authority_security.py -q`
  - Interrupted after most tests passed because the first audit test helper used the default global action-log store and hung on local state. The helper was made hermetic with a temp `ContextStore`.
- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_dynamic_tool_authority_security.py -x -vv`
  - Reproduced the same hang at the audit test before the helper fix.

Final verification:

- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_dynamic_tool_authority_security.py -q`
  - `15 passed, 5 warnings`
- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py -q`
  - `17 passed, 5 warnings`
- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_direct_agent_tool_scoping.py -q`
  - `2 passed, 5 warnings`
- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_dynamic_tools.py dev/tests/test_dynamic_tool_authority_security.py dev/tests/test_project_scoping.py::test_dynamic_tools_are_isolated_per_project_and_keep_builtins dev/tests/test_project_scoping.py::test_tool_manager_access_scope_enforces_project_boundary dev/tests/test_agent_crud_tools.py::test_update_and_delete_dynamic_tools_roundtrip dev/tests/test_tool_manager_structure.py::test_register_vision_tool_registers_dynamic_tool -q`
  - `25 passed, 5 warnings`
- `$env:JULIA_AUTOSTART_OPENCODE='0'; python -m pytest dev/tests/test_tool_authority_phase6_agent_exposure.py -q`
  - `8 passed, 5 warnings`
- `python -m py_compile system\kernel\sandbox.py tools\runtime\tool_audit.py dev\tests\test_dynamic_tool_authority_security.py`
  - Passed
- `python -m ruff check system\kernel\sandbox.py tools\runtime\tool_audit.py dev\tests\test_dynamic_tool_authority_security.py`
  - `All checks passed!`
- Runtime inventory probe
  - `builtins_total 75`
  - `full_schema_total 75`
  - `normal_visible_model_total 66`
  - `local_without_dynamic_builder_total 62`
  - `local_with_explicit_dynamic_builder_total 66`
  - `kernel_primitive_reserved 18`

## Remaining Risks

- The Python sandbox is still a lightweight process wrapper, not an OS container or VM. It now blocks more common Python-level filesystem/process bypasses, but it should still be treated as trusted-local only unless moved behind stronger isolation.
- Historical Phase 0-8 tool-authority reports intentionally preserve their old 74/65 counts. Use `GLANCE.md`, the dynamic-tools row, and this report for current 75/66 truth.
- This pass did not run a live browser Tools-rail smoke because no frontend files changed and the security assertions are covered through direct API/runtime tests.
- OpenCode kernel bridge replacement remains deferred until Forge scope, confirmation, persistence, and audit semantics can be preserved.

## Recommended Follow-Up

Add a second sandbox hardening pass that evaluates import/module escape paths, symlink behavior, child-process inheritance on non-Python languages, and whether dynamic Python handlers should move to a real OS/container isolation boundary.

## DONE

- Added adversarial dynamic-tool authority/security tests.
- Hardened Python dynamic-handler sandbox filesystem/process boundaries.
- Redacted sensitive tool execution log payloads.
- Redacted sensitive argument values from tool execution error logs.
- Created this report and synced `GLANCE.md`.

## VERIFIED

- 75/66 inventory truth observed directly.
- Required authority, direct scoping, dynamic tool, and model-facing exposure packs pass.
- Scoped Python compile and ruff pass.

## REMAINING

- Historical reports keep historical counts by design.
- Browser smoke and frontend gates were not run because no frontend surface changed.

## RECOMMENDED NEXT TASK

Run a deeper sandbox isolation design pass focused on OS-level containment for dynamic Python handlers.
