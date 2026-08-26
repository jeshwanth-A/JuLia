import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const submitQueryMock = vi.hoisted(() => vi.fn());
const createDurableMemoryMock = vi.hoisted(() => vi.fn());
const deleteDurableMemoryMock = vi.hoisted(() => vi.fn());
const listDurableMemoriesMock = vi.hoisted(() => vi.fn());
const listSavedContextNotesMock = vi.hoisted(() => vi.fn());
const listMemorySummariesMock = vi.hoisted(() => vi.fn());
const listMemoryTombstonesMock = vi.hoisted(() => vi.fn());
const listMemoryAssemblyTracesMock = vi.hoisted(() => vi.fn());
const updateDurableMemoryMock = vi.hoisted(() => vi.fn());

const baseMemory = {
  id: "memory-project-1",
  user_id: "user-1",
  project_id: "project-1",
  scope: "project",
  kind: "project_rule",
  content: "Always run the memory tests before release.",
  normalized_subject: "release checks",
  tags: ["release"],
  confidence: 0.95,
  importance: 0.8,
  status: "active",
  pinned: false,
  deprioritized: false,
  injection_disabled: false,
  source: { kind: "explicit_user_remember" },
  source_refs: [{ kind: "explicit_user_remember" }],
  metadata: {},
  created_at: "2026-04-27T00:00:00.000Z",
  updated_at: "2026-04-27T00:00:00.000Z",
  last_used_at: null,
  use_count: 0,
  version: 1,
};

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => ({ state: { session: { id: "session-1" } } }),
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({ state: { currentProjectId: "project-1" } }),
}));

vi.mock("./WorkspaceEventContexts", () => ({
  useWorkspaceContext: () => ({ submitQuery: submitQueryMock }),
}));

vi.mock("@/lib/toast", () => ({
  toast: { error: vi.fn(), info: vi.fn(), success: vi.fn() },
}));

vi.mock("@/lib/api", () => ({
  createDurableMemory: createDurableMemoryMock,
  deleteDurableMemory: deleteDurableMemoryMock,
  deleteMemorySummary: vi.fn(),
  deleteSavedContextNote: vi.fn(),
  listDurableMemories: listDurableMemoriesMock,
  listMemoryAssemblyTraces: listMemoryAssemblyTracesMock,
  listMemorySummaries: listMemorySummariesMock,
  listMemoryTombstones: listMemoryTombstonesMock,
  listSavedContextNotes: listSavedContextNotesMock,
  updateDurableMemory: updateDurableMemoryMock,
  updateSavedContextNote: vi.fn(),
}));

import { MemoryManager } from "./MemoryManager";

describe("MemoryManager", () => {
  beforeEach(() => {
    submitQueryMock.mockReset();
    createDurableMemoryMock.mockReset();
    deleteDurableMemoryMock.mockReset();
    listDurableMemoriesMock.mockReset();
    listSavedContextNotesMock.mockReset();
    listMemorySummariesMock.mockReset();
    listMemoryTombstonesMock.mockReset();
    listMemoryAssemblyTracesMock.mockReset();
    updateDurableMemoryMock.mockReset();

    listDurableMemoriesMock.mockImplementation(async (options: { scope?: string; status?: string }) => {
      if (options.status === "deleted") return { count: 0, records: [] };
      if (options.scope === "all_projects") {
        return { count: 1, records: [{ ...baseMemory, id: "memory-all-1", scope: "all_projects", project_id: null }] };
      }
      return { count: 1, records: [baseMemory] };
    });
    listSavedContextNotesMock.mockImplementation(async (options: { status?: string }) => ({
      count: options.status === "deleted" ? 0 : 1,
      records: options.status === "deleted"
        ? []
        : [{
            id: "note-1",
            user_id: "user-1",
            project_id: "project-1",
            session_id: "session-1",
            assistant_message_id: "assistant-1",
            content: "This answer anchors the launch checklist.",
            order_index: 0,
            status: "active",
            source: { kind: "user_saved_context" },
            created_at: "2026-04-27T00:00:00.000Z",
            updated_at: "2026-04-27T00:00:00.000Z",
          }],
    }));
    listMemorySummariesMock.mockImplementation(async (options: { status?: string }) => ({
      count: options.status === "deleted" ? 0 : 1,
      records: options.status === "deleted"
        ? []
        : [{
            id: "summary-1",
            user_id: "user-1",
            project_id: "project-1",
            session_id: "session-1",
            scope: "session",
            summary_kind: "compaction",
            covered_message_ids: ["message-1"],
            covered_note_ids: ["note-1"],
            content: { user_goal: "Implement memory manager.", decisions: ["Show traces in dev mode."] },
            token_count_estimate: 42,
            status: "active",
            created_at: "2026-04-27T00:00:00.000Z",
            updated_at: "2026-04-27T00:00:00.000Z",
          }],
    }));
    listMemoryTombstonesMock.mockResolvedValue({ count: 1, records: [] });
    listMemoryAssemblyTracesMock.mockResolvedValue({
      count: 1,
      records: [{
        id: "trace-1",
        user_id: "user-1",
        project_id: "project-1",
        session_id: "session-1",
        turn_id: "turn-1",
        selected_memory_scope: "current_project",
        included_summary_ids: ["summary-1"],
        included_note_ids: ["note-1"],
        included_durable_memory_ids: ["memory-project-1"],
        excluded_candidates: [{ id: "memory-old", reason: "conflict" }],
        conflicts: [],
        token_budget: { memory_tokens_used: 11, summary_tokens_used: 22 },
        prompt_block_order: ["memory_scope", "durable-memory-memory-project-1"],
        created_at: "2026-04-27T00:00:00.000Z",
      }],
    });
    updateDurableMemoryMock.mockImplementation(async (id: string, patch: Record<string, unknown>) => ({
      record: { ...baseMemory, id, ...patch },
    }));
    createDurableMemoryMock.mockImplementation(async (payload: Record<string, unknown>) => ({
      record: {
        ...baseMemory,
        id: "memory-created-1",
        scope: payload.scope,
        project_id: payload.project_id,
        kind: payload.kind,
        content: payload.content,
        tags: payload.tags,
      },
    }));
    deleteDurableMemoryMock.mockImplementation(async (id: string) => ({
      memory: {
        ...baseMemory,
        id,
        status: "deleted",
        deleted_at: "2026-04-27T01:00:00.000Z",
      },
      tombstone: {
        id: "tombstone-1",
        memory_id: id,
        reason: "user_forget",
        created_at: "2026-04-27T01:00:00.000Z",
      },
    }));
  });

  it("renders manager tabs and the trace viewer", async () => {
    render(<MemoryManager />);

    expect(await screen.findByRole("tab", { name: /^Project Memories/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /All-Project Memories/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Saved Context Notes/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Summaries/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Deleted\/History/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Memory Debug/i }));
    expect(await screen.findByText("Prompt Block Order")).toBeInTheDocument();
    expect(screen.getByText("durable-memory-memory-project-1")).toBeInTheDocument();
  });

  it("lets users pin and edit durable memories", async () => {
    render(<MemoryManager />);

    const memoryText = await screen.findByText("Always run the memory tests before release.");
    const record = memoryText.closest(".memory-manager__record") as HTMLElement;

    fireEvent.click(within(record).getByRole("button", { name: "Pin" }));
    await waitFor(() => {
      expect(updateDurableMemoryMock).toHaveBeenCalledWith("memory-project-1", { pinned: true });
    });

    fireEvent.click(within(record).getByRole("button", { name: "Edit" }));
    fireEvent.change(within(record).getByLabelText("Content"), {
      target: { value: "Run memory, frontend, and backend checks before release." },
    });
    fireEvent.click(within(record).getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(updateDurableMemoryMock).toHaveBeenCalledWith("memory-project-1", {
        content: "Run memory, frontend, and backend checks before release.",
        kind: "project_rule",
        tags: ["release"],
      });
    });
  });

  it("lets users create and delete durable memories", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<MemoryManager />);

    fireEvent.click(await screen.findByRole("button", { name: "New Memory" }));
    fireEvent.change(screen.getByLabelText("Content"), {
      target: { value: "Run the Phase 10 memory gate before release." },
    });
    fireEvent.change(screen.getByLabelText("Tags"), {
      target: { value: "phase10, release" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));

    await waitFor(() => {
      expect(createDurableMemoryMock).toHaveBeenCalledWith({
        project_id: "project-1",
        scope: "project",
        kind: "project_fact",
        content: "Run the Phase 10 memory gate before release.",
        tags: ["phase10", "release"],
        confidence: 1,
        importance: 0.8,
        source: {
          kind: "manual_manager_edit",
          project_id: "project-1",
          session_id: "session-1",
        },
      });
    });

    const memoryText = await screen.findByText("Always run the memory tests before release.");
    const record = memoryText.closest(".memory-manager__record") as HTMLElement;
    fireEvent.click(within(record).getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(deleteDurableMemoryMock).toHaveBeenCalledWith("memory-project-1");
    });
    fireEvent.click(screen.getByRole("tab", { name: /Deleted\/History/i }));
    expect(await screen.findByText("deleted")).toBeInTheDocument();
    confirmSpy.mockRestore();
  });

  it("submits the project memory inspection query path", async () => {
    render(<MemoryManager />);

    fireEvent.click(await screen.findByRole("button", { name: "Ask Project Memory" }));

    expect(submitQueryMock).toHaveBeenCalledWith(expect.stringContaining("What do you remember about this project?"));
  });
});
