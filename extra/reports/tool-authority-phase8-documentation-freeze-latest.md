# Tool Authority Phase 8 Documentation Freeze

Date: 2026-05-01.
Status: Complete locally.
Plan: `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.

## Scope

Phase 8 is a documentation freeze only. It makes the completed Forge tool-authority/OpenCode-kernel model durable for future agents after the Phase 7 verification gate.

This pass did not change runtime behavior, API schemas, frontend behavior, provider catalog behavior, OpenCode source, browser-direct engine routing, tool implementations, or bridge code.

## Frozen Counts

The behavioral proof remains `extra/reports/tool-authority-verification-latest.md`.

| Surface or class | Count | Final normal exposure |
| --- | ---: | --- |
| Full Forge built-in inventory | 74 | Full/debug/compatibility inventory |
| Normal UI/model-facing set | 65 | Visible in the normal Tools rail and model-facing schemas |
| `locked_base` | 7 | Visible and prompt-visible when scope/tool mode allow |
| `forge_domain` | 36 | Visible and prompt-visible when scope/tool mode allow |
| `gated_risky` | 22 | Visible/prompt-visible only under Forge confirmation policy |
| `compatibility_hidden` | 8 | Hidden from normal UI/search and normal prompts |
| `deprecated_remove` | 1 | Hidden from normal UI/search and normal prompts |
| OpenCode `kernel_primitive` candidates | 18 | Reserved and hidden from normal UI/prompts |
| Global `project_package` tools | 0 | None in the current global catalog; scoped additions remain future/additive |

## Docs Updated

- `GLANCE.md` now states Phase 8 as the latest tool-authority audit and explains the final visible, hidden, model-facing, kernel, compatibility, deprecated, and project-package counts for a web-only reader.
- `extra/docs/forge-opencode-execution-kernel.md` now records the Phase 8 frozen state, exact counts, UI/model-facing contracts, and remaining deferred work.
- `extra/plans/forge-tool-authority-opencode-kernel-plan.md` now marks Phase 8 complete and removes the stale "implement Phase 8 next" handoff.
- `extra/reports/tool-authority-verification-latest.md` now notes that Phase 8 completed after the Phase 7 behavioral proof.
- This report records the final docs-only freeze.

## Remaining Deferred Work

- Compatibility-hidden aliases remain callable by explicit legacy/direct paths where compatibility still requires them; removal needs reference checks, migration notes, and regression proof.
- Raw OpenCode kernel primitives remain reserved and hidden. Any future bridge that replaces a Forge low-level implementation must preserve Forge scope, confirmation, persistence, and audit semantics.
- Dynamic `project_package` tool generation/store redesign remains future work; the current global catalog has zero project-package tools.

## Verification

- Re-read `extra/reports/tool-authority-verification-latest.md` for the Phase 7 behavioral proof and exact counts.
- Re-read `extra/docs/forge-tool-authority-contract.md` for the frozen authority classes and shadowing rules.
- Source-table count probe passed: `FORGE_BUILTIN_AUTHORITY_BY_ID` has 74 entries, with 7 `locked_base`, 36 `forge_domain`, 22 `gated_risky`, 8 `compatibility_hidden`, and 1 `deprecated_remove`; `OPENCODE_KERNEL_PRIMITIVES` has 18 entries; normal visible/model-facing count is 65.
- Stale-handoff grep found no remaining pending or old next-phase handoff wording in the Phase 8 docs set.
- `git diff --check -- GLANCE.md extra/docs/forge-opencode-execution-kernel.md extra/plans/forge-tool-authority-opencode-kernel-plan.md extra/reports/tool-authority-verification-latest.md extra/reports/tool-authority-phase8-documentation-freeze-latest.md` exited 0 for the tracked diff, with only the existing `GLANCE.md` CRLF conversion warning.
- `rg -n "[ \t]+$" GLANCE.md extra/docs/forge-opencode-execution-kernel.md extra/plans/forge-tool-authority-opencode-kernel-plan.md extra/reports/tool-authority-verification-latest.md extra/reports/tool-authority-phase8-documentation-freeze-latest.md` found no trailing whitespace.
