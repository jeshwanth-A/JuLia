# Workspace tools + CRUD (forgeforacli)

## Model

| Layer | Always? | Notes |
|-------|---------|--------|
| OpenCode default tools | Yes | `read`, `write`, `bash`, … |
| Workspace tools | If present | `worktree/tools/*.{ts,js}` |
| CRUD meta-tools | Only when on | `register_tool`, `update_tool`, `delete_tool` |

## TUI overlay commands (not chat templates)

These open **dialogs** like `/agents` / `/models` (TUI palette slash → `dialog.replace`):

```text
/agent-type            # Dialog: pick single | multi | super
/tools                 # Dialog: workspace tools under tools/
/crud-tools            # Dialog: toggle CRUD on/off
```

Aliases: `/hierarchy`, `/workspace-tools`, `/crud`

They are registered in `packages/tui/src/app.tsx`, not as session prompt commands.

## Store (single folder)

```text
forgeforacli/tools/
  manifest.json
  crud.json            # { "enabled": false }
  hello_workspace.ts
  README.md
```

## Notes

- One worktree tools folder is enough for personal usage.
- New/updated tools need a session restart to load into the live registry.
- CRUD off still allows *using* existing workspace tools.
