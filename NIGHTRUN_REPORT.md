# Nightrun report: Fora frontend UI polish

Branch `nightrun/fora-frontend-20261001-0111` (worktree `.worktrees/fora-20261001-0111`). It is not merged, pushed, or deployed.
Scope: `harness/fora/frontend` (Next.js 15, React 19, Tailwind v4). Run window: 01:11–01:28 IST, 2026-10-01.

## Direction

The direction was "instrument, not dashboard": Fora is where one operator works all day, briefing and watching an agent. The chrome stays out of the way so the transcript leads.

- The accent (`var(--primary)`) is only for the primary action, selection, keyboard focus, and live or running state. Everything else is neutral.
- Hierarchy comes from type weight and size and from spacing on a 4px grid, not from boxes nested in boxes. Radii follow the existing system: 6px for controls, 8px for boxes, 10px for large surfaces.
- Status never relies on colour alone: there is always a dot or icon plus text. Counts, tokens and durations use `tabular-nums`.
- Decorative `uppercase tracking-*` eyebrows became sentence-case headings, weight 600. The text in the DOM is unchanged, so tests and snapshots keep matching.
- Accessibility floor: every icon-only button has `aria-label`/`title`; toggles, expanders and selected rows have `aria-pressed`, `aria-expanded` and `aria-selected`/`aria-current`; dialogs have `role="dialog"` and `aria-modal`; focus is visible; decorative motion is behind `motion-safe:`.
- Nothing was removed. Setting keys, props, exports, data-testids and keyboard handling were left alone.

## What changed, by area

**Global system: `src/app/globals.css`**
- The old universal `*:focus-visible { outline … !important }` is replaced by a zero-specificity `:where(a[href], button, input, …, [role=tab|option|switch|…], [tabindex]):focus-visible` ring in `var(--app-focus, var(--app-accent))`, which follows the user's accent.
- Component rules can refine the ring now. `outline: none` was removed from the `:focus-visible` rules on `.sidebar-brand-button`, `.multi-agent-graph__resource--button` and `.super-agent-graph__control`, and `.query-model-select:focus-visible` gets an explicit ring.
- `.sessions-overview__search:focus-within` gets an accent border, and `.sidebar-session-title-input:focus` uses the accent colour instead of `#ffffff`.
- Added a `::selection` accent tint, `font-kerning`, `cursor: not-allowed` on disabled controls, and thin token-coloured scrollbars for Firefox only. A reduced-motion rule already existed.
- There is also a follow-up pass on work-view and sidebar selectors (see the commit log).

**Query bar and Options: `QueryBar.tsx`, `queryBar/*`, `QueryOptionsPanel.tsx`**
- Shared focus and disabled classes on attach, draw, options, audio, mic and send.
- The Options trigger has `aria-haspopup="dialog"`, the transcribing spinner is `motion-safe:animate-spin`, and the drop notice has `role="status"`.
- In Options, tabs are linked to the tab panel with `aria-controls`/`id`, key show/hide and thinking buttons have `aria-pressed`, and "Remove heading N" has a label. Spacing is on the 4px grid, and helper text uses muted tokens instead of opacity.

**Chat stream: `chat/*`**
- The four status-bar selects got accessible names: Session, Agent, Model and Reasoning effort.
- Removed the status glows and the uppercase brain label. Tokens use `tabular-nums`.
- The fullscreen toggle has `aria-pressed`, the follow-up input has a label, and "..." became "…".
- Removed an unused `extractDisplayRecordExportText` import.

**Message and tool rendering: `MessageRenderer`, `ToolPartCard`, `ThinkingDisplay`, `PermissionDialog`, `ProposalCard`, `AgentChatPanel`**
- `aria-expanded` and `aria-pressed` on the expanders and view toggles.
- Removed gradients and accent-heavy borders; thinking and inline code are now neutral.
- Sentence-case copy: "Running…", "Needs approval", "Approve and continue".
- The progress bar has `role="progressbar"`, and permission details keep their line breaks with `pre-wrap`.
- Stop has `aria-keyshortcuts="Escape"`.

**Sessions: `SessionsPanel`, `SessionsOverlay`, `Sidebar`**
- Labels and `aria-pressed`/`aria-expanded` on icon buttons, plus `aria-current` on rows.
- Titles truncate with an ellipsis and times use `tabular-nums`. "Running" has a `motion-safe` accent dot.
- Empty states tell the user what to do ("No sessions yet. Start one from the query bar.").
- Fixed 3 existing type errors in `SessionsPanel.test.tsx`.

**Projects sidebar: `ProjectsPanel`, `WorkItemsPanel`, `AgentsPanel`, `ActivityPanel`, `ProjectPanel`, `ProjectSettingsDialog`, `WorkItemCard`**
- The lock title explains that the project is protected and can't be deleted.
- Bulk delete sits apart from "Select all", and errors are `role="alert"`.
- Labels are linked to their inputs, and cards have 8px radius. Emoji and uppercase eyebrows were removed.

**Work view: `work/*`, `HierarchyTreeView`, `HierarchyEventLoopAttachment`**
- Focus rings on node cards, zoom, tabs, rows and close.
- `tabular-nums` on tokens, %, zoom and `train: N waiting`; ids are in mono.
- Blocked and waiting nodes get a dot next to the status text, so status isn't shown by colour alone.
- Icon buttons have titles.

**Primitives and dialogs: `ui/*`, `common/*`, `CenteredOverlay`, `ProviderSetupDialog`, `DrawModal`, `irb/ForgeIrb`**
- Button, Input and Dropdown are 32px, with borders instead of glows and shadows, focus rings, `disabled:` states and 140ms motion-safe transitions.
- Badge uses theme tokens instead of hard-coded light-theme colours. The Avatar gradient is now flat.
- The toast `aria-live` region is always mounted, and each toast has an icon plus hidden text for its status.
- ConfirmDialog, ProviderSetupDialog and DrawModal have 10px radius, weight-600 titles and dialog roles with a label and description.
- IRB choices expose `radiogroup`/`radio` or `checkbox`, toggles are `switch`, and the details expander has `aria-expanded`.

**Shell and header: `AppHeader`, `WorkspaceModeSwitcher`, `ContextPanel`, `WorkspaceSigil`**
- `aria-current="page"` on the active nav link, and the Settings link has a label.
- The mode switcher wrapper is a `group`.
- ContextPanel had a keyboard bug: inactive tabs had `tabIndex=-1` and no arrow keys, so the keyboard couldn't reach them. They are all tabbable now.

**Right rail: `FilesPanel`, `ToolsTab`, `PluginsTab`, `SkillsTab`, `StoreTab`, `ViewsTab`**
- The Files and Tools toolbars match: a 32px search with a leading icon and `aria-label`, focus rings, and `aria-expanded` on folders.
- Tool group names and headings are no longer uppercase; they are weight 600.
- Plugins has an empty state that tells the user what to do, and the load error is an alert.
- The skill delete button uses the danger colour and is labelled with the skill name.
- Fixed existing type errors in `PluginsTab.test.tsx` fixtures.

**Monitor, runs and programs: `MonitorPanel`, `ActionLogsTab`, `RunsPanel`, `TaskBoard`, `ProgramsPanel`**
- `untested`, `not_ready` and `unknown` map to not-ready on purpose, so they never read as ok.
- Status badges are a dot plus text, and times use `tabular-nums`.
- The icon-only close buttons have labels.
- Program output scrolls sideways instead of clipping.
- Fixed the `MonitorPanel.test.tsx` mock, which was missing `getDevStack`/`postDevStack`; 3 of its tests failed before this run.

**Settings: `SettingsPanels`, `AgentPersonalizationPanel`, `OpenCodeOAuthDialog`, `SettingsRenderer`, `UnifiedSettingsSurface`, `SettingsTab`**
- The OAuth dialog is a proper dialog with a label, and Escape now closes it (new behaviour).
- Errors are alerts and loading is a status. Focus and disabled states throughout.
- Section intros are a plain header, not a card inside a card.
- Setting keys and font-role and font-size logic are unchanged.

**Line endings:** many baseline files use CRLF, and the agents' edits wrote LF. Touched files were converted back to CRLF (`fora-ui: restore baseline CRLF…` and later commits), so the diffs show only real changes.

## Verification

All commands were run in `harness/fora/frontend` at the final code commit.

- **`npm run typecheck`**: passes (exit 0, zero `error TS`). At baseline it failed with 14 errors, all in test fixtures plus one annotation in `src/lib/workspaceAppearance.ts` (`normalizeFontSize` fallback typed as literal `18`). The fixes are type-only and don't change runtime behaviour.
- **`npx vitest run --config vitest.config.ts $(find src -name '*.test.ts' -o -name '*.test.tsx')`**: 72 test files, 526 passed and 5 failed.
  - All 5 failures are in `src/app/(admin)/admin/page.test.tsx`, `src/app/plugins/page.test.tsx` (2), `src/app/seller/page.test.tsx` and `src/app/seller/onboarding/page.test.tsx`, and all throw `NEXT_REDIRECT`.
  - Those `page.tsx` files are redirect stubs ("Marketplace admin removed.") and were not touched tonight. Only their tests got type casts, so these failures were already there: the tests are stale for pages that were removed.
  - Across the run, `MonitorPanel.test.tsx` went from 3 failing tests to 0 because its API mock gained `getDevStack`/`postDevStack`.
- **`npx eslint <83 changed files>`**: 0 errors, 24 warnings. They are existing unused-symbol warnings, mostly in `irb/ForgeIrb.tsx` (unused workshop helpers and Irb*Block components); I didn't delete those because I had no time to confirm they are dead. The unused imports in the work view were removed.
- **Per area:** each agent ran vitest on its own tests before reporting. Chat 19/19 plus AgentChatPanel 71/71; message rendering 88; query bar 59; Options 61; sessions 25; projects 28; work view 20; primitives 10 plus ProjectsPanel 14; shell 19; Files/Tools 18; plugins/memory/views 14; monitor/programs 6; IRB/dialogs 14 plus 130; settings 40.
- **Not run:** a bare `npx vitest run` from `frontend/` also collected about 800 files from `engine/` and `harness/foracli/` in this worktree layout, so it isn't a meaningful signal. I used the explicit `src` list above instead. No Playwright e2e, no `next build`, and no browser check.

## Unverified / risky

- No visual check was done: no dev server or screenshots in a 17-minute window. Most changes are className or ARIA work plus global CSS at low specificity (`:where`). A few copy strings changed: sentence case, "…", and empty and error states that tell the user what to do. There are also three small behaviour changes: OAuth dialog Escape, ContextPanel tab reachability, and the toast live region staying mounted. None of it has been checked in a browser.
- The IRB choice buttons now have `radio`/`checkbox`/`switch` roles instead of `button`, so any external selector using `getByRole('button')` for them would break. The e2e specs don't reference the IRB.
- `ui/Button`, `Input` and `Dropdown` went from 40px to 32px. That makes auth and admin surfaces that use the primitives denser.
- `OpenCodeOAuthDialog` now closes on Escape. This is new behaviour and no test covers it.
- Some Tailwind utilities the agents added (focus-visible and `var(--primary)`) sit in `@layer utilities`, so unlayered `globals.css` rules win over them. In practice the global `:where` ring in the user's accent is what shows. The result is consistent, but some per-component classes are redundant.
- 15 agents edited disjoint files at the same time. Consistency between areas, such as the segmented-control and selected-row treatments, follows one shared brief but has not been reviewed side by side.
- `globals.css` is about 19k lines. The global focus ring uses `:where(...)` so existing component rules still win, but components that relied on the browser's default focus outline now get the accent ring.

## Next

1. Run `python harness/fora/scripts/dev.py dev` and go through chat, query bar, sessions, work view and Options in light and dark themes. Take screenshots and fix any spacing or contrast regressions.
2. Run the full `npx vitest run` and the Playwright e2e (`e2e/`), since only the affected test files were run here.
3. Consolidate the repeated `focus-visible:outline…` class strings into one shared `focusRing` helper in `src/components/ui/classNames.ts`.
4. Keep splitting `globals.css`: it is still about 19k lines and shadows many component styles.
