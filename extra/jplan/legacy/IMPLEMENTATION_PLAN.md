# JuLia UI Rework - Implementation Plan v3

## Approach: Clone OpenCode repo, extract source files into JuLia

OpenCode is MIT licensed. We clone the repo and use its source code directly -
the core engine (tools, agents, providers, sessions) runs as a local server
process, JuLia's Next.js frontend connects to it via the SDK (also copied locally).

```
JuLia/
├── apps/
│   ├── web/                          ← JuLia's Next.js frontend (REWORK UI)
│   ├── api/                          ← JuLia's FastAPI backend (KEEP for 3D models)
│   └── opencode/                     ← EXTRACTED OpenCode engine + server
│       ├── src/                      ← Copied from packages/opencode/src/
│       │   ├── tool/                 ← bash, edit, write, read, grep, glob...
│       │   ├── agent/                ← build, plan, general, explore
│       │   ├── provider/             ← anthropic, openai, google, 40+ LLMs
│       │   ├── session/              ← session/message/prompt management
│       │   ├── permission/           ← allow/ask/deny per tool
│       │   ├── config/               ← opencode.json config system
│       │   ├── server/               ← Hono HTTP server (the API)
│       │   ├── storage/              ← SQLite persistence
│       │   ├── file/                 ← file ops, ripgrep, watcher
│       │   ├── mcp/                  ← MCP server integration
│       │   ├── bus/                  ← SSE event bus
│       │   └── ...                   ← patch, snapshot, project, util, etc.
│       ├── sdk/                      ← Copied from packages/sdk/js/src/
│       └── package.json              ← Dependencies for the engine
├── opencode-upstream/                ← Git clone (reference, not deployed)
└── opencode.json                     ← OpenCode config file
```

---

## UI Layout Target (from ui_1.png)

```
+------------------------------------------------------------------+
|                                                                    |
|  LEFT PANEL (Agent Chat)               |  RIGHT PANEL (Tabbed)    |
|                                   slide|                          |
|  OpenCode agent messages          <--->  [Tools] [Settings] [Store]
|  Tool calls (bash, edit, read)         |  [Visions] [Input]       |
|  Reasoning/thinking blocks             |  Filter: [___________]   |
|  Permission prompts                    |                          |
|  Streaming text                        |  File cards grid         |
|                                        |  Drag-and-drop           |
|  a=left s=right d=reset f=focused      |                          |
|                                        |                          |
|  / for commands - @ for files          |                          |
|  - # for Tools                         |                          |
|  +-------------------------------+     |                          |
|  | (+)(!) .. Type Here:)    [->] |     |                          |
|  +-------------------------------+     |                          |
+------------------------------------------------------------------+
```

---

## PHASE 0: Clone & Extract (SERIAL - first)

**Estimated time:** 1 hr
**Owner:** Manual or single instance

### 0A. Clone OpenCode
```bash
cd C:\Users\jeshw\Downloads\dev\JuLia
git clone https://github.com/anomalyco/opencode.git opencode-upstream
```

### 0B. Create the engine directory
```bash
mkdir -p apps/opencode/src
mkdir -p apps/opencode/sdk
```

### 0C. Copy core engine files
```bash
# Core engine (from packages/opencode/src/)
cp -r opencode-upstream/packages/opencode/src/tool        apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/agent       apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/provider    apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/session     apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/permission  apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/config      apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/server      apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/storage     apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/file        apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/mcp         apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/bus         apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/patch       apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/snapshot    apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/project     apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/command     apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/skill       apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/plugin      apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/format      apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/question    apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/shell       apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/util        apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/global      apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/env         apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/flag        apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/id          apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/control     apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/auth        apps/opencode/src/
cp -r opencode-upstream/packages/opencode/src/scheduler   apps/opencode/src/
cp    opencode-upstream/packages/opencode/src/index.ts     apps/opencode/src/

# SDK (zero-dependency TypeScript client)
cp -r opencode-upstream/packages/sdk/js/src/*  apps/opencode/sdk/

# Reference: web app components (SolidJS - for conversion reference)
mkdir -p apps/opencode/web-ref
cp -r opencode-upstream/packages/app/src/components  apps/opencode/web-ref/
cp -r opencode-upstream/packages/app/src/context     apps/opencode/web-ref/
```

### 0D. Create package.json for the engine
```bash
# Extract deps from opencode-upstream/packages/opencode/package.json
# Key deps needed:
```

```json
{
  "name": "@julia/opencode-engine",
  "private": true,
  "type": "module",
  "dependencies": {
    "ai": "^4.3",
    "@ai-sdk/anthropic": "^2.2",
    "@ai-sdk/openai": "^2.2",
    "@ai-sdk/google": "^2.2",
    "@ai-sdk/groq": "^1.2",
    "@ai-sdk/mistral": "^1.2",
    "@ai-sdk/xai": "^1.2",
    "@ai-sdk/amazon-bedrock": "^2.2",
    "@ai-sdk/azure": "^2.2",
    "@ai-sdk/cohere": "^1.2",
    "@ai-sdk/deepinfra": "^0.1",
    "@ai-sdk/togetherai": "^0.1",
    "@openrouter/ai-sdk-provider": "^0.4",
    "@modelcontextprotocol/sdk": "^1.12",
    "hono": "^4.7",
    "drizzle-orm": "^0.44",
    "better-sqlite3": "^11.8",
    "zod": "^3.24",
    "@parcel/watcher": "^2.5",
    "diff": "^7.0",
    "fuzzysort": "^3.1",
    "ulid": "^2.3",
    "partial-json": "^0.1",
    "strip-ansi": "^7.1",
    "turndown": "^7.2",
    "jsonc-parser": "^3.3",
    "remeda": "^2.21",
    "gray-matter": "^4.0",
    "ignore": "^7.0",
    "minimatch": "^10.0",
    "glob": "^11.0"
  },
  "devDependencies": {
    "typescript": "^5.8",
    "@types/better-sqlite3": "^7.6",
    "@types/diff": "^6.0",
    "tsup": "^8.0"
  }
}
```

### 0E. Port Bun-specific code (3 files)
- [x] `src/storage/db.ts` — replace `bun:sqlite` import with `better-sqlite3`
- [x] `src/bun/index.ts` — replace `Bun.spawn` with `child_process.spawn`
- [x] `src/util/process.ts` — verify and replace any `Bun.*` calls with Node equivalents

### 0F. Create entry point script
**New file:** `apps/opencode/serve.ts`
```typescript
// Boots the OpenCode Hono server on port 4096
// Imports from ./src/server/server.ts
// Configures CORS for http://localhost:3000
```

### 0G. Create opencode.json config
**New file:** `JuLia/opencode.json`
```json
{
  "$schema": "https://opencode.ai/config.json",
  "server": {
    "port": 4096,
    "cors": ["http://localhost:3000"]
  }
}
```

### 0H. Skip list (DO NOT copy)
```
src/cli/          — TUI code (terminal-specific, uses opentui)
src/pty/          — Uses bun-pty native binding
src/installation/ — Package manager install scripts
src/bun/          — Port, don't copy directly
```

---

## PHASE 1: Frontend SDK Integration (SERIAL - after Phase 0)

**Estimated time:** 2-3 hrs
**Owner:** Codex Instance 1
**Files to create/modify in `apps/web/`:**

### 1A. Install SDK dependencies in Next.js
Since we copied the SDK source, add it as a local path alias:

**Modify:** `apps/web/tsconfig.json`
```json
{
  "compilerOptions": {
    "paths": {
      "@opencode/sdk/*": ["../opencode/sdk/*"],
      "@opencode/sdk": ["../opencode/sdk/index.ts"]
    }
  }
}
```

**Modify:** `apps/web/.env`
```
NEXT_PUBLIC_OPENCODE_URL=http://localhost:4096
```

### 1B. Create OpenCode React Hook
**New file:** `apps/web/src/hooks/useOpenCode.ts`

Core hook that wraps the SDK client. Functions:
- [x] `createClient()` — `createOpencodeClient({ baseUrl: env.OPENCODE_URL })`
- [x] `useSession()` — create/get/switch/delete sessions
- [x] `useMessages(sessionId)` — list messages, subscribe to updates
- [x] `useSendMessage()` — fire `prompt_async` + consume SSE for streaming
- [x] `useAgents()` — list agents (build, plan, etc.)
- [x] `useModels()` — list providers + models
- [x] `useConfig()` — get/patch opencode.json config
- [x] `useTools()` — list tool IDs from `/experimental/tool/ids`
- [x] `useFiles()` — search files via `find.files()`
- [x] `usePermission()` — respond to permission requests
- [x] `useSSE()` — EventSource to `GET /event`, parse events, dispatch to state

### 1C. Create OpenCode Provider (React Context)
**New file:** `apps/web/src/hooks/OpenCodeProvider.tsx`

Wraps the workspace with OpenCode state:
```typescript
interface OpenCodeState {
  connected: boolean
  session: Session | null
  messages: Message[]
  parts: Map<string, Part[]>
  streaming: boolean
  currentAgent: string     // "build" | "plan"
  currentModel: string     // "anthropic/claude-sonnet-4-5"
  permissions: Permission[]
  todos: Todo[]
}
```

- [x] SSE connection management (connect, reconnect, buffer events)
- [x] 16ms event coalescing for `message.part.updated` (like OpenCode's web app)
- [x] Auto-session creation on first connect

### 1D. OpenCode Types
**New file:** `apps/web/src/types/opencode.ts`

Import or re-export from the copied SDK:
```typescript
export type { Session, Message, Part, Event } from "@opencode/sdk/client"
```

Plus any custom types for the UI layer.

---

## PHASE 2: Query Bar Rework (PARALLEL with Phase 3)

**Estimated time:** 2-3 hrs
**Owner:** Codex Instance 1 (after Phase 1)
**File:** `apps/web/src/components/workspace/QueryBar.tsx` (REWRITE)

### 2A. Tri-Trigger Autocomplete

| Trigger | Data Source | SDK Call |
|---------|-----------|---------|
| `/` | Slash commands | `GET /command` from OpenCode server |
| `@` | File paths | `client.find.files({ query })` |
| `#` | Tool names | `GET /experimental/tool/ids` |

- [x] Detect trigger char at cursor position (not just input start)
- [x] Debounced API calls for `@` (300ms) and `#` (immediate, cached)
- [x] `/` commands: load once from server, filter locally
- [x] Dropdown rendering per trigger type (different icons, badges)
- [x] Tab to accept suggestion, Escape to dismiss
- [x] Hint bar above input: `/ for commands - @ for files - # for Tools`

### 2B. Icon Buttons (match wireframe exactly)

```
  (+)  (!)  [.. Type Here:)]  [->]
```

- [x] **(+)** circular outlined — opens attachment tray (file picker + draw)
- [x] **(!)** circular outlined — toggles shell mode (prefix `!` → `client.session.shell()`)
- [x] **(→)** circular filled accent — send button
- [x] Placeholder: `.. Type Here:)`

### 2C. Message Sending Integration

- [x] Normal text → `client.session.prompt({ parts: [{ type: "text", text }] })`
- [x] `/command` → `client.session.command({ command, arguments })`
- [x] `!shell` → `client.session.shell({ command })`
- [x] `@file` reference → attach as context in prompt parts
- [x] `#tool` reference → mention in text for agent to use

### 2D. Input Features
- [x] Multi-line: Shift+Enter, Ctrl+Enter for newlines
- [x] History: ArrowUp/Down when empty → cycle previous messages
- [x] Escape to clear
- [x] Ctrl+V paste images from clipboard
- [x] Drag-and-drop files with visual overlay

---

## PHASE 3: Right Panel Tabs (PARALLEL with Phase 2)

**Estimated time:** 3-4 hrs
**Owner:** Codex Instance 2
**Files:**
- `apps/web/src/components/workspace/ContextPanel.tsx` (REWRITE as tab container)
- `apps/web/src/components/workspace/ToolsTab.tsx` (NEW)
- `apps/web/src/components/workspace/SettingsTab.tsx` (NEW)
- `apps/web/src/components/workspace/StoreTab.tsx` (NEW)

### 3A. Tab Container

Rewrite `ContextPanel.tsx` as a shell with three tabs:

```
[Tools]  [Settings]  [Store]
```

- [x] `activeTab` state persisted to localStorage
- [x] Styled tab buttons matching wireframe (outlined rectangles)
- [x] Renders `<ToolsTab>`, `<SettingsTab>`, or `<StoreTab>` based on active

### 3B. Tools Tab (`ToolsTab.tsx`)

Sub-tabs:
```
[Visions]  [Input]
Filter: [___________]
```

- [x] Keeps ALL existing ContextPanel functionality (file cards, drag-drop, preview, context menu)
- [x] Split into Visions/Input sub-tabs (currently side-by-side with divider)
- [x] Filter search input repositioned under sub-tabs
- [x] NEW: Tool list section showing OpenCode tools with permission badges
  - Fetch: `GET /experimental/tool/ids` or `GET /experimental/tool`
  - Show: tool name, permission status (allow/ask/deny), description
  - Click to toggle permission

### 3C. Settings Tab (`SettingsTab.tsx`)

**OpenCode config editor** (replaces JuLia's old plugin-based settings)

Data: `client.config.get()` → display, `PATCH /config` → save

Sections (collapsible):

| Section | What it configures |
|---------|-------------------|
| **Providers** | API keys, provider selection. Use `client.auth.set()`. Show connected status |
| **Models** | `model` + `small_model` dropdowns. List from `client.config.providers()` |
| **Agents** | `default_agent`, per-agent model/permission overrides |
| **Permissions** | Per-tool allow/ask/deny toggles. Granular bash command rules |
| **Theme** | Theme name selector |
| **Compaction** | `compaction.auto`, `compaction.reserved` slider |
| **MCP Servers** | List, add, remove MCP servers |

Implementation:
- [x] Fetch config on mount
- [x] Debounced auto-save (500ms after last change)
- [x] Provider setup: text input for API keys + "Connect" button
- [x] Permission toggles: three-state (allow → ask → deny) per tool
- [x] Visual feedback: save indicator

**Reference:** `opencode-upstream/packages/app/src/components/settings-*.tsx` (SolidJS)
Convert patterns to React.

### 3D. Store Tab (`StoreTab.tsx`)

Browse MCP servers, custom tools, skills:

- [x] **MCP Servers**: Fetch from `GET /mcp`, show connected/disconnected
  - Add server form (type: local/remote, command/URL)
  - Enable/disable toggle
- [x] **Custom Tools**: List `.opencode/tools/` files
- [x] **Skills**: List SKILL.md files
- [x] **Commands**: List custom commands from `GET /command`

---

## PHASE 4: Left Panel - Agent Chat (SERIAL after Phase 1)

**Estimated time:** 3-4 hrs
**Owner:** Codex Instance 1 (after Phase 2)
**Files:**
- `apps/web/src/components/workspace/AgentChatPanel.tsx` (REWRITE)
- `apps/web/src/components/workspace/MessageRenderer.tsx` (NEW)
- `apps/web/src/components/workspace/ToolPartCard.tsx` (NEW)
- `apps/web/src/components/workspace/PermissionDialog.tsx` (NEW)

### 4A. Part-Based Message Rendering

Replace current simple text messages with OpenCode's Part system.

**New `MessageRenderer.tsx`:**

| Part Type | Render |
|-----------|--------|
| `text` | Markdown (use `marked` or existing `renderMessageText`) |
| `reasoning` | Collapsible "Thinking..." block with expand/collapse |
| `tool` | `<ToolPartCard>` with state machine (pending→running→done) |
| `step-start` | Step boundary marker |
| `step-finish` | Token count + cost |
| `file` | File/image preview |
| `patch` | Inline diff view |

**New `ToolPartCard.tsx`:**
- Shows tool name + icon (bash=terminal, edit=pencil, read=eye, etc.)
- Input preview (command being run, file being read, etc.)
- Spinner while `status: "running"`
- Collapsible output when `status: "completed"`
- Error display when `status: "error"`

**Reference:** `opencode-upstream/packages/app/src/pages/` for how the web app renders
messages, plus `routes/session/index.tsx` (71KB) in the TUI for the logic.

### 4B. Permission Dialog (`PermissionDialog.tsx`)

When `permission.updated` SSE event fires:
- [x] Modal/toast showing: tool name, what it wants to do, input preview
- [x] Three buttons: **Allow Once** / **Always Allow** / **Deny**
- [x] Posts: `POST /session/:id/permissions/:pid` with response
- [x] Queue multiple permissions (show one at a time)

### 4C. Agent Status Bar

```
[Build ▾] claude-sonnet-4-5 | 1.2k tokens | "Session Title"
```

- [x] Agent dropdown: Build / Plan (Tab to cycle)
- [x] Current model name
- [x] Token count (from `step-finish` parts)
- [x] Session title (editable inline)
- [x] Streaming indicator (animated dots when session status = busy)
- [x] Abort button (Escape → `client.session.abort()`)

### 4D. a/s/d/f Keyboard Navigation

Only when query input is NOT focused (`document.activeElement` check):

| Key | Action |
|-----|--------|
| `a` | Focus previous message, scroll into view |
| `s` | Focus next message, scroll into view |
| `d` | Reset: scroll to bottom, clear focus |
| `f` | Toggle focused mode: current message highlighted, rest dimmed (opacity 0.3) |

- [x] `focusedIndex` state
- [x] `isFocusedMode` state
- [x] CSS: `.msg--focused { border: 1px solid var(--accent); }` `.msg--dimmed { opacity: 0.3; }`
- [x] `useEffect` with keydown listener

### 4E. Session Management

- [x] Session list (sidebar or dialog): `client.session.list()`
- [x] New session: `/new` or button → `client.session.create()`
- [x] Switch session: click in list
- [x] Undo/redo: `/undo` → `client.session.revert()`, `/redo` → `client.session.unrevert()`
- [x] Delete session
- [x] Abort: Escape → `client.session.abort()`

---

## PHASE 5: Slider Enhancement (PARALLEL with Phase 4)

**Estimated time:** 1 hr
**Owner:** Codex Instance 2 (after Phase 3)
**File:** `apps/web/src/components/workspace/WorkspaceShell.tsx`

- [x] Grip handle visual (3 vertical dots/lines on the divider)
- [x] Double-click divider → snap to 50/50 split
- [x] Smooth CSS transition during resize (`transition: width 150ms ease`)
- [x] `col-resize` cursor on hover
- [x] Divider highlight color on hover/active (subtle glow)
- [x] Panel collapse/expand with smooth animation

---

## PHASE 6: Integration & Polish (SERIAL - final)

**Estimated time:** 2-3 hrs
**Owner:** Both converge

### 6A. Startup Flow

1. Start OpenCode engine: `cd apps/opencode && npx tsx serve.ts`
   (or add to `package.json` scripts: `"opencode": "tsx apps/opencode/serve.ts"`)
2. Start Next.js: `cd apps/web && npm run dev`
3. Frontend checks `GET /global/health` on load → show connection indicator
4. If no providers configured → show provider setup dialog
5. Auto-create session on first connect

### 6B. Wire Everything

- [x] QueryBar `/` → `GET /command` (OpenCode commands)
- [x] QueryBar `@` → `client.find.files()` (OpenCode file search)
- [x] QueryBar `#` → `GET /experimental/tool/ids` (OpenCode tools)
- [x] QueryBar `!` → `client.session.shell()` (OpenCode shell)
- [x] Chat messages → SSE stream (`message.part.updated` events)
- [x] Permissions → `POST /session/:id/permissions/:pid`
- [x] Settings → `client.config.get/patch()`
- [x] Agent switch → `agent` field in prompt body
- [x] Model switch → `model` field in prompt body

### 6C. Coexistence with JuLia's 3D System

JuLia's existing 3D viewport, model parameters, and test runner stay intact:
- Keep `apps/api/` (FastAPI) running for 3D model endpoints
- Keep `Viewport3D.tsx` in the Tools tab
- Keep model file cards in Visions sub-tab
- OpenCode agent can reference JuLia 3D models via `@` file refs

### 6D. CSS Polish
- [x] Dark theme consistency
- [x] Glassmorphism on panels/cards
- [x] Responsive compact mode (1120px breakpoint)
- [x] Tab switch animations
- [x] Scrollbar styling
- [x] Focus rings for keyboard nav

### 6E. Add MIT License Attribution
**New file:** `apps/opencode/LICENSE`
```
OpenCode source code used under MIT License.
Copyright (c) OpenCode contributors.
See: https://github.com/anomalyco/opencode/blob/main/LICENSE
```

---

## Execution Matrix

```
TIME →   T0              T1              T2              T3              T4

Inst 1:  [Phase 0: Clone ]-→[Phase 1: SDK  ]-→[Phase 2: Query ]-→[Phase 4: Chat  ]-→┐
         & Extract          Hook+Provider     Bar Rework          Panel Rework       │
                                                                                      ├→[Phase 6]
Inst 2:  [wait            ]-→[Phase 3: Right Panel Tabs         ]-→[Phase 5: Slider ]-→┘
         (Phase 0 shared)    ToolsTab, SettingsTab, StoreTab
```

### PARALLEL sections:
- Phase 2 (QueryBar) + Phase 3 (Right Panel) — zero file overlap
- Phase 4 (Chat Panel) + Phase 5 (Slider) — zero file overlap

### SERIAL dependencies:
- Phase 0 must finish first (clone + extract)
- Phase 1 must finish before Phase 2 and Phase 4 (SDK hook needed)
- Phase 3 can start after Phase 0 if it stubs SDK imports
- Phase 6 after everything

---

## Codex Dispatch Prompts

### Instance 1: Phase 0 → 1 → 2 → 4

```
You are working on JuLia at C:\Users\jeshw\Downloads\dev\JuLia.
Read JuLia/plans/IMPLEMENTATION_PLAN.md for full context.

PHASE 0: Clone OpenCode repo and extract source files.
  git clone https://github.com/anomalyco/opencode.git opencode-upstream
  Copy src/ directories listed in the plan to apps/opencode/src/
  Copy SDK from packages/sdk/js/src/ to apps/opencode/sdk/
  Create package.json with AI SDK + Hono + Drizzle deps
  Port bun:sqlite → better-sqlite3 in storage/db.ts
  Create serve.ts entry point that boots the Hono server on port 4096

PHASE 1: Create SDK integration in the Next.js frontend.
  Add path alias @opencode/sdk in tsconfig.json
  Create apps/web/src/hooks/useOpenCode.ts — wraps SDK client
  Create apps/web/src/hooks/OpenCodeProvider.tsx — React context
  Create apps/web/src/types/opencode.ts — type re-exports
  Add NEXT_PUBLIC_OPENCODE_URL=http://localhost:4096 to .env

PHASE 2: Rewrite QueryBar.tsx
  Tri-trigger autocomplete: / commands, @ files, # tools
  Icon buttons: (+) (!) and (→) matching wireframe
  Placeholder: ".. Type Here:)"
  Hint text: "/ for commands - @ for files - # for Tools"
  Integration: prompt_async for messages, shell() for !commands

PHASE 4: Rewrite AgentChatPanel.tsx
  Part-based message rendering (text, reasoning, tool, step, patch)
  Create MessageRenderer.tsx, ToolPartCard.tsx, PermissionDialog.tsx
  a/s/d/f keyboard navigation (when input not focused)
  Agent status bar with model/token display
  Session management (create, switch, undo/redo, abort)
```

### Instance 2: Phase 3 → 5

```
You are working on JuLia at C:\Users\jeshw\Downloads\dev\JuLia.
Read JuLia/plans/IMPLEMENTATION_PLAN.md for full context.

PHASE 3: Rewrite ContextPanel.tsx as tabbed container.
  Top tabs: [Tools] [Settings] [Store]
  Create ToolsTab.tsx — keeps existing Visions/Input file cards,
    adds [Visions] [Input] sub-tabs and Filter.
    Also shows OpenCode tool list with permission badges.
  Create SettingsTab.tsx — OpenCode config editor inline.
    Sections: Providers, Models, Agents, Permissions, Theme,
    Compaction, MCP. Fetches from /config, auto-saves on change.
  Create StoreTab.tsx — MCP server browser, custom tools list,
    skills list. Fetches from /mcp.

  Reference opencode-upstream/packages/app/src/components/settings-*.tsx
  for SolidJS patterns, convert to React.

PHASE 5: Enhance WorkspaceShell.tsx slider.
  Grip handle visual, double-click snap to 50/50,
  smooth CSS transitions, col-resize cursor.
```

---

## File Change Summary

| File | Phase | Action |
|------|-------|--------|
| `apps/opencode/` | 0 | **NEW** directory with extracted OpenCode engine |
| `apps/opencode/sdk/` | 0 | **NEW** directory with copied SDK source |
| `apps/opencode/serve.ts` | 0 | **NEW** server entry point |
| `apps/opencode/package.json` | 0 | **NEW** engine dependencies |
| `opencode.json` | 0 | **NEW** OpenCode config |
| `opencode-upstream/` | 0 | Git clone (reference) |
| `apps/web/tsconfig.json` | 1 | MODIFY — add SDK path alias |
| `apps/web/.env` | 1 | MODIFY — add OPENCODE_URL |
| `apps/web/src/hooks/useOpenCode.ts` | 1 | **NEW** |
| `apps/web/src/hooks/OpenCodeProvider.tsx` | 1 | **NEW** |
| `apps/web/src/types/opencode.ts` | 1 | **NEW** |
| `apps/web/src/components/workspace/QueryBar.tsx` | 2 | REWRITE |
| `apps/web/src/components/workspace/ContextPanel.tsx` | 3 | REWRITE (tab shell) |
| `apps/web/src/components/workspace/ToolsTab.tsx` | 3 | **NEW** |
| `apps/web/src/components/workspace/SettingsTab.tsx` | 3 | **NEW** |
| `apps/web/src/components/workspace/StoreTab.tsx` | 3 | **NEW** |
| `apps/web/src/components/workspace/AgentChatPanel.tsx` | 4 | REWRITE |
| `apps/web/src/components/workspace/MessageRenderer.tsx` | 4 | **NEW** |
| `apps/web/src/components/workspace/ToolPartCard.tsx` | 4 | **NEW** |
| `apps/web/src/components/workspace/PermissionDialog.tsx` | 4 | **NEW** |
| `apps/web/src/components/workspace/WorkspaceShell.tsx` | 5 | MODIFY |
| `apps/web/src/app/globals.css` | ALL | MODIFY |

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Bun→Node porting in storage/db.ts | Blocks engine boot | `better-sqlite3` is API-compatible; 1hr port |
| Import path resolution across modules | Build errors | Use tsconfig paths + careful relative imports |
| OpenCode server port conflicts | Can't connect | Configurable via `opencode.json` and env var |
| SolidJS→React conversion for reference code | Slow | Only reference for patterns, write fresh React |
| Large provider.ts (48KB) may have runtime issues | Memory | Lazy-load providers, only init configured ones |
| OpenCode updates break extracted code | Drift | Pin to a git tag; periodically pull upstream |

---

## Estimated Effort

| Phase | Complexity | Time | Depends On |
|-------|-----------|------|-----------|
| Phase 0: Clone & Extract | Medium | 1 hr | — |
| Phase 1: SDK Integration | High | 2-3 hrs | Phase 0 |
| Phase 2: Query Bar | Medium-High | 2-3 hrs | Phase 1 |
| Phase 3: Right Panel Tabs | High | 3-4 hrs | Phase 0 |
| Phase 4: Agent Chat | High | 3-4 hrs | Phase 1 |
| Phase 5: Slider | Low | 1 hr | Phase 3 |
| Phase 6: Integration | Medium | 2-3 hrs | All |
| **Total** | | **14-19 hrs** | |
| **With 2x parallelism** | | **~9-11 hrs** | |
