# Workspace tools (forgeforacli)

This folder is the **only** workspace tool store for personal forgeforacli usage.

- **OpenCode default tools** (`read`, `write`, `bash`, …) always stay available.
- Tools here are **extra** workspace tools loaded from `tools/*.{ts,js}`.
- **JuLia capabilities** (no nonstop):
  - `use_existing_tools` — use + list workspace tools
  - `create_tools` — register / update / delete / test (`/crud-tools on|off`)

## Commands (TUI overlays)

```text
/tools              workspace tools dialog
/crud-tools         create_tools on/off dialog
/agent-type         single | multi | super (JuLia hierarchy)
```

When create_tools ON: `register_tool`, `update_tool`, `delete_tool`, `test_tool`.  
Always (use_existing ON): `list_workspace_tools`.

## Add a tool manually

Create `tools/my_tool.ts`:

```ts
import { tool } from "@opencode-ai/plugin"

export default tool({
  description: "What this tool does",
  args: {
    input: tool.schema.string().optional(),
  },
  async execute(args) {
    return `got ${args.input ?? ""}`
  },
})
```

Then restart the session so the registry reloads.

## Files

| File | Role |
|------|------|
| `manifest.json` | inventory metadata |
| `crud.json` | CRUD toggle persistence |
| `*.ts` / `*.js` | tool implementations |
