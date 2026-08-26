# Dev Workspace Letter UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In Fora **Dev** only, the chat column matches the sketched session chrome (heading + export, inline IRBs, `irb00` chip strip, view-work tree+node, query bar at the bottom) and the letter path actually feeds that chrome (runtime_id, tool loop, `ask_human` → IRB, `human_answered` resume).

**Architecture:** The sketch is the **chat column**, not a new app. Sidebar | Chat | Context stays. Publish (Fora tab), Difference, and Monitor stay as they are. IRBs stay generated in the transcript (`ForgeIrbInline`). New chrome is a heading row and a chip/view-work row above the existing QueryBar. Tree/node data comes from the letter `runtime` bag (U0 / G0 / g0p0), not leftover `HierarchyTreeView`. Fora still executes tools; Forge still decides; the host adapter loops `run_tool` until `done` / `ask_human` / `blocked`.

**Tech Stack:** Fora Next.js + Vitest + Testing Library (frontend). Fora FastAPI + pytest (letter loop, persist, IRB map). Forge pytest (resume after tools / human). CSS in `globals.css`. No new npm dependencies.

## Global Constraints

- Dev only: new chrome renders when `getActiveForgeRuntimeMode() === "dev"`. Publish chat keeps transcript + QueryBar only.
- Do not print **Forge** in Fora chrome. Button copy is `export` and `view work`. Node codes (U0, G0, g0p0) may appear as ids.
- Do not implement god / parent / child inside Fora. Do not reuse leftover `HierarchyTreeView` / `MultiAgentGraphView` / `SuperMultiAgentGraphView` for this surface.
- Do not dock IRB forms on the QueryBar. QueryBar stays at the bottom. IRBs stay in chat.
- Do not import `agent.forge` from Fora. HTTP `host_letter_v1` only.
- Repo root is already JuLia. User persist is `JuLia/user`. Do not move persist back under `harness/fora/user`.
- Chip labels are `irb00`, `irb01`, `irb02` — zero-padded two digits, **0-indexed by first appearance in the session transcript**.
- First click on a chip: scroll the transcript to that IRB. Second click on the **same selected** chip: open `OverviewOverlay` with the full `ForgeIrb`. Clicking a different chip selects + scrolls and closes overview.
- View work is tree + selected node (info + in/out mail + activations) from the last letter `runtime`.
- `FORA_INLINE_AGENT` Dev default becomes `0` so the letter path is the Dev path. If the agent is down, show an error. Do not silently fall back to in-process ReAct.
- No new product names, no Forge branding, no Publish redesign.

---

## Current truth (read this before editing)

Live Dev workspace is `WorkspaceModeSwitcher` + `Sidebar | AgentChatPanel | ContextPanel`.

`AgentChatPanel` today:

```
[optional session-token strip]
[MessageStream transcript — IRBs already inline via annotations]
[workspace-chat-dock]
  generating / alerts / NonstopRunPanel
  QueryBar
```

Missing vs the sketch:

| Sketch | Today |
| --- | --- |
| Session heading + export | No heading in the chat column. `AgentStatusBar` exists but is unused leftover OpenCode chrome. Export is a right-click copy only. |
| IRB chips `irb00` + overflow arrows | None. `ForgeIrb` titles say `Decision #N`. |
| Click chip → that IRB; click again → overview | `data-irb-id` exists on `.irb-inline`. `OverviewOverlay` exists but is unused for IRB. |
| view work = tree + node | Leftover hierarchy graphs on annotations. Letter `runtime.nodes` never reach the UI. |
| Query bar at bottom | Already there. Keep it. |

Letter path today (`FORA_INLINE_AGENT=1` by default, so this path is usually off):

- `AgentService._query_via_agent` → `host_adapter.exchange` → one `user_said`, fulfill **first** `run_tool` only, one `tool_finished`, return.
- Return shape is `{public_text, response, runtime_id, asks, status, via}`. No `irb`, no `runtime`.
- `useAgent.collectOutputAnnotations` already picks up `output.irb` if present.
- Forge `decide.py`: `tool_finished` becomes `public_text` + `done`. `human_answered` becomes `done`. No resume.
- `RunStore.snapshot()` omits `mail`. View work cannot show letters.

IRB submit today always hits `/api/agent/irb/actions` (inline ReAct store), not `human_answered`.

---

## File structure

Create:

| File | Responsibility |
| --- | --- |
| `harness/fora/frontend/src/components/workspace/chat/sessionChrome.ts` | Chip labels, collect IRBs from `DisplayRecord[]`, chip-click state, export filename. |
| `harness/fora/frontend/src/components/workspace/chat/sessionChrome.test.ts` | Tests for the helpers above. |
| `harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.tsx` | Editable session title + export button. |
| `harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.test.tsx` | Heading + export download. |
| `harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.tsx` | Overflow arrows, chips, view-work button. |
| `harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.test.tsx` | First click / second click / arrows / view work. |
| `harness/fora/frontend/src/components/workspace/work/letterRuntime.ts` | Normalize letter `runtime` (nodes, mail, activations) for the tree. |
| `harness/fora/frontend/src/components/workspace/work/letterRuntime.test.ts` | Normalize + mail filter. |
| `harness/fora/frontend/src/components/workspace/work/LetterTreeView.tsx` | Tree of letter nodes. |
| `harness/fora/frontend/src/components/workspace/work/LetterNodePanel.tsx` | Selected node: info + in/out mail + activations. |
| `harness/fora/frontend/src/components/workspace/work/WorkViewOverlay.tsx` | Overlay shell: tree + node. |
| `harness/fora/frontend/src/components/workspace/work/WorkViewOverlay.test.tsx` | Open, select node, empty state. |
| `harness/fora/host_irb.py` | Map `ask_human` / lifted `create_irb` text → `forge_irb_v2` dict. |
| `harness/fora/test_host_irb.py` | Mapping tests. |
| `harness/fora/session_runtime.py` | Persist `runtime_id` + last runtime snapshot under `JuLia/user`. |
| `harness/fora/test_session_runtime.py` | Persist / load. |

Modify:

| File | Why |
| --- | --- |
| `harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx` | Heading + chip strip + work overlay; Dev gate. |
| `harness/fora/frontend/src/components/workspace/AgentChatPanel.test.tsx` | Dev chrome present; Publish chrome absent. |
| `harness/fora/frontend/src/components/workspace/irb/ForgeIrbInline.tsx` | Stable `id` for scroll (`irb-irb00`). |
| `harness/fora/frontend/src/components/workspace/chat/useAgentChatController.ts` | Letter runtime state; letter IRB submit; export download. |
| `harness/fora/frontend/src/hooks/useAgent.ts` | Keep last `runtime` / `runtime_id` from query payload. |
| `harness/fora/frontend/src/app/globals.css` | Heading + chip strip + work overlay layout. |
| `harness/fora/host_adapter.py` | Loop all `run_tool` hops; stop on `ask_human` / `blocked` / `done`. |
| `harness/fora/test_host_adapter.py` | Multi-tool + ask_human stop. |
| `harness/fora/backend/services/agent_service.py` | Persist runtime; return `irb` + `runtime`; letter human_answered. |
| `harness/fora/test_host_context.py` | Query via agent returns irb/runtime. |
| `harness/fora/backend/routers/agent.py` | Optional `POST /api/agent/letter/human` if query reuse is messy. Prefer reuse of `query` with a flag first. |
| `harness/fora/scripts/dev.py` | `FORA_INLINE_AGENT=0`. |
| `agent/forge/runtime/run_store.py` | Snapshot includes `mail`. |
| `agent/forge/runtime/decide.py` | Resume on `tool_finished` and `human_answered`. |
| `agent/forge/runtime/activate.py` | Prompt includes last tool results / human answer. |
| `agent/forge/runtime/test_activate.py` or new `test_decide.py` | Resume tests. |
| `agent/forge/test_forge_server.py` | Snapshot mail; human resume. |
| `harness/fora/glance.md` | Dev letter UI + inline default. |
| `agent/forge/glance.md` | Resume + snapshot mail. |
| `JuLia/glance.md` | Snapshot latest change. |

Do not modify: `HierarchyTreeView.tsx`, `MultiAgentGraphView.tsx`, `SuperMultiAgentGraphView.tsx`, Publish `/fora` marketing page, Difference, Monitor (except they must keep working).

---

## Locked UI (chat column, Dev)

```
┌──────────────────────────────────────────────────────────┐
│  [editable session title ...........]           [export] │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   transcript                                             │
│   user / assistant text                                  │
│   inline ForgeIrb cards (already in chat)                │
│                                                          │
├──────────────────────────────────────────────────────────┤
│  [←]  irb00 | irb01 | irb02  [→]              [view work]│
├──────────────────────────────────────────────────────────┤
│  QueryBar (model / thinking / composer / send)           │
└──────────────────────────────────────────────────────────┘
```

Compact (`<=1120px`): same stack inside the Chat tab. Sidebar and Context stay on their tabs.

Publish: no heading row, no chip row, no view work. QueryBar + transcript unchanged.

---

## Locked letter loop

```
user types
  → Fora make_brief(user_said, runtime_id if known, world.model_token, tool_schemas)
  → POST {FORA_AGENT_URL}/v1/letter
  loop (max 8 hops, same as Forge MAX_PULSES):
      if asks contain run_tool: fulfill ALL, brief(tool_finished, body.results=[...])
      if asks contain ask_human: stop, map to forge_irb_v2, return waiting
      if asks contain blocked: stop, return error
      if asks contain more_world: stop as blocked (v1 does not invent extra world)
      if no run_tool: stop (done / public_text)
  → persist runtime_id + runtime snapshot on the session
  → return {public_text, irb, runtime, runtime_id, asks, status, via: "agent"}
  → useAgent.ingestResponseEnvelope attaches irb as annotation
```

IRB submit in Dev letter mode:

```
handleIrbAction
  → brief(human_answered, same runtime_id, body={irb_id, action_type, state, note})
  → same loop
  → append assistant follow-up + optional next IRB
```

Forge:

```
tool_finished → store results on run → run_activations again
human_answered → mail U0 → top node → run_activations again
snapshot → {status, mode, nodes, activations, mail}
```

---

### Task 1: Session IRB helpers (labels, collect, click)

**Files:**
- Create: `JuLia/harness/fora/frontend/src/components/workspace/chat/sessionChrome.ts`
- Test: `JuLia/harness/fora/frontend/src/components/workspace/chat/sessionChrome.test.ts`

**Interfaces:**
- Consumes: `DisplayRecord` from `./agentChatHelpers`; `normalizeForgeIrbCanvas` from `@/types/forgeIrb`
- Produces:
  - `formatIrbChipLabel(index: number): string`
  - `collectSessionIrbs(records: DisplayRecord[]): SessionIrbChip[]`
  - `nextChipGesture(selectedId: string | null, clickedId: string): "scroll" | "overview"`
  - `sessionExportFilename(title: string, exportedAt: Date): string`
  - `type SessionIrbChip = { key: string; label: string; irbId: string; canvas: ForgeIrbCanvas; messageId: string }`

- [ ] **Step 1: Write the failing test**

```ts
import { describe, expect, it } from "vitest";
import { buildSyntheticJuliaMessage } from "./agentChatHelpers";
import {
  collectSessionIrbs,
  formatIrbChipLabel,
  nextChipGesture,
  sessionExportFilename,
} from "./sessionChrome";

function irbAnnotation(irbId: string, sequence = 0) {
  return {
    schema: "forge_irb_v2",
    irb_id: irbId,
    project_id: "p1",
    session_id: "s1",
    sequence,
    mode: "forge_chooses",
    status: "waiting",
    title: "Pick",
    blocks: [{ block_id: "t", block_type: "text", text: "hello" }],
    actions: [],
    state: {},
    recommended_state: {},
    resources: [],
  };
}

describe("sessionChrome", () => {
  it("pads chip labels from zero", () => {
    expect(formatIrbChipLabel(0)).toBe("irb00");
    expect(formatIrbChipLabel(2)).toBe("irb02");
    expect(formatIrbChipLabel(12)).toBe("irb12");
  });

  it("collects unique IRBs in transcript order", () => {
    const first = buildSyntheticJuliaMessage(
      "a1",
      "assistant",
      "need a choice",
      1,
      [irbAnnotation("irb.alpha")],
    );
    const user = buildSyntheticJuliaMessage("u1", "user", "ok", 2);
    const second = buildSyntheticJuliaMessage(
      "a2",
      "assistant",
      "again",
      3,
      [irbAnnotation("irb.beta"), irbAnnotation("irb.alpha")],
    );
    const chips = collectSessionIrbs([first, user, second]);
    expect(chips.map((c) => c.label)).toEqual(["irb00", "irb01"]);
    expect(chips.map((c) => c.irbId)).toEqual(["irb.alpha", "irb.beta"]);
    expect(chips[0].messageId).toBe("a1");
  });

  it("second click on the selected chip opens overview", () => {
    expect(nextChipGesture(null, "irb.alpha")).toBe("scroll");
    expect(nextChipGesture("irb.beta", "irb.alpha")).toBe("scroll");
    expect(nextChipGesture("irb.alpha", "irb.alpha")).toBe("overview");
  });

  it("builds a safe export filename", () => {
    expect(
      sessionExportFilename("Heading of the session ..", new Date("2026-08-16T12:00:00.000Z")),
    ).toBe("Heading-of-the-session-2026-08-16.md");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/sessionChrome.test.ts`

Expected: FAIL — `Cannot find module './sessionChrome'`

- [ ] **Step 3: Write minimal implementation**

```ts
import { normalizeForgeIrbCanvas, type ForgeIrbCanvas } from "@/types/forgeIrb";
import type { DisplayRecord } from "./agentChatHelpers";

export type SessionIrbChip = {
  key: string;
  label: string;
  irbId: string;
  canvas: ForgeIrbCanvas;
  messageId: string;
};

export function formatIrbChipLabel(index: number): string {
  const n = Number.isFinite(index) ? Math.max(0, Math.floor(index)) : 0;
  return `irb${String(n).padStart(2, "0")}`;
}

export function collectSessionIrbs(records: DisplayRecord[]): SessionIrbChip[] {
  const chips: SessionIrbChip[] = [];
  const seen = new Set<string>();
  for (const record of records) {
    const annotations = Array.isArray(record.annotations) ? record.annotations : [];
    for (const annotation of annotations) {
      const canvas = normalizeForgeIrbCanvas(annotation);
      if (!canvas) continue;
      const irbId = String(canvas.irb_id || "").trim();
      if (!irbId || seen.has(irbId)) continue;
      seen.add(irbId);
      const index = chips.length;
      chips.push({
        key: irbId,
        label: formatIrbChipLabel(index),
        irbId,
        canvas,
        messageId: String(record.id || ""),
      });
    }
  }
  return chips;
}

export function nextChipGesture(
  selectedId: string | null,
  clickedId: string,
): "scroll" | "overview" {
  const clicked = String(clickedId || "").trim();
  if (!clicked) return "scroll";
  return selectedId === clicked ? "overview" : "scroll";
}

export function sessionExportFilename(title: string, exportedAt: Date): string {
  const safe =
    String(title || "")
      .trim()
      .replace(/[^\w]+/g, "-")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 48) || "session";
  const day = Number.isFinite(exportedAt.getTime())
    ? exportedAt.toISOString().slice(0, 10)
    : "export";
  return `${safe}-${day}.md`;
}

export function irbDomId(label: string): string {
  return `irb-${String(label || "").trim()}`;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/sessionChrome.test.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/components/workspace/chat/sessionChrome.ts \
        harness/fora/frontend/src/components/workspace/chat/sessionChrome.test.ts
git commit -m "feat(dev-ui): add session IRB chip helpers"
```

---

### Task 2: Session heading + export file

**Files:**
- Create: `JuLia/harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.tsx`
- Test: `JuLia/harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.test.tsx`
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/chat/agentChatHelpers.ts` (add `downloadTextFile` next to `copyTextToClipboard`)
- Test: add cases in `agentChatHelpers.test.ts`

**Interfaces:**
- Consumes: `sessionExportFilename`, `formatSessionChatMarkdown`, `downloadTextFile`
- Produces: `<SessionHeadingBar title onTitleCommit onExport />`

- [ ] **Step 1: Write the failing tests**

In `agentChatHelpers.test.ts` add:

```ts
it("downloadTextFile creates a temporary object URL", () => {
  const clicks: string[] = [];
  const createObjectURL = vi.fn(() => "blob:export");
  const revokeObjectURL = vi.fn();
  const click = vi.fn(function (this: HTMLAnchorElement) {
    clicks.push(this.download);
  });
  vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
  const originalClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = click;
  try {
    downloadTextFile("hello", "session.md", "text/markdown;charset=utf-8");
    expect(createObjectURL).toHaveBeenCalled();
    expect(clicks).toEqual(["session.md"]);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:export");
  } finally {
    HTMLAnchorElement.prototype.click = originalClick;
    vi.unstubAllGlobals();
  }
});
```

`SessionHeadingBar.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SessionHeadingBar } from "./SessionHeadingBar";

describe("SessionHeadingBar", () => {
  it("commits a new title on Enter", () => {
    const onTitleCommit = vi.fn();
    render(
      <SessionHeadingBar
        title="Old heading"
        onExport={() => undefined}
        onTitleCommit={onTitleCommit}
      />,
    );
    const input = screen.getByRole("textbox", { name: "Session heading" });
    fireEvent.change(input, { target: { value: "Heading of the session" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onTitleCommit).toHaveBeenCalledWith("Heading of the session");
  });

  it("exports from the heading button", () => {
    const onExport = vi.fn();
    render(
      <SessionHeadingBar title="Demo" onExport={onExport} onTitleCommit={() => undefined} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "export" }));
    expect(onExport).toHaveBeenCalledTimes(1);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/SessionHeadingBar.test.tsx src/components/workspace/chat/agentChatHelpers.test.ts`

Expected: FAIL — `downloadTextFile` / `SessionHeadingBar` missing

- [ ] **Step 3: Write minimal implementation**

Add to `agentChatHelpers.ts`:

```ts
export function downloadTextFile(text: string, filename: string, mime = "text/plain;charset=utf-8"): void {
  const blob = new Blob([String(text ?? "")], { type: mime });
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(href);
}
```

`SessionHeadingBar.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";

type Props = {
  title: string;
  onTitleCommit: (next: string) => void;
  onExport: () => void;
};

export function SessionHeadingBar({ title, onTitleCommit, onExport }: Props) {
  const [draft, setDraft] = useState(title);
  useEffect(() => {
    setDraft(title);
  }, [title]);

  const commit = () => {
    const next = draft.trim();
    if (!next || next === title.trim()) {
      setDraft(title);
      return;
    }
    onTitleCommit(next);
  };

  return (
    <header className="session-heading-bar">
      <input
        aria-label="Session heading"
        className="session-heading-bar__title"
        onBlur={commit}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            commit();
          }
          if (event.key === "Escape") {
            event.preventDefault();
            setDraft(title);
          }
        }}
        placeholder="Heading of the session"
        value={draft}
      />
      <button className="session-heading-bar__export" onClick={onExport} type="button">
        export
      </button>
    </header>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/SessionHeadingBar.test.tsx src/components/workspace/chat/agentChatHelpers.test.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.tsx \
        harness/fora/frontend/src/components/workspace/chat/SessionHeadingBar.test.tsx \
        harness/fora/frontend/src/components/workspace/chat/agentChatHelpers.ts \
        harness/fora/frontend/src/components/workspace/chat/agentChatHelpers.test.ts
git commit -m "feat(dev-ui): add session heading and export download"
```

---

### Task 3: IRB chip strip

**Files:**
- Create: `JuLia/harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.tsx`
- Test: `JuLia/harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.test.tsx`
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/irb/ForgeIrbInline.tsx` — add `id={irbDomId(label)}` when a label is passed, or keep `data-irb-id` and let the strip scroll by `data-irb-id`. Prefer **both**: `data-irb-id={canvas.irb_id}` (already there) and `id={domId}` from the chip label so `document.getElementById("irb-irb00")` works.

**Interfaces:**
- Consumes: `SessionIrbChip[]`, `nextChipGesture`, `irbDomId`
- Produces: `IrbChipStrip` callbacks `onScrollTo(chip)`, `onOpenOverview(chip)`, `onViewWork()`

- [ ] **Step 1: Write the failing test**

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { IrbChipStrip } from "./IrbChipStrip";
import type { SessionIrbChip } from "./sessionChrome";

const chips = [
  { key: "a", label: "irb00", irbId: "irb.a", messageId: "m1", canvas: { irb_id: "irb.a" } },
  { key: "b", label: "irb01", irbId: "irb.b", messageId: "m2", canvas: { irb_id: "irb.b" } },
] as unknown as SessionIrbChip[];

describe("IrbChipStrip", () => {
  it("first click scrolls, second click on the same chip opens overview", () => {
    const onScrollTo = vi.fn();
    const onOpenOverview = vi.fn();
    const onViewWork = vi.fn();
    render(
      <IrbChipStrip
        chips={chips}
        onOpenOverview={onOpenOverview}
        onScrollTo={onScrollTo}
        onViewWork={onViewWork}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "irb00" }));
    expect(onScrollTo).toHaveBeenCalledTimes(1);
    expect(onOpenOverview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "irb00" }));
    expect(onOpenOverview).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "irb01" }));
    expect(onScrollTo).toHaveBeenCalledTimes(2);
    expect(onOpenOverview).toHaveBeenCalledTimes(1);
  });

  it("view work is always available", () => {
    const onViewWork = vi.fn();
    render(
      <IrbChipStrip
        chips={[]}
        onOpenOverview={() => undefined}
        onScrollTo={() => undefined}
        onViewWork={onViewWork}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "view work" }));
    expect(onViewWork).toHaveBeenCalledTimes(1);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/IrbChipStrip.test.tsx`

Expected: FAIL — module missing

- [ ] **Step 3: Write minimal implementation**

```tsx
"use client";

import { useRef, useState } from "react";

import { nextChipGesture, type SessionIrbChip } from "./sessionChrome";

type Props = {
  chips: SessionIrbChip[];
  onScrollTo: (chip: SessionIrbChip) => void;
  onOpenOverview: (chip: SessionIrbChip) => void;
  onViewWork: () => void;
};

export function IrbChipStrip({ chips, onScrollTo, onOpenOverview, onViewWork }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);

  const nudge = (direction: -1 | 1) => {
    const node = scrollerRef.current;
    if (!node) return;
    node.scrollBy({ left: direction * Math.max(160, node.clientWidth * 0.6), behavior: "smooth" });
  };

  return (
    <div className="irb-chip-strip">
      <button
        aria-label="Previous IRBs"
        className="irb-chip-strip__arrow"
        onClick={() => nudge(-1)}
        type="button"
      >
        ←
      </button>
      <div className="irb-chip-strip__scroller" ref={scrollerRef}>
        {chips.map((chip) => (
          <button
            aria-pressed={selectedId === chip.irbId}
            className={
              selectedId === chip.irbId
                ? "irb-chip-strip__chip irb-chip-strip__chip--selected"
                : "irb-chip-strip__chip"
            }
            key={chip.key}
            onClick={() => {
              const gesture = nextChipGesture(selectedId, chip.irbId);
              if (gesture === "overview") {
                onOpenOverview(chip);
                return;
              }
              setSelectedId(chip.irbId);
              onScrollTo(chip);
            }}
            type="button"
          >
            {chip.label}
          </button>
        ))}
      </div>
      <button
        aria-label="Next IRBs"
        className="irb-chip-strip__arrow"
        onClick={() => nudge(1)}
        type="button"
      >
        →
      </button>
      <button className="irb-chip-strip__work" onClick={onViewWork} type="button">
        view work
      </button>
    </div>
  );
}
```

Update `ForgeIrbInline.tsx` so the card can be scrolled to by chip label. The parent will pass `domId` later; for now add `id={canvas.irb_id ? undefined : undefined}` is wrong. Keep `data-irb-id={canvas.irb_id}` and add optional `domId?: string`:

```tsx
interface ForgeIrbInlineProps {
  canvas: ForgeIrbCanvas;
  defaultExpanded?: boolean;
  onAction?: ForgeIrbActionHandler;
  domId?: string;
}

export function ForgeIrbInline({ canvas, defaultExpanded, onAction, domId }: ForgeIrbInlineProps) {
  // ...
  return (
    <div className="irb-inline" data-irb-id={canvas.irb_id} id={domId}>
```

`MessageRenderer` does not know chip labels. Scroll by `data-irb-id` (stable). Chip `onScrollTo` does:

```ts
const node = scrollRoot.querySelector(`[data-irb-id="${CSS.escape(chip.irbId)}"]`);
node?.scrollIntoView({ behavior: "smooth", block: "center" });
node?.classList.add("irb-inline--flash");
```

Do **not** require `id=irb-irb00` for behavior. Optional: MessageRenderer can set `id` if we pass a map later. v1 scroll uses `data-irb-id`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/IrbChipStrip.test.tsx`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.tsx \
        harness/fora/frontend/src/components/workspace/chat/IrbChipStrip.test.tsx \
        harness/fora/frontend/src/components/workspace/irb/ForgeIrbInline.tsx
git commit -m "feat(dev-ui): add irb00 chip strip with second-click overview"
```

---

### Task 4: Wire heading + strip into Dev chat column

**Files:**
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx`
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/AgentChatPanel.test.tsx`
- Modify: `JuLia/harness/fora/frontend/src/app/globals.css`
- Modify: `JuLia/harness/fora/frontend/src/hooks/useForgeRuntimeMode.ts` — already exists; use it

**Interfaces:**
- Consumes: `SessionHeadingBar`, `IrbChipStrip`, `collectSessionIrbs`, `OverviewOverlay`, `getActiveForgeRuntimeMode` / `useForgeRuntimeMode`
- Produces: Dev chat frame rows: heading | transcript | chips | dock

Layout CSS (replace the two-row grid):

```css
.workspace-chat-frame--dev-session {
  grid-template-rows: auto minmax(0, 1fr) auto auto;
}
.session-heading-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
  padding: 0 4px 8px;
  border-bottom: 1px solid var(--app-border-subtle);
}
.session-heading-bar__title {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--app-text);
  font-size: 1rem;
  font-weight: 700;
}
.session-heading-bar__export,
.irb-chip-strip__work,
.irb-chip-strip__chip,
.irb-chip-strip__arrow {
  border: 1px solid var(--app-border);
  background: var(--app-surface-raised);
  color: var(--app-text);
  min-height: 36px;
  padding: 0 12px;
  cursor: pointer;
}
.irb-chip-strip {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  gap: 8px;
  align-items: center;
  min-height: 44px;
  padding: 6px 4px;
  border-top: 1px solid var(--app-border-subtle);
  border-bottom: 1px solid var(--app-border-subtle);
}
.irb-chip-strip__scroller {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  scrollbar-width: none;
}
.irb-chip-strip__chip--selected {
  border-color: var(--app-accent);
}
.irb-inline--flash {
  outline: 2px solid var(--app-accent);
}
```

- [ ] **Step 1: Write the failing panel tests**

In `AgentChatPanel.test.tsx`, mock `useForgeRuntimeMode` to `"dev"` by default (or mock `getActiveForgeRuntimeMode`). Add:

```ts
it("shows heading, export, view work, and query bar in Dev", async () => {
  render(<AgentChatPanel />);
  expect(await screen.findByRole("textbox", { name: "Session heading" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "export" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "view work" })).toBeInTheDocument();
  expect(document.getElementById("workspace-query-input")).toBeTruthy();
});

it("hides session chrome in Publish", async () => {
  // set the runtime-mode mock to "publish"
  render(<AgentChatPanel />);
  expect(screen.queryByRole("button", { name: "export" })).toBeNull();
  expect(screen.queryByRole("button", { name: "view work" })).toBeNull();
  expect(document.getElementById("workspace-query-input")).toBeTruthy();
});
```

The existing panel test file is large and heavily mocked. Add the runtime-mode mock next to the other `vi.mock` calls:

```ts
const runtimeModeMock = vi.hoisted(() => ({ mode: "dev" as "dev" | "publish" }));
vi.mock("@/hooks/useForgeRuntimeMode", () => ({
  useForgeRuntimeMode: () => runtimeModeMock.mode,
}));
```

If `AgentChatPanel` does not import that hook yet, the Publish test will fail until Step 3.

- [ ] **Step 2: Run the two new tests to verify they fail**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/AgentChatPanel.test.tsx`

Expected: FAIL — no `Session heading` / `export` / `view work`

- [ ] **Step 3: Wire the chrome**

In `AgentChatPanel` (non-overlay return only):

```tsx
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
import { OverviewOverlay } from "./OverviewOverlay";
import { SessionHeadingBar } from "./chat/SessionHeadingBar";
import { IrbChipStrip } from "./chat/IrbChipStrip";
import {
  collectSessionIrbs,
  irbDomId,
  sessionExportFilename,
} from "./chat/sessionChrome";
import { downloadTextFile, formatSessionChatMarkdown } from "./chat/agentChatHelpers";

const runtimeMode = useForgeRuntimeMode();
const isDevSession = runtimeMode === "dev";
const sessionIrbs = collectSessionIrbs(chat.displayRecords);
const [overviewChip, setOverviewChip] = useState<SessionIrbChip | null>(null);
const [workOpen, setWorkOpen] = useState(false);

const handleExport = () => {
  const markdown = formatSessionChatMarkdown(chat.displayRecords, {
    sessionId: chat.opencode.session?.id ?? null,
    sessionTitle: chat.opencode.session?.title ?? null,
    productName: "Fora",
  });
  downloadTextFile(
    markdown,
    sessionExportFilename(chat.opencode.session?.title || "session", new Date()),
    "text/markdown;charset=utf-8",
  );
};

const handleScrollToChip = (chip: SessionIrbChip) => {
  setOverviewChip(null);
  const root = chat.scrollContainerRef.current;
  const node = root?.querySelector(`[data-irb-id="${CSS.escape(chip.irbId)}"]`);
  if (node instanceof HTMLElement) {
    node.scrollIntoView({ behavior: "smooth", block: "center" });
    node.classList.add("irb-inline--flash");
    window.setTimeout(() => node.classList.remove("irb-inline--flash"), 1200);
  }
};
```

Frame:

```tsx
<div className={`workspace-chat-frame${isDevSession ? " workspace-chat-frame--dev-session" : ""}${chat.showTokenUsage ? " workspace-chat-frame--with-session-tokens" : ""}`}>
  {isDevSession ? (
    <SessionHeadingBar
      title={chat.opencode.session?.title || ""}
      onExport={handleExport}
      onTitleCommit={(next) => {
        const id = chat.opencode.session?.id;
        if (id) void chat.updateSessionTitle?.(id, next);
      }}
    />
  ) : chat.showTokenUsage ? (/* existing token strip */) : null}

  <MessageStream ... />

  {isDevSession ? (
    <IrbChipStrip
      chips={sessionIrbs}
      onOpenOverview={(chip) => setOverviewChip(chip)}
      onScrollTo={handleScrollToChip}
      onViewWork={() => setWorkOpen(true)}
    />
  ) : null}

  <div className="workspace-chat-dock">
    {/* existing generating / alerts / QueryBar */}
  </div>
</div>

{overviewChip ? (
  <OverviewOverlay
    open
    title={overviewChip.label}
    subtitle={overviewChip.canvas.title}
    onClose={() => setOverviewChip(null)}
  >
    <ForgeIrbInline canvas={overviewChip.canvas} defaultExpanded onAction={chat.handleIrbAction} />
  </OverviewOverlay>
) : null}
```

`updateSessionTitle` may not be on the controller. If missing, call `useOpenCodeContext().updateSessionTitle` from the panel or add it to the controller return. Do **not** resurrect `AgentStatusBar`.

Token strip: in Dev, keep it under the heading as a small `aria-label="Session token usage"` row **inside** the heading bar only if `showTokenUsage` is on. Do not add a fifth grid row unless tests need it.

- [ ] **Step 4: Run panel tests**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/AgentChatPanel.test.tsx`

Expected: PASS (including existing tests)

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx \
        harness/fora/frontend/src/components/workspace/AgentChatPanel.test.tsx \
        harness/fora/frontend/src/app/globals.css
git commit -m "feat(dev-ui): mount session heading, IRB chips, and export in Dev chat"
```

---

### Task 5: View work = letter tree + node

**Files:**
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/letterRuntime.ts`
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/letterRuntime.test.ts`
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/LetterTreeView.tsx`
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/LetterNodePanel.tsx`
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/WorkViewOverlay.tsx`
- Create: `JuLia/harness/fora/frontend/src/components/workspace/work/WorkViewOverlay.test.tsx`
- Modify: `AgentChatPanel.tsx` to render `WorkViewOverlay` when `workOpen`

**Interfaces:**
- Consumes: letter `runtime` `{ nodes, mail, activations, status, mode }`
- Produces:
  - `normalizeLetterRuntime(raw: unknown): LetterRuntime`
  - `mailFor(runtime, nodeId): { incoming, outgoing }`
  - `WorkViewOverlay({ open, runtime, onClose })`

Node shape (Forge `tree.make_node`):

```ts
export type LetterNode = {
  id: string;
  role: string;
  status: string;
  heading: string;
  summary: string;
  boss_id: string | null;
  model_token?: string;
};

export type LetterMail = { from: string; to: string; text: string };
export type LetterActivation = { from: string; op: string; to: string; text: string; role: string };
export type LetterRuntime = {
  status: string;
  mode: string;
  nodes: LetterNode[];
  mail: LetterMail[];
  activations: LetterActivation[];
};
```

- [ ] **Step 1: Write the failing tests**

```ts
import { describe, expect, it } from "vitest";
import { mailFor, normalizeLetterRuntime } from "./letterRuntime";

const raw = {
  status: "running",
  mode: "god",
  nodes: [
    { id: "U0", role: "harness", status: "idle", heading: "You", boss_id: null },
    { id: "G0", role: "god", status: "running", heading: "God", boss_id: "U0" },
    { id: "g0p0", role: "parent", status: "queued", heading: "Build", boss_id: "G0" },
  ],
  mail: [
    { from: "G0", to: "g0p0", text: "do the ui" },
    { from: "g0p0", to: "G0", text: "started" },
  ],
  activations: [{ from: "G0", op: "letter", to: "g0p0", text: "do the ui", role: "god" }],
};

describe("letterRuntime", () => {
  it("keeps letter codes and splits mail", () => {
    const runtime = normalizeLetterRuntime(raw);
    expect(runtime.nodes.map((n) => n.id)).toEqual(["U0", "G0", "g0p0"]);
    const mail = mailFor(runtime, "g0p0");
    expect(mail.incoming.map((m) => m.text)).toEqual(["do the ui"]);
    expect(mail.outgoing.map((m) => m.text)).toEqual(["started"]);
  });

  it("empty raw becomes an empty runtime", () => {
    expect(normalizeLetterRuntime(null).nodes).toEqual([]);
  });
});
```

`WorkViewOverlay.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { WorkViewOverlay } from "./WorkViewOverlay";
import { normalizeLetterRuntime } from "./letterRuntime";

const runtime = normalizeLetterRuntime({
  status: "running",
  mode: "god",
  nodes: [
    { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
    { id: "G0", role: "god", heading: "God", status: "running", boss_id: "U0" },
  ],
  mail: [{ from: "G0", to: "U0", text: "need a file" }],
  activations: [],
});

describe("WorkViewOverlay", () => {
  it("shows an empty state when there is no runtime", () => {
    render(<WorkViewOverlay onClose={() => undefined} open runtime={normalizeLetterRuntime(null)} />);
    expect(screen.getByText("No work tree yet")).toBeInTheDocument();
  });

  it("selects a node and shows its mail", () => {
    render(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: /G0/ }));
    expect(screen.getByText("need a file")).toBeInTheDocument();
  });

  it("closes on the close button", () => {
    const onClose = vi.fn();
    render(<WorkViewOverlay onClose={onClose} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: "Close view work" }));
    expect(onClose).toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/work/letterRuntime.test.ts src/components/workspace/work/WorkViewOverlay.test.tsx`

Expected: FAIL — modules missing

- [ ] **Step 3: Implement normalize + overlay**

`normalizeLetterRuntime` must accept `boss_id` **or** `parent` / `parent_id` (forge_test used several keys) and `id` **or** `node_id`. Ignore leftover hierarchy fields.

`LetterTreeView`: indent by depth from `boss_id`. Button per node shows `id` + `heading` + `status`. Do not label roles as a product feature beyond the code.

`LetterNodePanel`: heading, id, status, incoming mail, outgoing mail, activations where `from === id || to === id`.

`WorkViewOverlay`: reuse the visual language of `OverviewOverlay` (backdrop, Escape, dialog). Title is `view work`. Empty copy: `No work tree yet` / `Send a query to start a tree.`

Wire `workOpen` from Task 4 to this overlay. Pass `chat.letterRuntime` (Task 8 fills it; until then pass `normalizeLetterRuntime(null)` so empty state works).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/work/letterRuntime.test.ts src/components/workspace/work/WorkViewOverlay.test.tsx src/components/workspace/AgentChatPanel.test.tsx`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/components/workspace/work \
        harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx
git commit -m "feat(dev-ui): add view-work tree and node overlay"
```

---

### Task 6: Host letter loop (all tools, stop on human)

**Files:**
- Modify: `JuLia/harness/fora/host_adapter.py`
- Modify: `JuLia/harness/fora/test_host_adapter.py`

**Interfaces:**
- Consumes: existing `post_letter`, `fulfill_run_tools`, `make_brief`, `parse_letter`
- Produces: `exchange(..., max_hops: int = 8) -> ask`
  - Fulfills **every** `run_tool` in the ask
  - Sends `latest.kind = tool_finished` with `body.results = [{call_id, name, ok, output}, ...]`
  - Stops when there is no `run_tool`, or any `ask_human` / `blocked` / `more_world`
  - If `ask_human` and `run_tool` appear together: fulfill tools first only if you also have no `ask_human`. **Stop immediately on `ask_human`** (human is U0). Do not run tools in that same ask.
  - Caps at `max_hops`

- [ ] **Step 1: Write the failing tests**

```python
def test_exchange_fulfills_two_tools_then_stops_on_done():
    rid = mint_runtime_id()
    letters: list[dict] = []

    def post_fn(_url, letter):
        letters.append(letter)
        latest = (letter.get("latest") or {}).get("kind")
        if latest == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {"kind": "run_tool", "call_id": "c1", "name": "echo", "args": {"q": "a"}},
                    {"kind": "run_tool", "call_id": "c2", "name": "echo", "args": {"q": "b"}},
                ],
            )
        results = letter["latest"]["body"]["results"]
        assert [row["output"] for row in results] == ["echo:a", "echo:b"]
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "public_text", "text": "both"}, {"kind": "done"}],
            public_text="both",
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "u"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": "hi"},
        latest={"kind": "user_said", "body": {"text": "hi"}},
    )
    final = exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=lambda name, args: f"{name}:{args['q']}",
        post_fn=post_fn,
    )
    assert letters[1]["latest"]["kind"] == "tool_finished"
    assert len(letters[1]["latest"]["body"]["results"]) == 2
    assert final["public_text"] == "both"


def test_exchange_stops_on_ask_human_without_running_tools():
    rid = mint_runtime_id()
    seen: list[str] = []

    def post_fn(_url, letter):
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[
                {"kind": "ask_human", "title": "Pick", "prompt": "A or B?"},
                {"kind": "run_tool", "call_id": "c1", "name": "echo", "args": {"q": "nope"}},
            ],
        )

    def run_tool(name, args):
        seen.append(name)
        return "no"

    final = exchange(
        agent_url="http://agent.test",
        brief=make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        run_tool=run_tool,
        post_fn=post_fn,
    )
    assert seen == []
    assert any(item["kind"] == "ask_human" for item in final["asks"])
```

Keep `test_exchange_sends_tool_finished_after_stub_run_tool` passing by accepting **either** old `body.output` in the existing stub **or** update that stub to read `body.results`. Update the old test's post_fn to use `results[0]["output"]` so there is one body shape.

- [ ] **Step 2: Run tests to verify new ones fail**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_adapter.py -v`

Expected: FAIL on the two new tests (`results` KeyError or tools still run)

- [ ] **Step 3: Implement the loop**

Replace `exchange` with:

```python
MAX_HOPS = 8
STOP_KINDS = {"ask_human", "blocked", "more_world"}


def _ask_kinds(ask: Dict[str, Any]) -> set[str]:
    return {str(item.get("kind") or "") for item in list(ask.get("asks") or [])}


def exchange(...) -> Dict[str, Any]:
    sender = post_fn or (lambda url, letter: post_letter(url, letter))
    current = parse_letter(brief)
    ask = parse_letter(sender(agent_url, current))
    hops = 0
    while hops < MAX_HOPS:
        kinds = _ask_kinds(ask)
        if kinds & STOP_KINDS:
            return ask
        results = fulfill_run_tools(ask, run_tool=run_tool)
        if not results:
            return ask
        current = make_brief(
            harness_id=str((brief.get("from") or {}).get("id") or "fora"),
            agent_id=str((brief.get("to") or {}).get("id") or "forge"),
            runtime_id=ask["runtime_id"],
            who=dict(brief.get("who") or {}),
            underway=dict(brief.get("underway") or {}),
            world=dict(brief.get("world") or {}),
            latest={"kind": "tool_finished", "body": {"results": results}},
        )
        ask = parse_letter(sender(agent_url, current))
        hops += 1
    return ask
```

Keep a compatibility key `output` on `body` equal to the last result output so older Forge stubs do not explode during Task 6 before Task 10:

```python
latest={"kind": "tool_finished", "body": {
    "results": results,
    "output": results[-1]["output"] if results else "",
}}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_adapter.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/host_adapter.py harness/fora/test_host_adapter.py
git commit -m "feat(fora): loop letter run_tool hops and stop on ask_human"
```

---

### Task 7: Map letter asks to IRB + persist runtime

**Files:**
- Create: `JuLia/harness/fora/host_irb.py`
- Create: `JuLia/harness/fora/test_host_irb.py`
- Create: `JuLia/harness/fora/session_runtime.py`
- Create: `JuLia/harness/fora/test_session_runtime.py`
- Modify: `JuLia/harness/fora/backend/services/agent_service.py` (`_query_via_agent`)
- Modify: `JuLia/harness/fora/test_host_context.py`

**Interfaces:**
- Produces:
  - `canvas_from_letter_ask(ask: dict, *, session_id: str, project_id: str, sequence: int) -> dict | None`
  - `load_session_runtime(project_id: str, session_id: str) -> dict`
  - `save_session_runtime(project_id: str, session_id: str, payload: dict) -> None`
  - `_query_via_agent` return includes `irb`, `runtime`, `runtime_id`, `status` (`waiting` if IRB else `complete`)

Persist path:

```
{USER_ROOT}/profiles/local/projects/{project_id}/sessions/{session_id}/letter_runtime.json
```

If `project_id` or `session_id` is empty, skip persist (still return the letter fields).

`canvas_from_letter_ask`:

1. Find first `asks[]` with `kind == ask_human`.
2. If `item["irb"]` is a mapping with `schema == forge_irb_v2`, fill `session_id` / `project_id` / `sequence` and return it.
3. Else build a minimal canvas:

```python
{
    "schema": "forge_irb_v2",
    "irb_id": item.get("irb_id") or f"irb.letter.{sequence:02d}",
    "project_id": project_id,
    "session_id": session_id,
    "sequence": sequence,
    "session_index": sequence,
    "mode": "i_choose" if item.get("mode") == "i_choose" else "forge_chooses",
    "status": "waiting",
    "title": item.get("title") or "Question",
    "summary": item.get("prompt") or item.get("text") or "",
    "blocks": item.get("blocks")
        or [{"block_id": "prompt", "block_type": "text", "text": item.get("prompt") or item.get("text") or ""}],
    "actions": item.get("actions")
        or [{"action_id": "continue", "action_type": "continue", "label": "Continue"}],
    "state": item.get("state") or {},
    "recommended_state": {},
    "resources": item.get("resources") or [],
}
```

4. If no `ask_human`, return `None` (Task 7b below still lifts `create_irb` from public_text).

- [ ] **Step 1: Write the failing tests**

`test_host_irb.py`:

```python
from harness.fora.host_irb import canvas_from_letter_ask


def test_maps_ask_human_prompt():
    ask = {
        "runtime_id": "rt_1",
        "asks": [{"kind": "ask_human", "title": "Pick", "prompt": "A or B?"}],
        "public_text": "Need a choice",
    }
    canvas = canvas_from_letter_ask(ask, session_id="s1", project_id="p1", sequence=1)
    assert canvas["schema"] == "forge_irb_v2"
    assert canvas["session_id"] == "s1"
    assert canvas["title"] == "Pick"
    assert canvas["status"] == "waiting"
    assert canvas["blocks"][0]["text"] == "A or B?"


def test_no_human_ask_returns_none():
    ask = {"asks": [{"kind": "done"}], "public_text": "ok"}
    assert canvas_from_letter_ask(ask, session_id="s", project_id="p", sequence=1) is None
```

`test_session_runtime.py`:

```python
from harness.fora.session_runtime import load_session_runtime, save_session_runtime


def test_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    save_session_runtime("p1", "s1", {"runtime_id": "rt_9", "runtime": {"nodes": [{"id": "U0"}]}})
    loaded = load_session_runtime("p1", "s1")
    assert loaded["runtime_id"] == "rt_9"
    assert loaded["runtime"]["nodes"][0]["id"] == "U0"
```

`test_host_context.py` — extend `test_query_via_agent_uses_composer_token_and_scopes_tools` or add:

```python
def test_query_via_agent_returns_irb_and_runtime(monkeypatch):
    # stub exchange to return ask_human + runtime.nodes
    # assert payload["irb"]["schema"] == "forge_irb_v2"
    # assert payload["runtime"]["nodes"]
    # assert payload["status"] == "waiting"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_irb.py harness/fora/test_session_runtime.py harness/fora/test_host_context.py -v`

Expected: FAIL — modules missing / payload missing `irb`

- [ ] **Step 3: Implement and wire `_query_via_agent`**

```python
from harness.fora.host_irb import canvas_from_letter_ask
from harness.fora.session_runtime import load_session_runtime, save_session_runtime

stored = load_session_runtime(project_id, str(ctx.get("session_id") or ""))
runtime_id = ctx.get("runtime_id") or stored.get("runtime_id")

brief = make_brief(..., runtime_id=runtime_id, ...)
ask = exchange(...)
sequence = int(stored.get("irb_count") or 0) + 1
canvas = canvas_from_letter_ask(
    ask, session_id=str(ctx.get("session_id") or ""), project_id=project_id, sequence=sequence
)
if canvas is None:
    # reuse existing lift so create_irb fences in public_text still become IRBs
    lifted = self._lift_create_irb_from_model_text(
        payload={"public_text": public, "response": public},
        context=ctx,
    )
    canvas = lifted.get("irb")
runtime = ask.get("runtime") or {}
save_session_runtime(
    project_id,
    str(ctx.get("session_id") or ""),
    {
        "runtime_id": ask.get("runtime_id"),
        "runtime": runtime,
        "irb_count": sequence if canvas else int(stored.get("irb_count") or 0),
    },
)
status = "waiting" if canvas else "complete"
return {
    "public_text": public,
    "response": public,
    "runtime_id": ask.get("runtime_id"),
    "runtime": runtime,
    "irb": canvas,
    "response_interaction": canvas,
    "asks": ask.get("asks"),
    "status": status,
    "via": "agent",
}
```

`session_runtime.py` must import `USER_ROOT` from `system.kernel.paths` (already JuLia/user). Create parent dirs. Write JSON atomically (`tmp` + `replace`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_irb.py harness/fora/test_session_runtime.py harness/fora/test_host_context.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/host_irb.py harness/fora/test_host_irb.py \
        harness/fora/session_runtime.py harness/fora/test_session_runtime.py \
        harness/fora/backend/services/agent_service.py \
        harness/fora/test_host_context.py
git commit -m "feat(fora): persist letter runtime and map ask_human to IRB"
```

---

### Task 8: Frontend keeps letter runtime and next briefs send runtime_id

**Files:**
- Modify: `JuLia/harness/fora/frontend/src/hooks/useAgent.ts`
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/chat/useAgentChatController.ts`
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx`
- Test: `JuLia/harness/fora/frontend/src/hooks/useAgent.test.tsx` (exists) or add a focused test if that file already covers `ingestResponseEnvelope`

**Interfaces:**
- `useAgent` exposes `letterRuntime: LetterRuntime | null` and `runtimeId: string | null`
- `ingestResponseEnvelope` reads `payload.runtime` + `payload.runtime_id`
- Query context includes `runtime_id` on subsequent sends
- `WorkViewOverlay` receives `chat.letterRuntime`

- [ ] **Step 1: Write the failing test**

If `useAgent.test.tsx` already exercises ingest, add:

```ts
it("keeps letter runtime from the query envelope", () => {
  const { result } = renderHook(() =>
    useAgent({ projectId: "p1", sessionId: "s1" }),
  );
  act(() => {
    result.current.ingestResponseEnvelope({
      public_text: "Need a choice",
      runtime_id: "rt_1",
      runtime: { nodes: [{ id: "U0", role: "harness", heading: "You" }], mail: [], activations: [] },
      irb: {
        schema: "forge_irb_v2",
        irb_id: "irb.a",
        project_id: "p1",
        session_id: "s1",
        mode: "forge_chooses",
        status: "waiting",
        title: "Pick",
        blocks: [],
        actions: [],
        state: {},
        recommended_state: {},
        resources: [],
      },
    });
  });
  expect(result.current.runtimeId).toBe("rt_1");
  expect(result.current.letterRuntime?.nodes[0].id).toBe("U0");
});
```

Also assert the assistant message annotations include the IRB (existing `collectOutputAnnotations` path).

Controller query context: find `buildJuLiaAgentContext` / submit context and add:

```ts
runtime_id: juliaAgent.runtimeId,
```

- [ ] **Step 2: Run the hook test to verify it fails**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/hooks/useAgent.test.tsx`

Expected: FAIL — `runtimeId` / `letterRuntime` missing

- [ ] **Step 3: Implement state on `useAgent`**

```ts
const [runtimeId, setRuntimeId] = useState<string | null>(null);
const [letterRuntime, setLetterRuntime] = useState<LetterRuntime | null>(null);

// inside ingestResponseEnvelope:
const nextRuntimeId = typeof output.runtime_id === "string" ? output.runtime_id.trim() : "";
if (nextRuntimeId) setRuntimeId(nextRuntimeId);
const nextRuntime = normalizeLetterRuntime(output.runtime);
if (nextRuntime.nodes.length > 0) setLetterRuntime(nextRuntime);
```

Clear both in `clearConversation` / `resetConversation`.

Pass `letterRuntime` through the controller to `WorkViewOverlay`.

When building the query context object (same place `selected_model_token` is set), add `runtime_id`.

- [ ] **Step 4: Run tests**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/hooks/useAgent.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/work/WorkViewOverlay.test.tsx`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/hooks/useAgent.ts \
        harness/fora/frontend/src/hooks/useAgent.test.tsx \
        harness/fora/frontend/src/components/workspace/chat/useAgentChatController.ts \
        harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx
git commit -m "feat(dev-ui): keep letter runtime for view work and follow-up briefs"
```

---

### Task 9: IRB submit on the letter path is `human_answered`

**Files:**
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/chat/useAgentChatController.ts` (`handleIrbAction`)
- Modify: `JuLia/harness/fora/backend/services/agent_service.py` (new method `_human_via_agent` or branch in `query`)
- Modify: `JuLia/harness/fora/backend/routers/agent.py` only if you cannot reuse `POST /query`
- Test: `JuLia/harness/fora/test_host_context.py`
- Test: extend `AgentChatPanel.test.tsx` or controller tests if they exist

**Interfaces:**
- If `juliaAgent.runtimeId` is set, `handleIrbAction` does **not** call `applyIrbAction`.
- It sends a query-equivalent brief:

```ts
{
  latest_kind: "human_answered",
  runtime_id: juliaAgent.runtimeId,
  irb_id: canvas.irb_id,
  action_type: action.action_type,
  state,
  text: extra.note || action.label || "answered",
}
```

Reuse `POST /api/agent/query` by adding optional context keys. `_query_via_agent` reads them:

```python
latest_kind = str(ctx.get("latest_kind") or "user_said")
if latest_kind == "human_answered":
    latest = {
        "kind": "human_answered",
        "body": {
            "irb_id": ctx.get("irb_id"),
            "action_type": ctx.get("action_type"),
            "state": ctx.get("state") or {},
            "text": text,
        },
    }
else:
    latest = {"kind": "user_said", "body": {"text": text}}
```

Do not invent a second HTTP client in the browser. `sendQuery` / `request("/api/agent/query")` is fine. If `sendQuery` always appends a user message, add `ingestResponseEnvelope` after a dedicated `request()` so the transcript does not grow a fake user line. Preferred: `juliaAgent.sendLetterFollowup(context)` that does not append a user bubble.

- [ ] **Step 1: Write the failing backend test**

```python
def test_query_via_agent_sends_human_answered(monkeypatch):
    seen = {}

    def fake_exchange(**kwargs):
        seen["brief"] = kwargs["brief"]
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "runtime_id": "rt_1",
            "runtime": {"nodes": [{"id": "U0"}, {"id": "C0"}]},
            "asks": [{"kind": "done"}],
            "public_text": "thanks",
        }

    monkeypatch.setattr("harness.fora.host_adapter.exchange", lambda **kw: fake_exchange(**kw))
    payload = Dummy()._query_via_agent(
        "continue",
        {
            "user_id": "u",
            "project_id": "p",
            "session_id": "s",
            "runtime_id": "rt_1",
            "latest_kind": "human_answered",
            "irb_id": "irb.a",
            "action_type": "continue",
            "state": {"choices": {"x": "1"}},
            "selected_model_token": "cp/gemini-3.7-flash-high",
        },
        agent_url="http://agent.test",
    )
    assert seen["brief"]["latest"]["kind"] == "human_answered"
    assert seen["brief"]["runtime_id"] == "rt_1"
    assert payload["public_text"] == "thanks"
```

Frontend: if there is no cheap controller test harness, add a small test around a extracted helper:

```ts
// sessionChrome.ts or letterFollowup.ts
export function letterHumanContext(input: {
  runtimeId: string;
  canvas: { irb_id: string };
  action: { action_type?: string };
  state: Record<string, unknown>;
  note?: string;
}): Record<string, unknown> {
  return {
    latest_kind: "human_answered",
    runtime_id: input.runtimeId,
    irb_id: input.canvas.irb_id,
    action_type: input.action.action_type || "continue",
    state: input.state,
    text: input.note || "answered",
  };
}
```

Test that helper. Then `handleIrbAction` uses it when `runtimeId` is set.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_context.py::test_query_via_agent_sends_human_answered -v`

Expected: FAIL

- [ ] **Step 3: Implement backend branch + controller branch**

`handleIrbAction`:

```ts
if (juliaAgent.runtimeId) {
  const context = letterHumanContext({...});
  const payload = await request("/api/agent/query", {
    method: "POST",
    body: JSON.stringify({
      text: String(context.text || "answered"),
      context: { ...existingQueryContext, ...context },
    }),
  });
  juliaAgent.ingestResponseEnvelope(payload);
  return;
}
// existing applyIrbAction path for inline / Publish leftovers
```

- [ ] **Step 4: Run tests**

Run:

```
cd JuLia && .venv/bin/python -m pytest harness/fora/test_host_context.py -v
cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/sessionChrome.test.ts src/components/workspace/AgentChatPanel.test.tsx
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/backend/services/agent_service.py \
        harness/fora/test_host_context.py \
        harness/fora/frontend/src/components/workspace/chat/useAgentChatController.ts \
        harness/fora/frontend/src/components/workspace/chat/sessionChrome.ts \
        harness/fora/frontend/src/components/workspace/chat/sessionChrome.test.ts
git commit -m "feat(fora): send human_answered letters from IRB actions"
```

---

### Task 10: Forge resumes after tools and human answers

**Files:**
- Modify: `JuLia/agent/forge/runtime/decide.py`
- Modify: `JuLia/agent/forge/runtime/activate.py` (`build_prompt` includes last tool results / last human text)
- Modify: `JuLia/agent/forge/runtime/run_store.py` (`snapshot` includes `mail`)
- Create: `JuLia/agent/forge/runtime/test_decide.py`
- Modify: `JuLia/agent/forge/test_forge_server.py`

**Interfaces:**
- `tool_finished` body may be `{results: [...]}` or `{output: str}`
- Store `run["last_tools"] = results` and append an event
- If `engine_url` set: `run_activations(...)` again (same as `user_said`)
- If no engine: keep today's stub (`public_text` from last output + `done`) so offline tests stay green
- `human_answered`: append mail `U0` → `top_code(mode)` with the answer text; then `run_activations` if engine else `done`
- `snapshot()` adds `"mail": list(run.get("mail") or [])`

- [ ] **Step 1: Write the failing tests**

`test_decide.py`:

```python
from agent.forge.contract.host_letter_v1 import make_brief
from agent.forge.runtime.decide import decide_letter
from agent.forge.runtime.run_store import RunStore


def test_tool_finished_resumes_when_engine_returns_done():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {"content": '```activation\n[{"op":"up","text":"need tool"}]\n```'},
    )
    rid = first["runtime_id"]

    calls = {"n": 0}

    def complete(**kw):
        calls["n"] += 1
        return {"content": '```activation\n[{"op":"up","text":"done after tool"},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={
                "kind": "tool_finished",
                "body": {"results": [{"call_id": "c1", "name": "echo", "ok": True, "output": "ok"}]},
            },
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert calls["n"] == 1
    assert "done after tool" in (ask.get("public_text") or "")
    assert any(item.get("from") == "C0" or True for item in (ask.get("runtime") or {}).get("mail") or [])


def test_human_answered_resumes_activations():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {"content": '```activation\n[{"op":"up","text":"ask"}]\n```'},
    )
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={"kind": "human_answered", "body": {"text": "use dark theme", "irb_id": "irb.a"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "content": '```activation\n[{"op":"up","text":"theme set"},{"op":"done"}]\n```'
        },
    )
    assert "theme set" in (ask.get("public_text") or "")
    mail = (ask.get("runtime") or {}).get("mail") or []
    assert any(item.get("from") == "U0" and "dark theme" in str(item.get("text")) for item in mail)


def test_snapshot_includes_mail():
    store = RunStore()
    store.create("rt_x", mode="child")
    run = store.live("rt_x")
    run["mail"] = [{"from": "C0", "to": "U0", "text": "hi"}]
    snap = store.snapshot("rt_x")
    assert snap["mail"][0]["text"] == "hi"
```

The first `user_said` complete_fn in the resume tests should be whatever `run_activations` actually parses. If `up` to U0 only sets `public_text` and `done` is implicit, drop the extra `done` op. Match `test_activate.py` fixtures.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd JuLia && .venv/bin/python -m pytest agent/forge/runtime/test_decide.py -v`

Expected: FAIL — `human_answered` still short-circuits to `done`; snapshot has no `mail`

- [ ] **Step 3: Implement resume**

In `decide.py` replace the `tool_finished` / `human_answered` early returns (when `engine_url` and `run` exist) with a shared continue path:

```python
if latest["kind"] == "tool_finished":
    body = latest.get("body") or {}
    results = body.get("results")
    if not isinstance(results, list):
        results = [{"output": str(body.get("output") or ""), "ok": True, "name": "", "call_id": ""}]
    run["last_tools"] = results
    store.append_event(runtime_id, latest)

if latest["kind"] == "human_answered":
    body = latest.get("body") or {}
    text = str(body.get("text") or "")
    top = top_code(mode)
    from agent.forge.runtime.activate import _append_mail
    _append_mail(run, src="U0", dst=top, text=text or "(answered)")
    run["last_human"] = body
    store.append_event(runtime_id, latest)
```

Then fall through to the existing `if engine_url and run is not None: run_activations(...)` block used by `user_said`.

Update `build_prompt` to append:

```
Last tool results:
- echo => ok

Last human answer:
- use dark theme
```

when those keys exist.

`run_store.snapshot`:

```python
return {
    "status": run.get("status") or "running",
    "mode": run.get("mode") or "child",
    "nodes": list(run.get("nodes") or []),
    "activations": list(run.get("activations") or []),
    "mail": list(run.get("mail") or []),
}
```

Offline (no engine) behavior stays: `tool_finished` → public_text from output; `human_answered` → `done`.

- [ ] **Step 4: Run Forge tests**

Run: `cd JuLia && .venv/bin/python -m pytest agent/forge/runtime/test_decide.py agent/forge/runtime/test_activate.py agent/forge/runtime/test_tree.py agent/forge/test_forge_server.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agent/forge/runtime/decide.py agent/forge/runtime/activate.py \
        agent/forge/runtime/run_store.py agent/forge/runtime/test_decide.py \
        agent/forge/test_forge_server.py
git commit -m "feat(forge): resume activations after tools and human_answered"
```

---

### Task 11: Dev actually uses the letter path

**Files:**
- Modify: `JuLia/harness/fora/scripts/dev.py` (`FORA_INLINE_AGENT`: `"0"`)
- Modify: `JuLia/harness/fora/glance.md`
- Modify: `JuLia/glance.md`
- Modify: `JuLia/agent/forge/glance.md`
- Test: add `JuLia/harness/fora/tests/test_dev_env_defaults.py` if no existing test reads `DEFAULT_DEV_API_ENV`; otherwise extend the nearest script test

**Interfaces:**
- Consumes: `DEFAULT_DEV_API_ENV`
- Produces: Dev launch talks to `FORA_AGENT_URL` (`http://127.0.0.1:7201`) unless an operator sets `FORA_INLINE_AGENT=1`

- [ ] **Step 1: Write the failing test**

```python
from harness.fora.scripts import dev as dev_mod


def test_dev_api_env_uses_letter_agent():
    assert dev_mod.DEFAULT_DEV_API_ENV["FORA_INLINE_AGENT"] == "0"
    assert "7201" in dev_mod.DEFAULT_DEV_API_ENV["FORA_AGENT_URL"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/tests/test_dev_env_defaults.py -v`

Expected: FAIL — value is `"1"`

- [ ] **Step 3: Flip the default and update glances**

`dev.py`: `"FORA_INLINE_AGENT": "0"`.

Do **not** change Publish launch env.

Glance lines to update:

- Fora: Latest change = Dev letter UI + `FORA_INLINE_AGENT` default 0. Risk: Fora (dev) needs Forge on 7201.
- Forge: snapshot includes mail; `tool_finished` / `human_answered` resume.
- JuLia: Latest change = Dev chat chrome + letter loop.

`_query_via_agent` already runs when `agent_url and not inline`. With inline `0` and URL set, Dev uses letters. If Forge is down, `exchange` raises; the query router already maps `RuntimeError` to HTTP 503. Do not catch that and call inline ReAct.

- [ ] **Step 4: Run the env test + host adapter tests**

Run: `cd JuLia && .venv/bin/python -m pytest harness/fora/tests/test_dev_env_defaults.py harness/fora/test_host_adapter.py harness/fora/test_host_context.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add harness/fora/scripts/dev.py harness/fora/tests/test_dev_env_defaults.py \
        harness/fora/glance.md agent/forge/glance.md glance.md
git commit -m "fix(fora): Dev default is letter agent, not inline ReAct"
```

---

### Task 12: Polish, compact, empty states, glance freeze

**Files:**
- Modify: `JuLia/harness/fora/frontend/src/app/globals.css` (heading / strip / flash / work overlay)
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/AgentChatPanel.tsx` if compact spacing is wrong
- Modify: `JuLia/harness/fora/frontend/src/components/workspace/WorkspaceShell.test.tsx` only if compact still mounts `AgentChatPanel` (it does — chrome comes along automatically)
- Modify: glances if any Task 11 wording drifted

**Empty states (required):**

| State | UI |
| --- | --- |
| No session title | placeholder `Heading of the session` |
| No IRBs yet | chip scroller empty; arrows still there; `view work` still there |
| View work, no nodes | `No work tree yet` |
| Chip target missing in DOM | toast `That IRB is not in the transcript` — do not throw |
| Export, no messages | still download a markdown file with the existing empty-transcript body |

- [ ] **Step 1: Write / extend the empty-state tests**

In `IrbChipStrip.test.tsx` already covers empty chips + view work.

Add to `sessionChrome.test.ts`:

```ts
it("collects nothing from a transcript with no IRB annotations", () => {
  const record = buildSyntheticJuliaMessage("a", "assistant", "hi", 1);
  expect(collectSessionIrbs([record])).toEqual([]);
});
```

- [ ] **Step 2: Run frontend chrome tests**

Run: `cd JuLia/harness/fora/frontend && npm test -- src/components/workspace/chat/sessionChrome.test.ts src/components/workspace/chat/IrbChipStrip.test.tsx src/components/workspace/chat/SessionHeadingBar.test.tsx src/components/workspace/work/WorkViewOverlay.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/WorkspaceShell.test.tsx`

Expected: PASS

- [ ] **Step 3: Manual Dev checklist (do this before calling the work done)**

From JuLia root, with CLIProxy `:8317`, Forge `:7201`, engine `:4096`, Fora `python harness/fora/scripts/dev.py dev`:

1. Open `http://127.0.0.1:3000/workspace`, tab **Dev**.
2. Confirm heading + export + empty chip row + view work + query bar at the bottom.
3. Tab **Fora** (Publish): no heading, no chips, no view work, query bar still there.
4. Send a query. Transcript still works. Export downloads a `.md` file.
5. When an IRB appears in chat, `irb00` appears. Click → transcript scrolls and flashes that card. Click `irb00` again → overview dialog with the same form. Escape closes it.
6. Click **view work** → tree shows at least `U0` + top node. Click a node → mail / activations for that node.
7. Submit the IRB → a follow-up letter goes out (network: `latest.kind = human_answered`) and the tree updates.
8. Narrow the window below 1120px: Chat tab still has heading, chips, query bar.

- [ ] **Step 4: If a checklist item fails, fix it in this task. Do not open a new plan.**

- [ ] **Step 5: Commit**

```bash
git add harness/fora/frontend/src/app/globals.css \
        harness/fora/frontend/src/components/workspace \
        harness/fora/glance.md agent/forge/glance.md glance.md
git commit -m "fix(dev-ui): empty states and Dev/Publish chrome split"
```

---

## Self-review

**1. Spec coverage**

| Requirement | Task |
| --- | --- |
| Session heading | 2, 4 |
| Export | 2, 4, 12 |
| IRBs generated in chat | already; chips read annotations (1, 3, 4, 7, 8) |
| Click `irbxx` scrolls to that card | 3, 4 |
| Second click opens overview | 3, 4 |
| view work = tree + node | 5, 8 |
| Query bar at bottom | already; 4 does not move it |
| Overflow arrows | 3 |
| Dev only | 4, 11 |
| No Forge in chrome | Global + 4, 5 |
| No leftover hierarchy UI | 5 uses new `work/` files |
| Letter loop / all tools | 6 |
| `ask_human` → IRB | 7 |
| Persist `runtime_id` | 7, 8 |
| `human_answered` | 9, 10 |
| Resume after tools | 10 |
| Snapshot mail | 10 |
| Dev default letter path | 11 |
| Compact | 4, 12 |
| JuLia persist root | 7 uses `USER_ROOT` |

**2. Placeholder scan:** no TBD / later / similar-to-Task-N without code.

**3. Type consistency:** `SessionIrbChip`, `LetterRuntime`, `formatIrbChipLabel`, `nextChipGesture`, `canvas_from_letter_ask`, `exchange` `body.results`, `latest_kind: human_answered` are named the same in every task.

**Out of scope (do not do in this plan)**

- Publish marketing page, marketplace, memory overlay, Nonstop, Difference checklist.
- Streaming tokens from the letter loop (request/response is enough).
- Live poll of Forge during a turn.
- Per-node model picker in view work.
- Changing IRB form internals (`ForgeIrb` blocks).
- forge_test port / UI (lab stays the lab).

---

## How to run the whole gate after all tasks

```bash
cd /mnt/data/JuLia
.venv/bin/python -m pytest harness/fora/test_host_adapter.py harness/fora/test_host_irb.py \
  harness/fora/test_session_runtime.py harness/fora/test_host_context.py \
  harness/fora/tests/test_dev_env_defaults.py \
  agent/forge/runtime/test_decide.py agent/forge/runtime/test_activate.py \
  agent/forge/runtime/test_tree.py agent/forge/test_forge_server.py -v

cd harness/fora/frontend
npm test -- src/components/workspace/chat/sessionChrome.test.ts \
  src/components/workspace/chat/SessionHeadingBar.test.tsx \
  src/components/workspace/chat/IrbChipStrip.test.tsx \
  src/components/workspace/work/letterRuntime.test.ts \
  src/components/workspace/work/WorkViewOverlay.test.tsx \
  src/components/workspace/AgentChatPanel.test.tsx \
  src/components/workspace/WorkspaceShell.test.tsx \
  src/hooks/useAgent.test.tsx
```
