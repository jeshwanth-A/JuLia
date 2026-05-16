# Forge IRB v2 — Visual Direction Spec (Phase 3)

> Status: Phase 3 complete. Grounded in real `/workspace` UI.
> Contract: `extra/docs/forge-irb-v2-resource-contract.md`
> Supersedes: Previous exploratory visual direction and `extra/demos/irb-v2/` prototype.
> Purpose: Definitive implementation spec for Phase 5 frontend work.
> Phase 30 note: this is a completed historical implementation spec. Current product truth is in `GLANCE.md`: response controls are always-present/unlabeled in the UI, the visible `IRB`/simple-mode toggle is gone, and `ResponseInteractionView.tsx` is removed from the shipped workspace.

---

## 1. Design Principles

- **Single-purpose surface.** The IRB is a small dynamic bar attached to a response, not a control center.
- **Show, don't clutter.** Default compact; expand only when interaction is required.
- **Resources are visible.** Files, tools, and runnable files appear as clickable chips or cards — never as raw JSON or hidden metadata.
- **Bounded questions.** Only six canonical block types. No arbitrary generated UI.
- **Mode clarity.** Forge Chooses and I Choose are visually distinct with unique kicker copy, status dots, and action sets.
- **Workspace-native.** Uses existing CSS custom properties, font stacks, and surface layers from `globals.css`. No standalone design system.

---

## 2. Placement Inside The Real Workspace

The workspace has three panels managed by `WorkspaceShell.tsx`:

```
┌──────────┬────────────────────┬──────────────┐
│ Sidebar  │   Chat Panel       │ Context Panel│
│ (nav)    │ (AgentChatPanel)   │ (Files/Pgms/ │
│          │                    │  Tools/Forge) │
└──────────┴────────────────────┴──────────────┘
```

The IRB lives **inside the Chat Panel** in two locations:

### 2.1 Inline IRB (inside MessageStream)

Rendered by `MessageRenderer.tsx` when it encounters a `forge_irb_v2` annotation on an assistant message. Appears directly below the message content, visually attached.

```
.workspace-chat-frame
  └── MessageStream (scrollable)
       ├── [user message]
       ├── [assistant message]
       │   └── MessageRenderer
       │       ├── text parts
       │       └── ForgeIrbInline ← NEW (renders ForgeIrbCanvas)
       └── messagesEndRef
```

### 2.2 Dock IRB (inside workspace-chat-dock)

A compact summary strip shown in the dock area above the QueryBar when the current session has an active IRB needing attention (status `waiting` or `blocked`).

```
  └── .workspace-chat-dock
       ├── generating indicator (existing)
       ├── alerts (existing)
       ├── ForgeIrbDock ← REPLACES QueryInteractionDock
       └── QueryBar composer (existing)
```

### 2.3 Mobile / Compact Layout

On compact layout (`<1120px`), the workspace shows one panel at a time via `workspace-compact-switcher`. The IRB renders identically inside the chat panel — no separate mobile IRB component. All IRB layouts switch to single-column at `≤920px` viewport width.

---

## 3. Component Replacement Map

| Old Component | Action | New Component |
|---|---|---|
| `ResponseInteractionView.tsx` (38KB, 985 lines) | **REPLACE** | `ForgeIrb.tsx` — renders `ForgeIrbCanvas`, only 6 block types |
| `QueryInteractionDock.tsx` (3KB) | **REPLACE** | `ForgeIrbDock.tsx` — compact dock strip |
| `types/interaction.ts` | **REPLACE** | `types/forgeIrb.ts` — `ForgeIrbCanvas`, actions, resources |
| `MessageRenderer.tsx` line 152 (`response_interaction_v1` check) | **UPDATE** | Render `forge_irb_v2` annotations via `ForgeIrbInline` |
| `AgentChatPanel.tsx` props: `activeInteraction`, `showResponseInteractionBar`, `onInteractionSubmit` | **UPDATE** | `activeIrb`, `onIrbAction` |
| `useAgentChatController` interaction logic | **UPDATE** | Read `irb` from response envelope instead of `response_interaction` |
| `queryBarUtils.ts` `interactionPhaseLabel()` | **REMOVE** | IRB has own kicker/label logic |

### 3.1 Envelope Ingestion Migration (Critical for Phase 5)

The current frontend reads IRB canvases exclusively from the `response_interaction` key using the `response_interaction_v1` schema. Phase 5 must update **every** ingestion path to also (or exclusively) read `forge_irb_v2`:

| File | Current code | Phase 5 change |
|---|---|---|
| `useAgentChatController.ts` L371-378 | Scans annotations for `schema === "response_interaction_v1"` to populate `activeInteraction` | Must also match `schema === "forge_irb_v2"` and parse into `ForgeIrbCanvas` |
| `useAgentChatController.ts` L1035-1051 | Reads `response.response_interaction` from API response envelopes (`applyResponseInteraction`, `continueResponseInteraction`) | New IRB API routes (`/api/agent/irb/*`) should return `response.irb` with `forge_irb_v2` schema. Controller must read `response.irb ?? response.response_interaction` for migration period. |
| `agentChatHelpers.ts` L337 | Passes `response_interaction_state` in captured turn context | Phase 5 should pass `irb_state` alongside `response_interaction_state` until v1 is fully removed |
| `agentChatHelpers.ts` L558 | Reads setting `plugin.loop.show_response_interaction_bar` | Rename to `plugin.loop.show_irb` but keep backward-compatible fallback read |
| `agentChatHelpers.ts` L742-750 | `filterTranscriptAnnotations()` filters out `response_interaction_v1` annotations | Must also filter `forge_irb_v2` annotations (they are rendered by `ForgeIrbInline`, not as transcript text) |
| `useAgentChatController.ts` L631 | Reads `selectedTask.response_interaction` for task board | Must read `selectedTask.irb ?? selectedTask.response_interaction` |

> **Rule:** During the migration period, frontend must accept _both_ `response_interaction_v1` and `forge_irb_v2` schemas. The new IRB component renders `forge_irb_v2`; the old `ResponseInteractionView` (kept temporarily) renders `response_interaction_v1`. Once Phase 4 backend fully emits `forge_irb_v2`, the old code is removed in Phase 6.
| `queryBarTypes.ts` `DockPreviewChip` | **UPDATE** | Derive chips from `ForgeIrbCanvas.resources` |

### Old Block Types Removed

These old `ResponseInteractionView` block types have no equivalent in the new IRB:

`image`, `video`, `file_preview`, `program_preview`, `model_preview`, `workspace_preview`, `artifact_preview`, `card`, `section`, `container`, `choice_group` (renamed to `choose`), `config_form` (renamed to `configuration`)

### New Block Types (canonical six only)

`text`, `resource`, `choose`, `toggle`, `configuration`, `tool_approval`

---

## 4. IRB Shell Anatomy

The IRB has three visual zones:

```
┌─ IRB Shell ──────────────────────────────────────────────┐
│ HEAD: [●] KICKER LABEL    Title          [Status Pill]   │
│       Summary text (optional, muted)                     │
├──────────────────────────────────────────┬────────────────┤
│ BODY: Block list                        │ ACTIONS:       │
│  ┌─ text block ─────────────────────┐   │ [Submit & ▶]   │
│  │ Message content                  │   │ [Fill recs]    │
│  └──────────────────────────────────┘   │ [Open all]     │
│  ┌─ resource block ─────────────────┐   │                │
│  │ [📄 brief.md] [🔧 write_file]   │   │                │
│  └──────────────────────────────────┘   │                │
│  ┌─ choose block ───────────────────┐   │                │
│  │ (Option A) (Option B) (Option C) │   │                │
│  └──────────────────────────────────┘   │                │
├──────────────────────────────────────────┴────────────────┤
│ (mobile: actions stack full-width below blocks)           │
└──────────────────────────────────────────────────────────┘
```

Desktop: `grid-template-columns: 1fr auto` — blocks fill left, actions stack right.
Mobile (≤920px): single column, actions full-width below blocks.

### IRB Mini (Compact / Dock)

Post-completion or dock preview. Single row:

```
[● Continued] Forge chose these options   [📄 brief.md] [🔧 write_file]   [View ▾]
```

---

## 5. CSS Variable Mapping

All IRB styles use existing `globals.css` custom properties. New IRB-specific variables are defined as overrides only when the existing palette doesn't cover a need.

### Surfaces

| Element | CSS Value |
|---|---|
| IRB shell background | `var(--app-surface-raised)` |
| IRB shell border | `1px solid var(--app-border-subtle)` |
| IRB shell active border | `1px solid color-mix(in srgb, var(--app-accent) 40%, var(--app-border) 60%)` |
| Block card background | `var(--app-surface-panel)` |
| Input background | `var(--app-bg-inset)` |
| Input border | `1px solid var(--app-border)` |
| Input focus ring | `box-shadow: 0 0 0 3px color-mix(in srgb, var(--app-accent) 16%, transparent)` |

### Typography

| Element | Style |
|---|---|
| Font family | `var(--workspace-font-family)` |
| Kicker label | `0.72rem`, `font-weight: 700`, `letter-spacing: 0.08em`, `text-transform: uppercase` |
| Title | `0.95rem`, `font-weight: 700` |
| Summary / subtitle | `0.85rem`, `color: var(--app-text-muted)` |
| Block label | `0.85rem`, `font-weight: 700` |
| Block description | `0.82rem`, `color: var(--app-text-muted)` |
| Mono metadata | `0.74rem`, `font-family: monospace` |

### New IRB Color Tokens

Define these in `:root` alongside existing variables:

```css
:root {
  --irb-teal: #13c8a7;
  --irb-teal-glow: rgba(19, 200, 167, 0.7);
  --irb-teal-bg: rgba(19, 200, 167, 0.15);
  --irb-teal-border: rgba(19, 200, 167, 0.38);
  --irb-amber: #ffb86b;
  --irb-amber-glow: rgba(255, 184, 107, 0.7);
  --irb-amber-bg: rgba(255, 184, 107, 0.12);
  --irb-amber-border: rgba(255, 184, 107, 0.4);
  --irb-red: #ff6b7a;
  --irb-red-glow: rgba(255, 107, 122, 0.7);
  --irb-red-bg: rgba(255, 107, 122, 0.12);
  --irb-red-border: rgba(255, 107, 122, 0.4);
  --irb-accent: var(--app-accent);
  --irb-accent-bg: rgba(124, 92, 255, 0.18);
  --irb-accent-border: rgba(124, 92, 255, 0.42);
}
```

---

## 6. Status Visual System

### Status Dots

Small filled circle (8×8px) with `box-shadow` glow, displayed in the IRB head.

| Status | Dot color | Glow | Label |
|---|---|---|---|
| `continued` | `var(--irb-teal)` | `0 0 6px var(--irb-teal-glow)` | Continued |
| `filled` | `var(--irb-teal)` | same | Filled |
| `waiting` | `var(--irb-amber)` | `0 0 6px var(--irb-amber-glow)` | Waiting |
| `submitted` | `var(--irb-teal)` | same | Submitting… |
| `blocked` | `var(--irb-red)` | `0 0 6px var(--irb-red-glow)` + `animation: irb-pulse 2s infinite` | Blocked |

### Kicker Colors

| Mode / State | Kicker color | Example copy |
|---|---|---|
| `forge_choose` continued | `var(--irb-teal)` | "Forge chose these options" |
| `forge_choose` blocked | `var(--irb-red)` | "Approval required" |
| `user_choose` waiting | `var(--irb-amber)` | "Waiting for your input" |
| `user_choose` filled | `var(--irb-teal)` | "Recommendations applied" |
| Compact completed | `var(--irb-teal)` | "Completed" |

### Badge Variants

Used for resource status and risk labels:

| Variant | Border | Background | Use |
|---|---|---|---|
| Teal | `var(--irb-teal-border)` | `var(--irb-teal-bg)` | available, completed, enabled |
| Amber | `var(--irb-amber-border)` | `var(--irb-amber-bg)` | planned, pending, in progress |
| Accent | `var(--irb-accent-border)` | `var(--irb-accent-bg)` | interactive, user-controlled |
| Danger | `var(--irb-red-border)` | `var(--irb-red-bg)` | missing, failed, blocked, destructive |
| Neutral | `var(--app-border)` | `rgba(255,255,255,0.04)` | default, informational |

---

## 7. Block Type Visual Specs

### 7.1 Text Block

Left-border accent bar (3px) indicating tone. No interactive controls.

| Tone | Border color |
|---|---|
| `neutral` | `var(--irb-accent)` |
| `success` | `var(--irb-teal)` |
| `warning` | `var(--irb-amber)` |
| `error` | `var(--irb-red)` |

CSS: `padding: 10px 14px; border-left: 3px solid {tone-color}; background: var(--app-surface-panel); border-radius: 0 6px 6px 0;`

### 7.2 Resource Block

References items from `ForgeIrbCanvas.resources`. Three display modes:

**Chips** (default): Inline wrapped row of pill-shaped tags.
```
[📄 brief.md  AVAILABLE]  [🔧 write_file  ENABLED]  [▶ verify.py  PLANNED]
```
CSS: `display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; border: 1px solid {variant-border}; background: {variant-bg}; font-size: 0.78rem; font-weight: 600; cursor: pointer;`

**Cards**: Grid of bordered cards. Desktop: 3 columns. Mobile: 1 column.
```
┌────────────────────────────┐
│ FILE          [AVAILABLE]  │ ← kind + status badge
│ Product brief              │ ← title (bold)
│ files/brief.md             │ ← location (mono, muted)
│ text/markdown · 2.4 KB     │ ← metadata (mono, muted)
└────────────────────────────┘
```
CSS: `background: var(--app-surface-panel); border: 1px solid var(--app-border-subtle); border-radius: 8px; padding: 12px; transition: border-color 140ms, transform 140ms; &:hover { border-color: color-mix(in srgb, var(--app-accent) 40%, var(--app-border) 60%); transform: translateY(-1px); }`

**List**: Vertical stack of chip-style rows.

### Resource Icons

| Kind | Icon | Click target |
|---|---|---|
| `file` | 📄 | Opens Files panel with the specific file selected |
| `tool` | 🔧 | Opens Tools panel with the specific tool highlighted |
| `runnable_file` | ▶ | Opens Programs panel with the specific program targeted |

### Resource Open Dispatch (Critical for Phase 5)

Resource clicks must use the **existing targeted navigation paths**, not just `setResourceSubTab()` + `setContextOpen(true)`. The workspace already has precision open mechanisms:

| Kind | Dispatch mechanism | Source |
|---|---|---|
| `file` | `setContextOpen(true)` → `setResourceSubTab("files")` → `setInteractionFileRequest({ path, requestId })` | `useAgentChatController.ts` L570-572 (`RIC_OPEN_FILE_EVENT` handler) |
| `runnable_file` | `setContextOpen(true)` → `setResourceSubTab("programs")` → `setInteractionProgramRequest({ path, programId, requestId })` | `useAgentChatController.ts` L582-588 (`RIC_RUN_PROGRAM_EVENT` handler) |
| `tool` | `setContextOpen(true)` → `setResourceSubTab("tools")` | Direct panel switch (no targeted open mechanism exists yet for individual tools) |

The IRB resource chip click handler should dispatch `RIC_OPEN_FILE_EVENT` / `RIC_RUN_PROGRAM_EVENT` custom events (as the old `ResponseInteractionView` did), which the controller already listens for. This ensures the correct file or program opens in the context panel — not just the panel tab.

```typescript
// Resource chip click → dispatch targeted open event
function handleResourceClick(resource: ForgeIrbResource) {
  if (resource.kind === 'file' && resource.path) {
    window.dispatchEvent(new CustomEvent(RIC_OPEN_FILE_EVENT, {
      detail: { path: resource.path },
    }));
  } else if (resource.kind === 'runnable_file') {
    window.dispatchEvent(new CustomEvent(RIC_RUN_PROGRAM_EVENT, {
      detail: { path: resource.path, program_id: resource.id },
    }));
  } else if (resource.kind === 'tool') {
    // No targeted event exists yet; fall back to panel switch
    setContextOpen(true);
    setResourceSubTab('tools');
  }
}
```

### 7.3 Choose Block

Horizontal row of pill buttons.

- **Selected**: `border: 1px solid var(--irb-teal-border); background: var(--irb-teal-bg); color: var(--app-text);`
- **Unselected**: `border: 1px dashed var(--app-border); background: transparent;`
- **Disabled**: `opacity: 0.5; cursor: not-allowed;`

`single` selection: clicking one deselects others.
`multiple` selection: clicking toggles individually.

CSS: `padding: 6px 14px; border-radius: 999px; font-size: 0.82rem; font-weight: 600; transition: border-color 120ms, background 120ms; cursor: pointer;`

### 7.4 Toggle Block

Vertical list of toggle items:
- Left: label (bold) + description (muted, smaller)
- Right: iOS-style switch (42×24px, teal background when on)

CSS switch: `width: 42px; height: 24px; border-radius: 12px; background: var(--app-surface-muted); transition: background 160ms, transform 160ms; &.on { background: var(--irb-teal); } .thumb { width: 18px; height: 18px; border-radius: 50%; background: white; transform: translateX(3px); &.on { transform: translateX(21px); } }`

### 7.5 Configuration Block

Two-column form grid (single column on mobile). Field types:

| Type | Renders as |
|---|---|
| `string` | Text input |
| `multiline` | Textarea (spans full width) |
| `number` | Number input |
| `boolean` | Toggle switch |
| `choice` / `multi_choice` | Select dropdown |
| `path`, `file_ref`, `tool_ref`, `runnable_file_ref` | Text input with placeholder |

Inputs: `background: var(--app-bg-inset); border: 1px solid var(--app-border); border-radius: 6px; padding: 8px 12px; font-size: 0.88rem; &:focus { border-color: var(--app-accent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--app-accent) 16%, transparent); }`

AI recommendation indicator: When a field has a Forge recommendation, show a small `✨ AI` badge next to the label if the value matches the recommendation, or a "Use AI ↗" button if it doesn't.

### 7.6 Tool Approval Block

Shield icon (🛡️) + "Tools require approval" header. Vertical list of approval items showing:

- Tool name (bold) + reason/description (muted)
- Risk badge (color-coded pill using badge variants)

Risk styling:

| Risk | Badge variant |
|---|---|
| `low` | Teal |
| `medium` | Amber |
| `high` | Danger |
| `destructive` | Danger + bold border |

**Block-level vs top-level approval actions — deduplication rule:**

The tool approval block renders inline "Approve all" / "Deny all" buttons (teal / danger style) for quick bulk action _within the block_. The top-level IRB action bar also renders "Approve & continue" (primary) and "Deny & stop" (danger) when the IRB status is `blocked`.

These are **not duplicates** — they serve different purposes:
- **Block-level** "Approve all" / "Deny all" → toggles approval state on the tool items (local UI state change)
- **Top-level** "Approve & continue" / "Deny & stop" → submits the approval decision to the backend and continues/stops the turn

If there is only one `tool_approval` block and no other interactive blocks, Phase 5 may **omit** the block-level buttons and let the top-level actions handle everything. The block-level buttons are only needed when the IRB has multiple blocks and the user wants to approve tools before filling other fields.

---

## 8. Action Button Hierarchy

| Style | Use | CSS |
|---|---|---|
| **Primary** | Submit & continue, Approve & continue | `background: linear-gradient(135deg, var(--app-accent), color-mix(in srgb, var(--app-accent) 80%, var(--irb-teal))); color: white; box-shadow: 0 2px 8px color-mix(in srgb, var(--app-accent) 30%, transparent);` |
| **Teal** | Approve all | `border: 1px solid var(--irb-teal-border); background: var(--irb-teal-bg); color: var(--irb-teal);` |
| **Danger** | Deny all, Deny & stop | `border: 1px solid var(--irb-red-border); background: var(--irb-red-bg); color: var(--irb-red);` |
| **Secondary** | Fill recommendations, Open, Apply | `border: 1px solid var(--app-border); background: var(--app-surface-panel);` |
| **Ghost** | View choices, Clear | `background: transparent; color: var(--app-text-muted);` |
| **Disabled** | Already submitted | `opacity: 0.5; cursor: not-allowed;` |

All buttons: `padding: 8px 16px; border-radius: 8px; font-size: 0.82rem; font-weight: 600; transition: all 120ms; cursor: pointer;`

Actions stack vertically right-side (desktop) or full-width below blocks (mobile).

---

## 9. Interaction Copy Guide

### Kicker Copy

| Mode | Active copy | Completed copy |
|---|---|---|
| `forge_choose` | "Forge chose these options" | "Forge chose these options" |
| `user_choose` | "Waiting for your input" | "Your selections" |

### Action Labels

| Action type | Label | Style |
|---|---|---|
| `fill_with_recommendations` | "Fill with Forge recommendations" | Secondary |
| `submit_and_continue` | "Submit & continue" | Primary |
| `continue` | "Continue" | Primary |
| `apply_state` | "Apply" | Secondary |
| `approve_tools` | "Approve & continue" | Primary |
| `deny_tools` | "Deny & stop" | Danger |
| `open_resource` | "Open" / "Open all" | Ghost |

### Status Subtitle Copy

| Status | Copy |
|---|---|
| `waiting` | "Nothing continues until you submit." |
| `filled` | "Forge recommendations applied. You can still edit before submitting." |
| `submitted` | "Submitted. Forge is continuing with your selections." |
| `continued` | "Filled from recommendations and submitted automatically." |
| `blocked` | "Forge cannot continue until you approve or deny the tools below." |

---

## 10. State-By-State Behavior

### 10.1 Forge Chooses — Continued (happy path)

- IRB inline: compact by default (mini mode)
- Kicker: teal dot + "Forge chose these options"
- Resource chips visible (inline row)
- All controls disabled / read-only
- "View choices" ghost button → expands to show full block list
- Dock: not shown (no action needed)

### 10.2 Forge Chooses — Blocked (governance)

- IRB inline: expanded by default
- Kicker: red dot + pulsing + "Approval required"
- Tool approval block shown with risk badges
- Actions: "Approve & continue" (primary) + "Deny & stop" (danger)
- Dock: compact strip with red dot + "Approval required" + "Show" button

### 10.3 I Choose — Waiting

- IRB inline: expanded by default
- Kicker: amber dot + "Waiting for your input"
- Interactive blocks (choose, toggle, config, resource)
- Actions: "Fill with Forge recommendations" (secondary) + "Submit & continue" (primary, may be disabled until required fields filled)
- Dock: compact strip with amber dot + "Input needed" + "Show" button

### 10.4 I Choose — Filled

- Same layout as waiting
- Kicker: teal dot + "Recommendations applied"
- Fields show `✨ AI` badges where recommendations match
- User can still edit before submitting
- Actions: "Submit & continue" (primary, enabled)

### 10.5 Submitted (transient)

- Controls disabled, dot teal
- Kicker: "Submitting…"
- May show subtle loading shimmer on the IRB shell border
- Transitions to `continued` or `blocked`

### 10.6 Blocked — Missing Resources

- Red dot + "Action required"
- Text block explaining the missing/invalid state
- Resource block showing missing items with danger badges
- No "Approve" buttons (this is a data problem, not governance)

---

## 11. Compact/Expanded Rules

| Condition | Display |
|---|---|
| `continued` + `forge_choose` | Compact (mini) with resource chips |
| `waiting` or `blocked` | Expanded with active controls |
| `filled` | Expanded with active controls |
| `continued` + `user_choose` | Compact (mini) with "Your selections" summary |
| User clicks "View choices" on compact | Expand to full view |
| User clicks collapse on expanded | Return to compact |

---

## 12. Animation & Transitions

| Element | Transition |
|---|---|
| Choice selection | `border-color 120ms, background 120ms` |
| Toggle switch | `transform 160ms ease, background 160ms ease` |
| Input focus ring | `border-color 120ms, box-shadow 120ms` |
| Blocked dot pulse | `@keyframes irb-pulse { 0%, 100% { opacity: 1 } 50% { opacity: 0.5 } }` `2s infinite` |
| Button hover | `all 120ms` |
| IRB expand/collapse | `max-height 200ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity 150ms ease` |
| Resource chip hover | `transform 100ms; translateY(-1px)` |

---

## 13. CSS Class Naming Convention

All new classes use `.irb-` prefix (not `.ric-` which stays on old code until Phase 6 cleanup).

```
.irb                        — shell
.irb--mini                  — compact variant
.irb--expanded              — expanded variant
.irb__head                  — head zone
.irb__kicker                — mode kicker label
.irb__title                 — title text
.irb__summary               — subtitle/summary
.irb__status                — status pill container
.irb__status-dot            — status dot circle
.irb__status-label          — status text label
.irb__body                  — body zone (grid: 1fr auto)
.irb__blocks                — block list column
.irb__actions               — action button column
.irb-block                  — generic block wrapper
.irb-block__label           — block label
.irb-block__desc            — block description
.irb-text                   — text block
.irb-resource               — resource block
.irb-resource__chips        — chip row
.irb-resource__cards        — card grid
.irb-chip                   — resource chip
.irb-chip--file             — file chip
.irb-chip--tool             — tool chip
.irb-chip--runnable         — runnable file chip
.irb-card                   — resource card
.irb-choose                 — choose block
.irb-choose__options        — option row
.irb-choose-btn             — choose option button
.irb-choose-btn--selected   — selected state
.irb-toggle                 — toggle block
.irb-toggle__track          — switch track
.irb-toggle__thumb          — switch thumb
.irb-config                 — configuration block
.irb-config__grid           — form grid
.irb-config-field           — form field wrapper
.irb-config-field__input    — form input
.irb-approval               — tool approval block
.irb-approval__list         — approval item list
.irb-approval__item         — single tool approval row
.irb-approval__risk         — risk badge
.irb-btn                    — action button base
.irb-btn--primary           — primary action
.irb-btn--teal              — teal action
.irb-btn--danger            — danger action
.irb-btn--ghost             — ghost action
.irb-badge                  — status/risk badge
.irb-badge--teal            — teal badge variant
.irb-badge--amber           — amber badge variant
.irb-badge--danger          — danger badge variant
.irb-badge--accent          — accent badge variant
.irb-dock                   — dock compact strip
.irb-dock__dot              — dock status dot
.irb-dock__label            — dock summary label
.irb-dock__chips            — dock resource chip row
.irb-dock__toggle           — dock expand/collapse button
```

---

## 14. New File Structure For Phase 5

```
dev/frontend/src/
├── types/
│   └── forgeIrb.ts              ← ForgeIrbCanvas, actions, resources, blocks
├── components/workspace/
│   ├── irb/
│   │   ├── ForgeIrb.tsx         ← Main IRB renderer (replaces ResponseInteractionView)
│   │   ├── ForgeIrbDock.tsx     ← Compact dock strip (replaces QueryInteractionDock)
│   │   ├── ForgeIrbInline.tsx   ← Wrapper for message-attached IRB
│   │   ├── blocks/
│   │   │   ├── IrbTextBlock.tsx
│   │   │   ├── IrbResourceBlock.tsx
│   │   │   ├── IrbChooseBlock.tsx
│   │   │   ├── IrbToggleBlock.tsx
│   │   │   ├── IrbConfigBlock.tsx
│   │   │   └── IrbApprovalBlock.tsx
│   │   ├── IrbActionBar.tsx     ← Action button strip
│   │   ├── IrbResourceChip.tsx  ← Reusable chip component
│   │   ├── IrbResourceCard.tsx  ← Reusable card component
│   │   └── IrbBadge.tsx         ← Status/risk badge
│   └── ...existing files...
```

---

## 15. What Is NOT In This Design

Per Phase 3 scope and the frozen contract:

- ❌ No agent type selector
- ❌ No model picker
- ❌ No multi-agent controls
- ❌ No old taskation language ("work items", "task graph" inside IRB)
- ❌ No first-class ProgramRecord UI
- ❌ No dynamic tool create/edit/delete UI
- ❌ No compatibility rendering for `response_interaction_v1` canvases
- ❌ No standalone HTML demo dependency
- ❌ No React implementation (that's Phase 5)

---

## 16. Phase 5 Handoff Notes

These items are **not** part of the visual design but are critical implementation notes that Phase 5 must address:

1. **Envelope ingestion migration** (Section 3.1): Frontend must read `forge_irb_v2` schema from both annotation arrays and API response envelopes. Dual-schema support required during migration.
2. **Resource dispatch** (Section 7.2): Resource chip clicks must use `RIC_OPEN_FILE_EVENT` / `RIC_RUN_PROGRAM_EVENT` custom events — not just panel tab switching — so the correct file/program opens in the context panel.
3. **Approval deduplication** (Section 7.6): Block-level and top-level approval buttons have different semantics. Simplify to top-level only when there's a single `tool_approval` block with no sibling interactive blocks.
4. **Settings key migration**: `plugin.loop.show_response_interaction_bar` → `plugin.loop.show_irb` with backward-compatible fallback read.
5. **GLANCE.md sync**: Update GLANCE.md to reflect Phase 3 completion and the new `irb/` component tree added in Phase 5.

---

## 17. Contract Alignment Checklist

| Contract requirement | Visual direction coverage |
|---|---|
| Six canonical block types | ✅ Section 7: all six specified |
| `forge_choose` and `user_choose` modes | ✅ Section 10: state-by-state for both modes |
| All five statuses | ✅ Section 6 + 10: waiting, filled, submitted, continued, blocked |
| File/tool/runnable_file resource kinds | ✅ Section 7.2: icons, chip/card display |
| Resource status badges | ✅ Section 6: teal/amber/accent/danger/neutral variants |
| Tool approval inside IRB | ✅ Section 7.6: shield icon, risk badges, bulk actions |
| Apply vs continue semantics | ✅ Section 9: action labels and styles |
| Compact/expanded states | ✅ Section 11: rules table |
| Desktop + mobile layouts | ✅ Section 2.3 + throughout: breakpoints documented |
| Grounded in real /workspace | ✅ Section 2: component hierarchy, CSS variables, file paths |
| Component replacement map | ✅ Section 3: every old component → new component |
| No standalone HTML dependency | ✅ Section 15: confirmed |
