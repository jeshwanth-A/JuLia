import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listWorkItemsMock = vi.hoisted(() =>
  vi.fn(async () => ({
    count: 2,
    work_items: [
      {
        work_item_id: "wi-1",
        kind: "analysis",
        title: "Alpha task",
        summary: "Investigate the failing left rail state.",
        status: "pending",
        created_at: "2026-03-27T04:30:00.000Z",
        updated_at: "2026-03-27T04:30:00.000Z",
        tags: ["ui"],
        related_context_files: [],
        related_files: [],
        related_tools: [],
        related_action_ids: [],
        clarifying_questions: [],
        custom_tests: [],
        response_interaction: null,
        schema: "work_item.v1",
        query_text: "",
        content: "",
        provenance: {},
        storage_ref: "",
        test_proposals: [],
        steps: [],
      },
      {
        work_item_id: "wi-2",
        kind: "code",
        title: "Beta task",
        summary: "Ship the polished sidebar pass.",
        status: "in_progress",
        created_at: "2026-03-26T04:30:00.000Z",
        updated_at: "2026-03-26T04:30:00.000Z",
        tags: [],
        related_context_files: [],
        related_files: [],
        related_tools: [],
        related_action_ids: [],
        clarifying_questions: [],
        custom_tests: [],
        response_interaction: null,
        schema: "work_item.v1",
        query_text: "",
        content: "",
        provenance: {},
        storage_ref: "",
        test_proposals: [],
        steps: [],
      },
    ],
  })),
);
const deleteWorkItemMock = vi.hoisted(() => vi.fn(async () => ({ deleted: true })));
const toastSuccessMock = vi.hoisted(() => vi.fn());
const toastErrorMock = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
}));

vi.mock("@/lib/api", () => ({
  listWorkItems: listWorkItemsMock,
  deleteWorkItem: deleteWorkItemMock,
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    success: toastSuccessMock,
    error: toastErrorMock,
  },
}));

vi.mock("../useWorkspaceHelpDetails", () => ({
  useWorkspaceHelpDetails: () => ({
    model: "openai/gpt-5",
    modelLabel: "gpt-5 (openai)",
    queryMode: "forge_choose",
    executionMode: "dynamic_both",
    thinkingDisplay: "collapsible",
    showThinking: true,
    showToolDetails: true,
    showGovernedProgress: false,
    showFollowUpPrompt: true,
  }),
}));

vi.mock("../WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: workspaceStateMock,
  }),
}));

import { WorkItemsPanel } from "./WorkItemsPanel";

function makeWorkItem(id: string, title: string, projectId: string) {
  return {
    work_item_id: id,
    kind: "analysis",
    title,
    summary: `${title} summary.`,
    status: "pending",
    created_at: "2026-03-27T04:30:00.000Z",
    updated_at: "2026-03-27T04:30:00.000Z",
    tags: [],
    related_context_files: [],
    related_files: [],
    related_tools: [],
    related_action_ids: [],
    clarifying_questions: [],
    custom_tests: [],
    response_interaction: null,
    schema: "work_item.v1",
    query_text: "",
    content: "",
    provenance: {},
    project_id: projectId,
    storage_ref: `user/profiles/local/projects/${projectId}/state/artifacts/${id}.json`,
    test_proposals: [],
    steps: [],
  };
}

describe("WorkItemsPanel", () => {
  beforeEach(() => {
    listWorkItemsMock.mockClear();
    deleteWorkItemMock.mockClear();
    toastSuccessMock.mockClear();
    toastErrorMock.mockClear();
    workspaceStateMock.currentProjectId = null;
  });

  it("confirms and deletes selected work items", async () => {
    render(<WorkItemsPanel />);

    expect(await screen.findByText("Alpha task")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Select work items" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Select" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "Delete (1)" }));

    expect(screen.getByRole("dialog", { name: "Delete this work item?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete work item" }));

    await waitFor(() => {
      expect(deleteWorkItemMock).toHaveBeenCalledWith("wi-1", { projectId: null });
    });

    expect(screen.queryByText("Alpha task")).not.toBeInTheDocument();
    expect(toastSuccessMock).toHaveBeenCalledWith("Work item deleted.");
  });

  it("opens a work item overview on double click", async () => {
    render(<WorkItemsPanel />);

    const alphaCard = await screen.findByRole("button", { name: "Work item Alpha task" });
    fireEvent.doubleClick(alphaCard);

    expect(screen.getByRole("dialog", { name: "Alpha task" })).toBeInTheDocument();
    expect(screen.getAllByText("Investigate the failing left rail state.").length).toBeGreaterThan(0);
    expect(screen.getByText("Links")).toBeInTheDocument();
  });

  it("scopes work items to the active project", async () => {
    workspaceStateMock.currentProjectId = "project-123";
    listWorkItemsMock.mockResolvedValueOnce({
      count: 3,
      work_items: [
        {
          work_item_id: "wi-project",
          kind: "analysis",
          title: "Project task",
          summary: "Project-scoped work item.",
          status: "pending",
          created_at: "2026-03-27T04:30:00.000Z",
          updated_at: "2026-03-27T04:30:00.000Z",
          tags: [],
          related_context_files: [],
          related_files: [],
          related_tools: [],
          related_action_ids: [],
          clarifying_questions: [],
          custom_tests: [],
          response_interaction: null,
          schema: "work_item.v1",
          query_text: "",
          content: "",
          provenance: {},
          storage_ref: "user/profiles/local/projects/project-123/state/artifacts/wi-project.json",
          test_proposals: [],
          steps: [],
        },
        {
          work_item_id: "wi-other",
          kind: "analysis",
          title: "Other project task",
          summary: "Should not show in this project.",
          status: "pending",
          created_at: "2026-03-27T04:31:00.000Z",
          updated_at: "2026-03-27T04:31:00.000Z",
          tags: [],
          related_context_files: [],
          related_files: [],
          related_tools: [],
          related_action_ids: [],
          clarifying_questions: [],
          custom_tests: [],
          response_interaction: null,
          schema: "work_item.v1",
          query_text: "",
          content: "",
          provenance: {},
          storage_ref: "user/profiles/local/projects/project-999/state/artifacts/wi-other.json",
          test_proposals: [],
          steps: [],
        },
        {
          work_item_id: "wi-workspace",
          kind: "analysis",
          title: "Workspace task",
          summary: "Workspace-scoped work item.",
          status: "pending",
          created_at: "2026-03-27T04:32:00.000Z",
          updated_at: "2026-03-27T04:32:00.000Z",
          tags: [],
          related_context_files: [],
          related_files: [],
          related_tools: [],
          related_action_ids: [],
          clarifying_questions: [],
          custom_tests: [],
          response_interaction: null,
          schema: "work_item.v1",
          query_text: "",
          content: "",
          provenance: {},
          storage_ref: "user/profiles/local/state/artifacts/wi-workspace.json",
          test_proposals: [],
          steps: [],
        },
      ],
    });

    render(<WorkItemsPanel />);

    expect(await screen.findByText("Project task")).toBeInTheDocument();
    expect(screen.queryByText("Other project task")).not.toBeInTheDocument();
    expect(screen.queryByText("Workspace task")).not.toBeInTheDocument();
  });

  it("closes stale work item dialogs and selections on project switch", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    listWorkItemsMock.mockImplementation(async ({ projectId }: { projectId?: string | null } = {}) => ({
      count: 1,
      work_items:
        projectId === "project-b"
          ? [makeWorkItem("wi-b", "Beta project task", "project-b")]
          : [makeWorkItem("wi-a", "Alpha project task", "project-a")],
    }));

    const { rerender } = render(<WorkItemsPanel />);

    const alphaCard = await screen.findByRole("button", { name: "Work item Alpha project task" });
    fireEvent.doubleClick(alphaCard);
    expect(screen.getByRole("dialog", { name: "Alpha project task" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Select work items" }));
    fireEvent.click(screen.getByRole("button", { name: "Select" }));
    expect(screen.getByRole("button", { name: "Delete (1)" })).toBeInTheDocument();

    workspaceStateMock.currentProjectId = "project-b";
    rerender(<WorkItemsPanel />);

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Alpha project task" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Delete (1)" })).not.toBeInTheDocument();
      expect(screen.queryByText("Alpha project task")).not.toBeInTheDocument();
      expect(screen.getByText("Beta project task")).toBeInTheDocument();
    });
  });
});
