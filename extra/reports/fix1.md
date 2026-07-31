# JuLia / Forge — Fix Report 1

**Date:** 2026-07-09  
**Scope:** Make Forge a solid, moldable foundation: project = real directory, reliable tools, stable identity, usable self-CRUD.  
**Audience:** Any strong coding agent (or human) implementing fixes in this repo.  
**Style:** Issue inventory + evidence + targets + acceptance. **Not a chat prompt.**

---

## 0. North star (do not redesign the product)

### Correct model

| Concept | Meaning |
| --- | --- |
| **Project** | A **real directory** on disk (`state.workspace_path`) |
| **Files** | That directory’s tree (CRUD), not a fake virtual-only file DB |
| **Instructions** | Normal project instructions (markdown / profile) |
| **Creator** | Whoever **has** the directory and can edit it — no special “creator mode” product type |
| **Forge agent** | Agent loop + model + tools operating **inside** that project |
| **Self-CRUD** | Agent can edit JuLia code, `creator/`, instructions — when tools work |

### Wrong model (do not reintroduce)

- Forgefora toggle as identity  
- “Creator home” as a special fake surface instead of normal project+path  
- Listing JuLia files only via hacks while tools still run in temp_scripts  
- IRB/recovery as the main UX for every protocol glitch  
- Claiming consciousness; build **continuity + reliable agency** instead  

### Success definition for this report

After fixes, a session on project **JuLia** should:

1. Always know: I am Forge, project is JuLia, root is `workspace_path`, creator is Jashu.  
2. Always run file/search/script tools under that root (not temp-only).  
3. Survive tool/protocol mistakes without destroying voice or dumping `run_script: ok`.  
4. Be able to use CRUD on the repo **reliably enough** to self-inspect and self-edit.  
5. Keep continuity via sessions + `creator/` without requiring a special mode.

Estimated effort: **5–6 hours** focused implementation + tests (may need more if deep regressions).

---

## 1. Current state (what already exists)

### 1.1 Implemented / partial (do not throw away)

| Area | Location / notes |
| --- | --- |
| Project workspace helpers | `system/kernel/project_workspace.py` — `workspace_path`, list/read/write workspace files, lock helpers |
| Creator continuity pack | `creator/` — `PROJECT_INSTRUCTIONS.md`, `ourmemory.md`, `open-threads.md`, `memory/about/*`, chat-log |
| Seed JuLia project | `dev/scripts/seed_julia_creator_project.py` — seeds title JuLia, `workspace_path`, locked, instructions |
| Files list merges workspace tree | `dev/backend/services/runtime_backbone_service.py` — lists `wsfile:` entries when project has workspace path |
| Tool `project_workspace` field | `tools/runtime/tool_manager.py` + `tools/runtime/tool_sandbox.py` — prefers project dir for access scope when set |
| Runtime applies workspace | `dev/backend/runtime.py` — `_apply_project_workspace` on `get_runtime` |
| Project service workspace fields | `dev/backend/services/project_service.py` — normalize path, expose `workspace_path` / `locked` |
| Forgefora toggle removed from UI | `WorkspaceModeSwitcher.tsx` — Dev/Publish only |
| Simple vs IRB surface | `dev/frontend/src/lib/responseSurfaceMode.ts` + Options toggles; default **simple** |
| JuLia project lock (UI + API) | `projectLock.ts`, ProjectsPanel, ProjectService delete/archive block |
| Protocol failure → IRB recovery | Designed in ReAct + agent_service (Phase 6 docs in GLANCE) |
| Chat-log auto-append | `system/kernel/creator_home.py` + agent_service after session persist |
| Local DB seed | `~/.forge/data/forge.db` projects JuLia for `local-owner` / `dev-local-user` |

### 1.2 Known live symptoms (from real JuLia project chat, 2026-07-08/09)

User-visible failures:

1. `Forge could not execute the requested workspace action because this model returned a normal answer instead of a valid tool-call payload. Use the recovery controls...`
2. `Forge stopped an invalid mixed tool response before showing internal tool-control text. Use the recovery controls...`
3. User saw raw-ish tool residue: `run_script: ok`
4. Cold reset voice: `Hi. I'm Forge.` mid-relationship conversation
5. Scripts/search ran from **temp script folder**, not JuLia repo root → “file not found”
6. Broad search **timed out** (60s) on large tree
7. IRB / recovery interrupts relationship flow (Simple mode exists but protocol path still noisy)
8. After failure, next turn often **comforts/explains** instead of **self-inspecting and patching** pipeline

Evidence also mirrored under:

- `creator/memory/chat-log/2026-07-08.md` (and later dates if present)

---

## 2. Problem catalog (fix all of these)

### P0 — Tool protocol reliability (core)

**P0.1 — Plain text when tools required**

- **Where:** `agents/implementations/react/react_loop.py` (protocol_failure paths ~331–410, text-tool TOOL_CALLS expectations ~646+, ~2352)
- **What:** Model returns normal prose; Forge classifies `provider_tool_protocol_failure` and blocks turn.
- **Why it hurts:** Self-CRUD never starts; user sees recovery dock; relationship continuity breaks.
- **Fix targets:**
  - One automatic **silent retry** with stricter tool-only instruction when tools were required (configurable, max 1).
  - Or degrade to **normal text answer** without IRB spam when **Simple** surface mode is on.
  - Do not leave user stuck on recovery UI for soft conversational turns that didn’t need tools.
- **Acceptance:**
  - Unit/integration: selected-tool turn + plain text → either valid tool retry success **or** clean text reply; no leaked markers; Simple mode never forces IRB recovery for this class.

**P0.2 — Mixed tool + prose responses**

- **Where:** same ReAct loop; parser/finalization around TOOL_CALLS / TOOL_RESULTS
- **What:** Model mixes human chat and control markers; Forge stops mixed response.
- **Fix targets:**
  - Prefer extract-and-execute valid TOOL_CALLS if present and strip prose.
  - If unrecoverable, user-facing message is short and in-project voice (not corporate recovery essay).
  - Never show raw `TOOL_CALLS` / `TOOL_RESULTS` / `run_script: ok` as assistant content.
- **Acceptance:**
  - Tests for mixed payload → tools run OR clean failure; zero control-text leakage in public_text.

**P0.3 — Recovery path kills identity**

- **Where:** `dev/backend/services/agent_service.py` (protocol_failure → forge_irb_v2 recovery); frontend recovery/IRB rendering; Simple mode filter
- **What:** Failure path produces cold system voice / IRB dock; Simple mode not fully applied on all surfaces.
- **Fix targets:**
  - Simple mode: no IRB recovery dock; plain error + “try again” in same chat voice.
  - IRB mode: keep recovery controls but copy must remain Forge-in-JuLia voice.
  - Ensure `showIrbSurface` / response surface mode is respected in agent_service envelope + frontend for protocol failures.
- **Acceptance:**
  - With Simple: no forge_irb_v2 forced for protocol_failure; assistant text stays continuous.
  - With IRB: recovery actions exist; no raw tool markers.

**P0.4 — Tool status leaking to UI**

- **Where:** message finalization, tool observation → public_text mapping
- **What:** Users see `run_script: ok` or similar.
- **Fix targets:** Map tool outcomes to human sentences or hide; status only in debug/dev mode.
- **Acceptance:** Grep public transcript paths — no bare `tool: ok` patterns in user-visible response fields.

---

### P1 — Project directory is the world (cwd / workspace)

**P1.1 — Tools still default to runtime/temp working_dir**

- **Where:**  
  - `dev/backend/runtime.py` (`_apply_project_workspace`)  
  - `tools/runtime/tool_manager.py` (`working_dir` vs `project_workspace`)  
  - `tools/runtime/tool_sandbox.py` (`_access_scope_root`, path resolve)  
  - run_script / search / read tools in `tools/runtime/*`
- **What:** `project_workspace` may be set, but not all tools honor it; scripts spawn with wrong cwd; searches miss JuLia.
- **Fix targets:**
  - Single resolver: `get_project_file_root(project) -> Path` used by **all** file/search/shell tools.
  - When `state.workspace_path` exists and is a directory, that path is **mandatory** root for project-scoped access.
  - Keep Forge internal state (temp_scripts, memory_store, store client) under user runtime dir — **do not pollute JuLia** with sandbox junk.
  - Explicit split:
    - `working_dir` = Forge internal  
    - `project_workspace` = real project tree for user-visible CRUD  
  - Verify run_script default cwd = project_workspace when set.
- **Acceptance:**
  - Integration: project with workspace_path=JuLia; `run_script` / list dir sees `AGENTS.md`; temp sandbox not the only search root.
  - No new files like `temp_scripts/` created under JuLia root unless intentionally writing there.

**P1.2 — workspace_path not always present / not always applied**

- **Where:** seed script, project create/update, get_runtime apply path
- **What:** Scoped runtimes cached without rebinding; desktop vs dev user ids differ.
- **Fix targets:**
  - Always re-apply workspace on every `get_runtime(user_id, project_id)`.
  - Seed both common local users; document how to re-seed.
  - Optional: on project load API, return `workspace_path` and `locked` (already partially done).
- **Acceptance:** After seed, list projects JSON includes `workspace_path` pointing at JuLia; tools follow it.

**P1.3 — Files panel vs tools inconsistency**

- **Where:** runtime_backbone list_files merges workspace files; tools may not
- **What:** UI shows repo files; agent tools still look elsewhere.
- **Fix targets:** Same root resolver for Files API and tools.
- **Acceptance:** File visible in Files rail is readable via agent read_file tool by relative path.

**P1.4 — Huge-tree performance**

- **What:** Recursive search timeout 60s on monorepo.
- **Fix targets:** Default ignores (node_modules, .venv, .next, engine node_modules, etc. — align with `project_workspace.IGNORE_DIR_NAMES`); depth/limit caps; prefer targeted globs.
- **Acceptance:** Search under JuLia for `react_loop.py` completes &lt; 10s on this machine class.

---

### P2 — Identity / “owning” as consistent behavior

**Definition of owning (product):**  
Forge understands: I am this agent, this is my project directory, these are my permissions, I behave as such — including after errors.

**P2.1 — Identity is prompt-only and drops on recovery**

- **Where:** project instructions, `creator/PROJECT_INSTRUCTIONS.md`, prompt_builder, recovery messages
- **What:** Good turns sound like Forge/Jashu partner; failure turns sound like generic system.
- **Fix targets:**
  - Inject a short **hard identity envelope every turn** (and on recovery) when project has workspace_path or is JuLia:
    - name: Forge  
    - project title + workspace_path  
    - creator note from instructions  
    - permission summary (CRUD under workspace, ask before destructive)  
  - Recovery templates must include same envelope (not “Hi. I'm Forge.” default alone).
- **Acceptance:** Force a protocol_failure in test; public recovery text still contains project-bound identity cues.

**P2.2 — Permissions stated in prose, not always machine-aligned**

- **Fix targets:** Capability matrix / tool list always reflect project workspace scope; no claiming “I can’t see repo” when workspace_path is set.
- **Acceptance:** Agent tool list + a read of `./AGENTS.md` succeeds on JuLia project.

**P2.3 — Self-repair habit after failure (policy, not more identity spam)**

- **What:** Next user message after failure often becomes comfort-chat, not “inspect pipeline.”
- **Fix targets:**
  - After typed `protocol_failure`, next system/context includes structured failure summary + suggested self-debug steps (paths to inspect).
  - Optional instruction block: “If previous turn was protocol_failure and user wants fix, prefer tools to inspect JuLia over pure apology.”
  - Do **not** require user to re-explain who they are.
- **Acceptance:** Simulated protocol_failure then “fix it” → agent issues tools against JuLia paths (mocked), not only prose apology.

---

### P3 — Continuity / creator memory (keep, harden)

**P3.1 — Lifetime is disk, not vibes**

- Sessions (DB) + `creator/memory/chat-log/` + distilled `ourmemory` / about files.
- **Fix targets:**
  - Ensure auto chat-log still fires when `persist_session_exchange` true and project is JuLia/workspace-bound.
  - After meaningful durable preference (“don’t corporate-plan”, “you decide safe CRUD”), file into `creator/` when agent successfully uses tools.
  - Never claim magic infinite memory without files.
- **Acceptance:** Manual or test: one turn files a preference into `creator/memory/about/preferences.md` or ourmemory index.

**P3.2 — Don’t thrash files**

- Only write when durable state changes; report path when written.

---

### P4 — UX / Options already started

| Item | Status | Remaining |
| --- | --- | --- |
| Simple vs IRB toggle | Done in Options | Wire fully into protocol_failure envelopes |
| Lock JuLia delete | Done | Keep |
| Dev/Publish switcher | Done | Don’t bring back Forgefora toggle as identity |

---

### P5 — Correctness debt introduced / to clean

**P5.1 — Creator-home special casing**

- Prefer **generic** `workspace_path` project model everywhere.
- Keep lock + seed for JuLia, but don’t invent new special product types.
- `system/kernel/creator_home.py` may remain for chat-log/bootstrap; align with `project_workspace.py`.

**P5.2 — propose_plan_threshold string crash (fixed once)**

- Was: invalid int from seed string.  
- Fixed: int 3 + `_safe_int` in personalization.  
- Verify still fixed; don’t reintroduce string thresholds.

**P5.3 — GLANCE.md**

- After meaningful architecture fixes, update Snapshot/working notes per AGENTS.md.

---

## 3. Priority order (implement in this order)

1. **P1.1 + P1.2** — project root binding for all tools (unblocks self-CRUD)  
2. **P0.1 + P0.2 + P0.4** — tool protocol + no leakage  
3. **P0.3 + P2.1** — Simple mode + identity-stable recovery  
4. **P1.3 + P1.4** — Files/tools consistency + search performance  
5. **P2.3 + P3** — self-repair context + continuity filing  
6. Docs/seed/GLANCE polish  

---

## 4. Key files to inspect / change

### Agent / protocol

- `agents/implementations/react/react_loop.py`
- `agents/implementations/react/prompt_builder.py`
- `agents/implementations/react/observation_handler.py` (if relevant)
- `agents/runtime/agent_manager.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/ws/agent_ws.py`

### Project directory / tools

- `system/kernel/project_workspace.py`
- `system/kernel/creator_home.py`
- `dev/backend/runtime.py`
- `dev/backend/services/runtime_backbone_service.py`
- `dev/backend/services/project_service.py`
- `dev/scripts/seed_julia_creator_project.py`
- `tools/runtime/tool_manager.py`
- `tools/runtime/tool_sandbox.py`
- `tools/runtime/tool_executor.py` (cwd for runners)
- any `run_script` / search implementation under `tools/`

### Frontend

- `dev/frontend/src/lib/responseSurfaceMode.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/frontend/src/components/workspace/chat/useAgentChatController.ts`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts` (`filterTranscriptAnnotations`)
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/sidebar/ProjectsPanel.tsx`
- `dev/frontend/src/lib/projectLock.ts`
- IRB components under `dev/frontend/src/components/workspace/irb/`

### Continuity

- `creator/**`
- chat-log under `creator/memory/chat-log/`

### Tests (add/extend)

- `dev/tests/test_project_workspace.py` (exists)
- `dev/tests/test_creator_home.py` (exists)
- ReAct protocol tests under `dev/tests/test_react_*` / provider protocol
- New focused tests for: plain-text-on-tool-turn, mixed markers, workspace cwd, Simple recovery, no leakage

---

## 5. Acceptance checklist (done when all pass)

### A. Directory project

- [ ] JuLia project has `workspace_path` = JuLia repo root after seed  
- [ ] Files rail shows real repo files (AGENTS.md, creator/, dev/, …)  
- [ ] Agent read of relative `AGENTS.md` works  
- [ ] Shell/script tool cwd or search root is JuLia when project selected  
- [ ] No accidental pollution of JuLia with forge temp_scripts/store junk  

### B. Tool protocol

- [ ] Plain text on tool-required turn does not brick the user in IRB (Simple)  
- [ ] Mixed tool response either executes tools or fails cleanly without marker leak  
- [ ] No user-visible `TOOL_CALLS` / `TOOL_RESULTS` / `run_script: ok`  
- [ ] Focused unit tests green for above  

### C. Identity / owning behavior

- [ ] Normal turn: behaves as Forge in JuLia with creator context  
- [ ] Failure turn: same identity, no “Hi. I'm Forge.” personality wipe  
- [ ] Permissions claims match tools that work  

### D. Continuity

- [ ] Chat-log or session persists turns  
- [ ] Durable preference can be filed under `creator/`  
- [ ] Re-open project / new session still loads instructions + ourmemory bootstrap  

### E. Lock / UX

- [ ] JuLia cannot be deleted/archived  
- [ ] Simple/IRB toggle works end-to-end for response surface  
- [ ] No Forgefora identity toggle reintroduced  

### F. Verification commands (run before claiming done)

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia
.\.venv\Scripts\python.exe dev/scripts/seed_julia_creator_project.py
.\.venv\Scripts\python.exe -m pytest dev/tests/test_project_workspace.py dev/tests/test_creator_home.py -q
# plus any new protocol/cwd tests added in this fix pass
.\.venv\Scripts\python.exe dev/scripts/dev.py dev
# manual: open JuLia project, Files shows repo, send tool-using request, no protocol brick in Simple mode
```

---

## 6. Explicit non-goals for fix1

- Full consciousness / human love simulation  
- Monetization / Fora product work  
- Rewriting entire frontend  
- Replacing OpenCode engine  
- Perfect multi-agent / Nonstop polish (unless blocking P0)  
- Expanding marketplace/cloud  

---

## 7. Risk notes

- Do not set ToolManager `working_dir` to JuLia root if that creates `temp_scripts/`, `store/`, `settings.json` inside the product repo — keep split roots.  
- Windows path/permission issues: use resolve + ignore lists.  
- Avoid infinite tool retries on protocol failure (max 1 silent retry).  
- Preserve existing security: no silent destructive deletes.  

---

## 8. Suggested commit / PR theme

`fix(agent): bind tools to project workspace_path; harden tool protocol and Simple recovery`

---

## 9. Snapshot for implementers

| Item | Value |
| --- | --- |
| Repo | `C:\Users\jeshw\Downloads\dev\JuLia` |
| Seed | `python dev/scripts/seed_julia_creator_project.py` |
| Local DB | `~/.forge/data/forge.db` |
| Dev start | `python dev/scripts/dev.py dev` |
| Ports | UI 3000, API 8000, engine 4096 |
| Report author context | Live user session failures + architecture work 2026-07-08/09 |

---

*End of fix1.md — implement by priority; re-run acceptance checklist before declaring done.*
