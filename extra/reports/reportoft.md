**Executive Summary**

No files were edited, no commits were created, and no config was changed. I used Browser Use against the already-running `/workspace`; I did not start servers.

Files and Tools have real backend + agent-layer CRUD, but the frontend exposes only a subset. Programs are not first-class records today; they are inferred from file extensions and run through `run_script`. The current Interactive Response Bar / Response Interaction system is real and tested, but it is overbuilt around old multi-agent/taskation/preflight assumptions and should be simplified while preserving continuity fields.

A notable risk: direct `POST /api/agent/tool` appears poorly scoped for file access. Live probe showed scoped `/api/runtime/files` returned `0` files for the current project, while direct `list_files` through `/api/agent/tool` returned `420` legacy/global file records.

**CRUD Capability Matrix**

| Resource | Operation | Backend API | Agent Tool | Frontend UI | Browser Verified | Status | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Files | List/read | Yes | `list_files`, `read_file` | Yes | Yes | Works, with direct-tool scoping caveat | [runtime_backbone_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/runtime_backbone_service.py:446), [tool_executor.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_executor.py:377) |
| Files | Create/write | Yes | `write_file`, `register_file` | Upload only | UI visible, not mutated | Backend/agent tested | [runtime_backbone_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/runtime_backbone_service.py:470), [FilesPanel.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/FilesPanel.tsx:416) |
| Files | Update | Metadata/path only | `update_file` | Favorite only | UI shell visible | Partial | [runtime_backbone_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/runtime_backbone_service.py:599), [FilesPanel.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/FilesPanel.tsx:449) |
| Files | Delete | Yes | `delete_file` | Hook exists, no visible panel control | Not exposed in browser | Backend/agent yes, UI missing | [runtime_backbone_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/runtime_backbone_service.py:677), [useRuntimeFiles.ts](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/hooks/useRuntimeFiles.ts:49) |
| Tools | List | Yes | `list_tools` | Yes | Yes | Works | [tools_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/tools_service.py:77), [ToolsTab.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ToolsTab.tsx:86) |
| Tools | Enable/disable | Yes | `toggle_tool`, `update_tool` | Yes | Button observed, not clicked | Works by tests | [tools_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/tools_service.py:138), [ToolsTab.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ToolsTab.tsx:157) |
| Tools | Create dynamic | Yes | `register_tool` | No | No | Backend/agent only | [tools_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/tools_service.py:97), [tool_executor.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_executor.py:858) |
| Tools | Update config | Partial | `update_tool` | Enable/disable only | Details modal observed | Backend/agent partial, UI weak | [tool_registry.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_registry.py:791), [ToolsTab.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ToolsTab.tsx:317) |
| Tools | Delete dynamic | Yes | `delete_tool` | No | No | Backend/agent only | [tools_service.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/services/tools_service.py:175), [tool_registry.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_registry.py:851) |
| Programs | List | No program API | No `list_programs` | Yes, inferred files | Yes | Not first-class | [ProgramsPanel.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ProgramsPanel.tsx:11) |
| Programs | Create/update/delete | Via file CRUD only | Via file tools only | No program CRUD | Yes, no CRUD visible | Not first-class | [ProgramsPanel.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ProgramsPanel.tsx:72) |
| Programs | Run | Via `run_script` path | `run_script` | Yes | No runnable file present | Exists, scoped-tool caveat | [ProgramsPanel.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ProgramsPanel.tsx:85), [tool_executor.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_executor.py:420) |
| IRB | Get/apply/continue | Yes | N/A | Yes | Options surface observed | Works by tests | [agent.py](C:/Users/jeshw/Downloads/dev/JuLia/dev/backend/routers/agent.py:628), [ResponseInteractionView.tsx](C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend/src/components/workspace/ResponseInteractionView.tsx:97) |

**Files Findings**

Files are first-class backend records through `/api/runtime/files`. The service supports list, create, get, metadata/path update, delete, transfer, and promote-to-vision. The contract stores metadata plus storage references, not just loose paths: [files.py](C:/Users/jeshw/Downloads/dev/JuLia/system/contracts/files.py:10).

The frontend Files panel exposes listing, search, tree/grid modes, upload, draw canvas, refresh, favorites, and project transfer. It does not expose full edit or delete controls in the observed panel, even though the hook has `removeFile`.

Agent capability is broader than the UI: `write_file`, `register_file`, `update_file`, `delete_file`, and `list_files` exist. However, direct `/api/agent/tool` returned global-looking file records while scoped runtime files returned none, so file operations should be routed through scoped APIs for any replacement.

**Tools Findings**

Tools are first-class backend records through `/api/tools`. Built-ins and dynamic tools share inventory shape, but delete is restricted to dynamic tools. Dynamic tool persistence lives under user/project dynamic tool directories: [tool_persistence.py](C:/Users/jeshw/Downloads/dev/JuLia/tools/runtime/tool_persistence.py:19).

The agent tool layer can register, list, toggle, update, and delete tools. The frontend Tools tab only lists tools, shows details, and toggles enable/disable. It has no create dynamic tool flow, no real config editor, and no delete dynamic tool UI.

Live browser showed `50 total` visible tools after frontend filtering; raw API returned `74`.

**Programs Findings**

Programs are not first-class records today. There is no `/api/programs`, no `ProgramRecord`, and no separate program storage layer found. The Programs panel filters runtime file records by extension: `.bat`, `.cmd`, `.py`, `.js`, `.mjs`, `.cjs`, `.sh`.

Running a program means building a shell command from the file extension and calling `run_script` through `/api/agent/tool`. In the current selected project, the browser showed no runnable files, so no live run was performed.

This should be renamed “Runnable files” unless the replacement introduces a real Program resource with identity, metadata, runtime, permissions, logs, and lifecycle.

**Current IRB Findings**

The Response Interaction contract is substantial. It supports choices, toggles, config forms, tool approvals, file previews, program previews, model/workspace/artifact blocks, actions, state, recommended_state, response_bar, session, turn, work item, and metadata: [response_interaction_v1.py](C:/Users/jeshw/Downloads/dev/JuLia/system/contracts/response_interaction_v1.py:13).

Backend routes exist for current/get, apply, and continue. Frontend rendering exists in `ResponseInteractionView`, with query-bar dock/chips and event routing into Files/Programs panels.

What feels broken or overbuilt:
- It mixes preflight decisions, post-response previews, tool approval, route selection, taskation, model choice, and continuation into one generic canvas.
- Multi-agent/taskation affordances remain in code/UI even though Single Agent is the active path.
- File/program preview chips are useful, but they are buried inside the same machinery as old routing and governance controls.
- “Apply” vs “Continue” is technically distinct but not obvious enough as a product interaction.
- Current capability matrix UI exposure is stale: API says right-side groups are `visions/tools`, while browser shows Files, Programs, Tools, Models, Forge.

**Forge Chooses vs I Choose Findings**

The setting exists. Browser showed Options → Control set to `Forge chooses`. Code defines `forge_choose` as default and `user_choose` as the mode that shows a preflight panel when there are meaningful choices.

I did not switch the live setting because the task forbids config changes. Existing tests cover response interaction apply/continue, continuity, project scope, and model-token preservation.

**Preservation Requirements For New IRB**

Preserve these fields and semantics:
- `session_id`, `turn_id`, `work_item_id`, `work_item_ref`
- project scope and selected project context
- selected model token and model/provider routing state
- `state` and `recommended_state`
- selected tool IDs, file refs, program refs, and agent IDs
- response-bar preview refs/chips
- apply-state versus continue-turn distinction
- continuation source/action/canvas metadata
- governed scope/tool approval state where destructive or external actions are involved

**Recommended Replacement Direction**

Build a smaller “Next Step Bar” rather than another generic interaction canvas.

Separate the surfaces:
- Files: first-class file manager with content create/read/update/delete, metadata, transfer, safe delete confirmation, and agent-created file provenance.
- Tools: built-ins are list/toggle/config only; dynamic tools get explicit create/edit/delete UI if the product actually wants users to manage them.
- Programs: either introduce real `ProgramRecord`s or rename the current surface to “Runnable files.”
- IRB: one compact continuation surface with resource chips, recommended choices, and a details drawer. Keep “Change choices” separate from the primary “Continue” action.

The replacement should not rely on unscoped direct `/api/agent/tool` for file/program operations.

**Open Questions / Risks**

- Is direct `/api/agent/tool` intended to be user/project scoped? Current live behavior suggests it is not for `list_files`.
- Should file update include content editing, or is content mutation intentionally limited to `write_file`?
- Should Programs become first-class, or should the product stop presenting them as a separate resource?
- Should dynamic tool creation be user-facing, or remain agent/backend-only?
- Should taskation/multi-agent controls be removed from the IRB until those modes are actually enabled?
- Engine `/health` on port `4096` timed out during this audit, though frontend/backend were available.

**Commands / Checks Run**

- Read `AGENTS.md` and `GLANCE.md`.
- Browser Use loaded `http://localhost:3000/workspace`; title `Workspace | Forge`; tabs visible: Files, Programs, Tools, Models, Forge.
- Browser Files tab: saw All, search, Add file, draw canvas, refresh, tree/grid.
- Browser Programs tab: saw no runnable `.bat`, `.cmd`, `.py`, `.js`, or `.sh` files.
- Browser Tools tab: saw tool inventory, configure modal, enable/disable controls.
- Browser Options: saw Control set to `Forge chooses`.
- `GET /health` on backend: `200`.
- `GET /workspace` on frontend: `200`.
- `GET /health` on engine port `4096`: timed out.
- `GET /api/runtime/files?project_id=...`: `0` files.
- `GET /api/tools`: `74` backend tools.
- `GET /api/runtime/capability-matrix`: files/tools CRUD advertised; UI exposure stale.
- `POST /api/agent/tool list_files`: returned `420` records, showing scoping concern.
- Backend tests: `12 passed`.
- Frontend focused tests: `4 suites passed`, `86 tests passed`.
- Project scoping/tool inventory tests: `9 passed`.
- Governed response-interaction tests: `2 passed`.
