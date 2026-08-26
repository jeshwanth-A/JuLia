# Project = real directory (JuLia self-build)

**Status:** Implemented local model (2026-07-09)  
**Intent:** No special creator product type. A project is a real folder + normal instructions.

## One sentence

**Project = directory on disk.** Instructions are project instructions. Creator = who has that directory and can edit it.

## Model

| Piece | Role |
| --- | --- |
| `state.workspace_path` | Absolute path of the real project directory |
| Files rail | Lists that directory (plus any managed runtime files) |
| Tool file scope | `project_workspace` bound to that path |
| Project instructions | Always-on notes (same as any project) |
| `creator/` | Continuity markdown **inside** the JuLia directory |
| Sessions | Chat history for the project |
| Lock | Optional: JuLia cannot be deleted/archived |

## JuLia

- Seeded with `workspace_path = <JuLia repo root>`
- Same mechanics as any other directory-bound project
- Having the code is what makes someone the creator — not a toggle

## Seed

```powershell
cd JuLia
python dev/scripts/seed_julia_creator_project.py
```
