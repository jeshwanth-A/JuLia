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
    model: "codex-lb/gpt-5.4",
    modelLabel: "gpt-5.4 (codex-lb)",
    queryMode: "forge_choose",
    executionMode: "dynamic_both",
    thinkingDisplay: "collapsible",
    showThinking: true,
    showToolDetails: true,
    showGovernedProgress: false,
    showFollowUpPrompt: true,
  }),
}));

import { WorkItemsPanel } from "./WorkItemsPanel";

describe("WorkItemsPanel", () => {
  beforeEach(() => {
    listWorkItemsMock.mockClear();
    deleteWorkItemMock.mockClear();
    toastSuccessMock.mockClear();
    toastErrorMock.mockClear();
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
      expect(deleteWorkItemMock).toHaveBeenCalledWith("wi-1");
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
});
