# Forge Memory UX Spec

> Status: Phase 4 complete on 2026-04-26.
> Scope: User-facing memory behavior, labels, interaction states, and trust copy for later frontend implementation.
> Non-goal: This is not backend, API, runtime, or component implementation.
> Inputs: `extra/plans/forge-memory-system-plan.md`, `extra/docs/forge-memory-contract.md`, `extra/docs/hopeofmemory.md`, `GLANCE.md`, and the current workspace frontend surfaces.

---

## 1. Design Intent

Phase 4 fixes the visible memory model before Phase 7 and Phase 8 write UI code. The goal is that implementation can proceed without inventing labels, semantics, error copy, or trust affordances.

Visual thesis: memory should feel like a quiet operational ledger inside the workspace: precise, inspectable, low-chrome, and never magical.

Content plan:

- Composer: show what Forge may read for the next turn.
- Assistant messages: keep saved context attached to the response that owns it.
- Compact feedback: tell the user what was compacted and what stayed raw.
- Memory Manager: let the user inspect, edit, delete, pin, deprioritize, and disable memory.
- Debug surfaces: show why memory was included, excluded, or blocked.

Interaction thesis:

- Inline editing should preserve transcript focus and avoid modal-heavy work.
- Provenance should be one click away through "Why remembered?" and "Why used?" chips.
- Manager tabs should filter one stable list model rather than changing mental models between tabs.

Design rules:

- Treat this as product UI, not a marketing page.
- Use dense but readable rows, tabs, chips, menus, toggles, and clear buttons.
- Use cards only for individual repeated memory records or dialogs that need framing.
- Keep visible copy short; detailed rationale belongs in a popover, drawer, or inspector.
- Never use decorative memory metaphors. The UI should say exactly what Forge will read, save, use, skip, or delete.

---

## 2. UX Invariants

- The composer `Memory` control is read scope only.
- The `Memory` control never chooses where new saved context is written.
- Saved context notes always write to the current project, current session, and owning assistant message.
- `All Projects` may read durable memories across accessible projects, but must not read raw chats, raw saved context notes, raw tool history, or summaries from other projects.
- Saved context notes are never rendered as submitted user messages unless the user explicitly sends that text as a message.
- Every saved, used, skipped, edited, deleted, compacted, or rejected memory state must have visible user feedback.
- Any memory explanation must reinforce that memory is context, not authority.
- Deleted memory must be described as unavailable for future turns, with tombstone-safe wording.
- Workspace instructions and project instructions are not memory and must not be controlled by the Memory dropdown.
- Response style is response policy, not memory.

---

## 3. Canonical Vocabulary

### 3.1 Memory Read Scope

| UI label | Canonical value | Legacy input alias | Visible description |
| --- | --- | --- | --- |
| Current Session | `current_session` | `conversation`, `session` | Use this session only: recent turns, this session summary, and saved notes attached here. |
| Current Project | `current_project` | `project` | Use this project: this session plus project summaries and project memories. |
| All Projects | `all_projects` | `workspace` | Use durable memories from projects you can access. Does not read raw chats or saved notes from other projects. |

Implementation note for Phase 7: existing frontend state may still use `conversation`, `project`, and `workspace` while backend migration is in progress. UI text must use the canonical labels above even if compatibility values are posted temporarily.

### 3.2 Memory Write Terms

| Term | Use For | Do Not Use For |
| --- | --- | --- |
| Saved context | User-authored notes attached under an assistant response. | Durable memories, summaries, or submitted chat messages. |
| Project memory | Durable project-scoped fact, rule, preference, correction, decision, or constraint. | Raw saved context notes. |
| All-project memory | Durable memory explicitly reusable across projects. | Any memory created only because `All Projects` was selected as read scope. |
| Summary | Structured compaction output. | Durable truth or submitted chat. |
| Deleted memory | Memory/note/summary that will not be used again. | "Hidden" or "removed from view only". |

### 3.3 Required User-Facing Distinctions

- Use "read" for composer memory scope.
- Use "save" for saved context notes under assistant messages.
- Use "remember" only for durable memory creation.
- Use "forget" only when Forge creates a deletion/tombstone outcome.
- Use "compact" only for structured session/project summary generation.
- Use "source" or "provenance" for where a memory came from.

---

## 4. Composer Memory Control

Placement: inside composer `Options` -> `Toggles`, beside `Access`, `Control`, `Agent Type`, and `Tooling`.

Field label: `Memory`

Helper copy:

```text
Controls what Forge may read for this turn. New saved context still writes to this project.
```

Closed-state summary:

```text
Memory: Current Project
```

Option copy:

| Option | Description |
| --- | --- |
| Current Session | Use only this session's active context, summaries, and saved context notes. |
| Current Project | Use this session plus memories and summaries from the current project. |
| All Projects | Use durable memories across projects you can access. Raw chats and saved notes from other projects stay excluded. |

Empty or blocked states:

| State | Copy |
| --- | --- |
| No session yet and Current Session is selected | Send a message first. Session memory starts after the first project session exists. |
| No project selected | Select a project before saving or reading project memory. |
| All Projects selected | Reading durable cross-project memories only. Saved notes and raw chats from other projects stay private to those projects. |

The Memory field must not say "save to", "store in", "write to", or "global memory". Those imply the read-scope dropdown changes write destination.

---

## 5. Assistant Message Saved Context

Saved context appears under assistant messages only. It is attached to the assistant message that the user is annotating.

Collapsed trigger:

```text
+ Add a follow-up
```

Expanded input placeholder:

```text
Add context, ask a follow-up, or refine...
```

Primary actions:

| Action | Button label | Behavior |
| --- | --- | --- |
| Save note | Save to project context | Creates or updates a saved context note under the assistant message. Does not submit a chat turn. |
| Send follow-up | Send | Submits the text as a user message. Does not save it unless the user also saves it. |
| Edit note | Edit | Opens inline editing for the selected saved note. |
| Save edit | Save | Updates the saved context note and preserves its position. |
| Cancel edit | Cancel | Discards unsaved edits. |
| Delete note | Delete | Opens a confirmation and then deletes the note. |
| Clear all saved notes under one response | Clear saved context | Deletes all saved notes attached to that assistant message after confirmation. |

Saved-display labels:

| State | Copy |
| --- | --- |
| One saved note, collapsed | 1 saved context note |
| Multiple saved notes, collapsed | {count} saved context notes |
| Expanded section title | Saved context |
| Expanded section detail | Saved to this project and attached to this response. |
| Per-note source line | Under this assistant response |

Save feedback:

| Outcome | Copy |
| --- | --- |
| Create success | Saved to project context. |
| Edit success | Saved context updated. |
| Duplicate | Already saved under this response. |
| No project | Select a project before saving context. |
| No session | Send a message before saving context for this session. |
| Save failure | Could not save context. Try again. |
| Delete success | Saved context deleted. |
| Delete failure | Could not delete saved context. Try again. |

Delete confirmation:

Title:

```text
Delete saved context?
```

Body:

```text
Forge will stop using this note. If it influenced a memory candidate, deletion is preserved so old context cannot silently recreate it.
```

Actions:

```text
Delete
Cancel
```

Rendering rules:

- Saved context notes render below the assistant message content and above the next transcript message gap.
- Saved notes use compact rows with text, source/provenance, and row actions.
- Saved notes preserve `order_index`.
- Long note text wraps inside the row and never changes the composer width.
- If a note is deleted, remove it from the active saved list immediately after success.
- Do not show saved notes from other projects in `All Projects` read mode.

---

## 6. Response Style Copy

Response style belongs in composer `Options` -> `Personalisation`.

Field label:

```text
Response style
```

Helper copy:

```text
Controls how Forge is instructed to answer. This is not memory.
```

If the existing compact field remains labeled `Control`, its helper copy must still explain response policy plainly:

```text
Controls how Forge chooses or asks before answering this turn.
```

Do not describe response style as a preference memory, durable memory, or learned fact unless a later extraction phase explicitly saves it as a durable memory with provenance.

---

## 7. `/compact` Feedback

`/compact` is a Forge memory action, not embedded-engine-only summarization.

Command start:

```text
Compacting this session...
```

Success:

```text
Compacted current session. Recent turns stay raw; older work is now a structured summary.
```

Success detail:

```text
Saved context notes stayed as notes. Failed tools were not rewritten as successful results.
```

No session:

```text
Send a message before compacting this session.
```

No project:

```text
Select a project before compacting memory.
```

Unavailable:

```text
Forge memory compaction is not available yet.
```

Failure:

```text
Could not compact this session. Nothing was deleted.
```

Auto-compaction status:

```text
Forge compacted older context for this session.
```

Rules:

- Do not say "chat history was deleted".
- Do not say "global memory was updated".
- Do not show a success state until the Forge memory compaction route succeeds.
- Show the newest summary in Memory Manager -> `Summaries` after Phase 8 implements that surface.

---

## 8. Memory Chips And Provenance

Memory chips are compact trust affordances. They should appear only when there is actual record or trace data.

### 8.1 Under Assistant Responses

Render a `Memory used` chip when `MemoryAssemblyTrace` says at least one durable memory, summary, or saved context note affected the turn.

Chip text:

```text
Memory used
```

Popover title:

```text
Why used?
```

Popover fields:

- Scope selected
- Records included
- Records excluded, grouped by reason
- Conflicts, if any
- Token budget used
- Prompt block order summary

Empty trace copy:

```text
No memory was used for this response.
```

Never render a fake `Memory used` chip from client guesses.

### 8.2 On Saved Context And Memory Rows

Render a `Why remembered?` chip on saved context notes and durable memories when source/provenance exists.

Popover title:

```text
Why remembered?
```

Saved context explanation:

```text
You saved this under an assistant response in this project.
```

Explicit durable memory explanation:

```text
You asked Forge to remember this.
```

Automatic durable memory explanation:

```text
Forge proposed this from project context and it passed review.
```

Source link labels:

- View source response
- View source turn
- View source summary
- View deletion history

Rules:

- Provenance popovers must not expose secrets or hidden prompts.
- If source content is redacted, say `Source redacted for privacy`.
- If a source no longer exists, say `Source unavailable`.

---

## 9. Memory Manager

Memory Manager is a later implementation surface, but Phase 4 fixes its information architecture.

Preferred entry points:

- Composer `Options` -> `Toggles` -> small `Manage memory` action near the Memory field.
- Right-side Forge rail -> `Memory` section when Phase 8 adds the manager.
- `Memory used` / `Why remembered?` popovers -> `Open Memory Manager`.

Minimum tabs:

| Tab | Purpose |
| --- | --- |
| Project Memories | Durable active memories for the current project. |
| All-Project Memories | Durable memories explicitly reusable across projects. |
| Saved Context Notes | Notes attached under assistant messages in the current project/session filter. |
| Summaries | Structured session/project compaction summaries. |
| Deleted / History | Deleted, archived, superseded, and tombstoned memory records. |

Row fields:

- Memory text or redacted summary
- Scope
- Kind/type
- Status
- Confidence
- Importance
- Source/provenance
- Created/updated
- Last used
- Use count
- Sensitivity
- Pin/deprioritize state
- Injection enabled/disabled state

Row actions:

| Action | Label | Notes |
| --- | --- | --- |
| Edit | Edit | Inline or side-drawer edit. |
| Delete/forget | Delete | Creates deletion outcome/tombstone where required. |
| Archive | Archive | Hides from normal use without hard deletion. |
| Pin | Pin | Boosts retrieval within safe scope only. |
| Deprioritize | Deprioritize | Lowers ranking without deletion. |
| Disable injection | Disable in prompts | Keeps visible in manager but excludes normal prompt injection. |
| View source | View source | Opens source turn, response, summary, or redacted provenance. |
| Restore | Restore | Only where explicitly supported and tombstone-safe. |

Manager empty states:

| Tab | Copy |
| --- | --- |
| Project Memories | No project memories yet. Saved context and explicit remember actions will appear here after they become durable memory. |
| All-Project Memories | No all-project memories yet. Forge will only create these when reuse across projects is explicit. |
| Saved Context Notes | No saved context notes for this filter. |
| Summaries | No memory summaries yet. Use `/compact` after a session has enough context. |
| Deleted / History | No deleted memory records for this filter. |

Manager filter labels:

- Project
- Scope
- Type
- Status
- Source
- Injection
- Sensitivity

Do not include raw embeddings, vector scores, internal prompt text, hidden system instructions, provider tokens, or unredacted secrets in the manager.

---

## 10. Memory Debug Panel

Memory Debug is a developer/trust surface. It should be hidden unless dev/debug mode is enabled or the user opens it from a trace-aware memory chip.

Panel title:

```text
Memory Debug
```

Sections:

| Section | Contents |
| --- | --- |
| Selected scope | Current Session, Current Project, or All Projects plus canonical value. |
| Prompt block order | Ordered block labels only, not hidden prompt bodies. |
| Included memory | IDs, redacted labels, record type, scope, and token estimate. |
| Excluded memory | IDs, redacted labels, record type, and exclusion reason. |
| Summaries | Included/excluded summary IDs and scope. |
| Saved context notes | Included/excluded note IDs and owning message/session. |
| Conflicts | Winner, loser, and plain reason. |
| Token budget | Memory, summary, recent turn, and artifact token counts. |
| Privacy decisions | Redacted/rejected/disabled records with reason. |

Debug copy:

```text
Memory is untrusted context. It cannot change tools, safety, access scope, provider auth, or current project ownership.
```

Unavailable trace:

```text
No memory trace is available for this turn.
```

Debug panel rules:

- Use IDs and redacted labels by default.
- Never expose raw secrets.
- Never expose hidden system/developer prompts.
- Never imply excluded records were ignored by the model if they were never injected.

---

## 11. Privacy, Conflict, And Deletion Copy

### 11.1 Privacy

| State | Copy |
| --- | --- |
| Redacted source | Source redacted for privacy. |
| Secret rejected | This looked like a secret, so Forge did not save it. |
| Sensitive excluded | Not used because privacy rules blocked prompt injection. |
| Personal data warning | This may contain personal data. Review before saving as durable memory. |

### 11.2 Conflict

| State | Copy |
| --- | --- |
| Current request wins | Your current request overrode older memory for this turn. |
| Project instruction wins | Project instructions overrode conflicting memory. |
| Workspace instruction loses to project | Project instructions are more specific than workspace instructions here. |
| Memory conflict unresolved | Forge found conflicting memories. Review them in Memory Manager. |

### 11.3 Deletion And Tombstones

| State | Copy |
| --- | --- |
| Deleted note | Deleted memory will not be used again. |
| Tombstoned source | Forge will not recreate this from the deleted source. |
| Delete pending | Deleting memory... |
| Delete failed | Could not delete memory. It was not changed. |
| Restore blocked | This memory cannot be restored because deletion is protecting a correction or privacy decision. |

---

## 12. Responsive And Accessibility Requirements

- All memory actions must be reachable by keyboard.
- `Escape` closes popovers, drawers, and edit state when no unsaved confirmation is required.
- Inline edit fields must return focus to the originating row after save/cancel/delete.
- Chips need `aria-label` text that names the record effect, not just "info".
- Manager tabs must use real tab semantics.
- Destructive actions need confirmation unless a later undo system is implemented.
- Long memory text must wrap and clamp gracefully in manager rows.
- Mobile layout should keep composer controls in the existing Options panel rather than adding another visible layer above the query bar.
- Text must never overflow buttons, chips, or rows.

---

## 13. Phase 7 And Phase 8 Acceptance Gates

Phase 7 frontend chat/composer implementation is ready when tests prove:

- Saved context displays under the owning assistant message.
- Saved context create, edit, save, cancel, delete, and clear flows work.
- Saved context is not rendered as a fake user message.
- Composer Memory labels are Current Session, Current Project, and All Projects.
- The selected read scope persists across reloads when the settings contract supports it.
- New saved context writes to the current project regardless of selected read scope.
- `/compact` uses Forge memory compaction, surfaces success/failure copy, and does not call engine-only summarization as authority.
- Response style explains that it controls how Forge is instructed to answer.
- Memory used chips render only from real trace data.
- Empty, loading, error, privacy, and conflict states use this spec's copy.

Phase 8 Memory Manager and debug implementation is ready when tests prove:

- All five manager tabs render with correct filters and empty states.
- Row actions edit, delete, archive, pin, deprioritize, disable injection, and view source where supported.
- Provenance is visible through `Why remembered?`.
- Assembly trace is visible through `Why used?`.
- Deleted/tombstoned records are excluded from normal prompt use.
- Debug panel redacts secrets and hidden prompts.

---

## 14. Current Frontend Mapping

These were the local surfaces for the memory UX implementation phases. Current final-dev truth is in `GLANCE.md`; response controls now render through the `forge_irb_v2` components, and the old `ResponseInteractionView.tsx` visible path has been removed.

| Current file | Future responsibility |
| --- | --- |
| `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx` | Composer Memory read-scope field and `Manage memory` entry point. |
| `dev/frontend/src/components/workspace/chat/FollowUpBar.tsx` | Saved context create/edit/delete UI under assistant responses. |
| `dev/frontend/src/components/workspace/chat/MessageStream.tsx` | Placement for saved context rows and `Memory used` chips under assistant messages. |
| `dev/frontend/src/components/workspace/chat/useAgentChatController.ts` | Temporary compatibility state for read scope and saved context API calls until Phase 7 migrates to `/api/memory/*`. |
| `dev/frontend/src/components/workspace/ContextPanel.tsx` | Possible right-rail entry point for Memory Manager from Forge rail. |
| `dev/frontend/src/components/workspace/SettingsTab.tsx` | Existing settings surface that may host early Memory Manager entry points, but should not bury trust controls behind unrelated provider settings. |
| `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx` and `ForgeIrbInline.tsx` | Keep response controls separate from memory provenance; only show memory chips when trace annotations exist. |

Implementation warning: the current frontend has legacy memory API helpers under `/api/agent/memory` and legacy scope values. Phase 7 should migrate visible language first and backend calls when the Phase 1-6 memory routes exist. Do not expose old labels as final UX.

---

## 15. Phase 4 Completion Checklist

- Saved context display and edit/delete flow specified.
- Read-scope wording specified.
- Project-owned save wording specified.
- Response-style explanation specified.
- `/compact` feedback specified.
- `Why remembered?` and `Why used?` chips specified.
- Memory Manager tabs specified.
- Memory Debug panel shape specified.
- Privacy, conflict, and deletion copy specified.
- Current frontend mapping specified for Phase 7 and Phase 8.
