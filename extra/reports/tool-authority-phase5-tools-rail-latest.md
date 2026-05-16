# Forge Tool Authority Phase 5 Tools Rail Report

Date: 2026-04-30.
Plan: `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.
Phase: 5 - Tools Rail UI Alignment.

## Summary

Phase 5 is implemented locally. The visible Tools rail now follows backend authority metadata instead of opting into hidden inventory.

- Normal rail loads call `listTools` without `includeHidden`.
- The rail applies a second local metadata guard that hides `kernel_primitive`, `compatibility_hidden`, and `deprecated_remove` rows if they ever reach the component.
- Rows show authority badges for `locked_base`, `forge_domain`, `gated_risky`, and `project_package`.
- The rail header shows explainable visible count chips: `Visible`, `Locked`, `Domain`, `Gated`, and `Scoped`.
- `Forge` shows visible Forge-owned built-ins. `All` and project scopes inherit those tools plus scoped project/package additions when present.
- Project scope buttons survive aborted refreshes during workspace project loading.

## Files Changed

- `dev/frontend/src/components/workspace/ToolsTab.tsx`
- `dev/frontend/src/components/workspace/ToolsTab.test.tsx`
- `extra/docs/forge-opencode-execution-kernel.md`
- `extra/plans/forge-tool-authority-opencode-kernel-plan.md`
- `GLANCE.md`

## Local Count Truth

The backend catalog still has 74 Forge built-ins:

| Authority class | Count | Normal Tools rail |
| --- | ---: | --- |
| `locked_base` | 7 | Visible |
| `forge_domain` | 36 | Visible |
| `gated_risky` | 22 | Visible with gated/risk badges |
| `project_package` | 0 | Visible only in All/project scopes when present |
| `compatibility_hidden` | 8 | Hidden |
| `deprecated_remove` | 1 | Hidden |
| `kernel_primitive` | 0 in Forge built-ins; 18 reserved OpenCode primitives | Hidden from normal UI |

Current visible normal rail count is 65: 7 locked + 36 domain + 22 gated. The current local projects have 0 scoped project/package/generated tool additions, so `Forge`, `All`, `beta`, and `test 3` all show 65 visible tools.

## Browser Verification

Verification used an isolated local dev pair because the pre-existing backend listener on port `8000` was not answering API calls:

- Backend: `http://localhost:8010`
- Frontend: `http://127.0.0.1:3010/workspace`

Observed in the in-app browser:

- Page title: `Workspace | Forge`
- Tools rail opened successfully.
- `Forge`, `All`, `beta`, and `test 3` each showed `Visible 65`, `Locked 7`, `Domain 36`, and `Gated 22`.
- Exact visible tool IDs included `read_file`, `generate_image`, and `run_script`.
- Exact hidden IDs `bash`, `list_files`, `register_vision_tool`, `apply_patch`, and `websearch` were not present in visible rows.
- Searching `bash` showed `Visible 0`.
- Browser console errors: 0.

## Commands Run

```powershell
npm test -- src/components/workspace/ToolsTab.test.tsx --pool=threads --poolOptions.threads.singleThread=true
npm run typecheck
```

Results:

- `ToolsTab.test.tsx`: 2 passed.
- Frontend typecheck: passed.

## Out Of Scope

- No new tool creation UI.
- No Store/package redesign.
- No agent prompt/tool schema exposure changes.
- No OpenCode upstream pull.
- No raw kernel primitive exposure.
- No browser-direct engine calls.
