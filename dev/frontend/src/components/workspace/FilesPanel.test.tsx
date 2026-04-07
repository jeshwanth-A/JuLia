import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CONTEXT_FILE_DRAG_MIME, decodeContextDragPayload } from "./contextDrag";

const refreshFilesMock = vi.hoisted(() => vi.fn());
const toggleFavoriteMock = vi.hoisted(() => vi.fn(async () => {}));
const createFileMock = vi.hoisted(() => vi.fn(async () => ({})));
const requestDrawOpenMock = vi.hoisted(() => vi.fn());
const runtimeFilesState = vi.hoisted(() => ({
  files: [] as Array<Record<string, unknown>>,
}));

vi.mock("@/hooks/useRuntimeFiles", () => ({
  useRuntimeFiles: () => ({
    files: runtimeFilesState.files,
    loading: false,
    error: null,
    refreshFiles: refreshFilesMock,
    toggleFavorite: toggleFavoriteMock,
    createFile: createFileMock,
  }),
}));

vi.mock("./WorkspaceEventContexts", () => ({
  RUNTIME_FILES_CHANGED_EVENT: "julia:runtime-files-changed",
  useAgentContext: () => ({
    requestDrawOpen: requestDrawOpenMock,
  }),
}));

vi.mock("./useWorkspaceHelpDetails", () => ({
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

import { FilesPanel } from "./FilesPanel";

describe("FilesPanel", () => {
  beforeEach(() => {
    refreshFilesMock.mockClear();
    toggleFavoriteMock.mockClear();
    createFileMock.mockClear();
    requestDrawOpenMock.mockClear();
    runtimeFilesState.files = [
      {
        file_id: "file-root",
        location: "README.md",
        title: "README.md",
        role: "document",
        description: "",
        tags: [],
        media_type: "text/markdown",
        size_bytes: 64,
        updated_at: "2026-03-28T08:00:00Z",
        archived: false,
        favorite: false,
      },
      {
        file_id: "file-app",
        location: "src/app/index.tsx",
        title: "index.tsx",
        role: "code",
        description: "",
        tags: [],
        media_type: "text/plain",
        size_bytes: 180,
        updated_at: "2026-03-28T08:00:00Z",
        archived: false,
        favorite: false,
      },
      {
        file_id: "file-button",
        location: "src/components/button.tsx",
        title: "button.tsx",
        role: "code",
        description: "",
        tags: [],
        media_type: "text/plain",
        size_bytes: 220,
        updated_at: "2026-03-28T08:00:00Z",
        archived: false,
        favorite: true,
      },
    ];
  });

  it("does not render its own Files heading and computes descendant counts in tree view", () => {
    render(<FilesPanel projectId="project-1" />);

    fireEvent.click(screen.getByRole("button", { name: "Tree View" }));

    expect(screen.queryByRole("heading", { name: "Files" })).toBeNull();
    expect(screen.getByRole("button", { name: "Add File" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Draw Canvas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();

    const srcFolder = screen.getByRole("button", { name: /src 2/i });
    fireEvent.click(srcFolder);

    expect(screen.getByText("app")).toBeInTheDocument();
    expect(screen.getByText("components")).toBeInTheDocument();
  });

  it("shows the same file rows in folders mode", () => {
    render(<FilesPanel projectId="project-1" />);

    fireEvent.click(screen.getByRole("button", { name: "Folders View" }));

    expect(screen.getByText("README.md")).toBeInTheDocument();
    expect(screen.getByText("src/app")).toBeInTheDocument();
    expect(screen.getByText("index.tsx")).toBeInTheDocument();
  });

  it("opens a file overview on double click from grid view", () => {
    render(<FilesPanel projectId="project-1" />);

    fireEvent.click(screen.getByRole("button", { name: "Open README.md" }));

    expect(screen.getByRole("dialog", { name: "README.md" })).toBeInTheDocument();
    expect(screen.getByText("Summary")).toBeInTheDocument();
    expect(screen.getByText("Path")).toBeInTheDocument();
  });

  it("serializes file metadata for query-bar drag and drop", () => {
    render(<FilesPanel projectId="project-1" />);

    const card = screen.getByRole("button", { name: "Open README.md" });
    const setData = vi.fn();
    const dataTransfer = {
      setData,
      effectAllowed: "none",
    };

    fireEvent.dragStart(card, { dataTransfer });

    expect(card).toHaveAttribute("draggable", "true");
    const encodedPayload = setData.mock.calls.find(([type]) => type === CONTEXT_FILE_DRAG_MIME)?.[1];
    expect(typeof encodedPayload).toBe("string");

    const payload = decodeContextDragPayload(String(encodedPayload));
    expect(payload).toMatchObject({
      fileId: "file-root",
      fromSection: "files",
      token: "README.md",
      label: "README.md",
      detail: "README.md",
    });
  });
});
