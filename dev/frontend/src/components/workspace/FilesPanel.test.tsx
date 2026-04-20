import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { act } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  listProjects,
  listRuntimeFiles,
  transferRuntimeFile,
  updateRuntimeFile,
} from "@/lib/api";

import { CONTEXT_FILE_DRAG_MIME, decodeContextDragPayload } from "./contextDrag";
import { FilesPanel } from "./FilesPanel";

const refreshFilesMock = vi.fn();
const createFileMock = vi.fn();
const requestDrawOpenMock = vi.fn();
const workspaceStateMock = vi.hoisted(() => ({
  setCurrentProjectId: vi.fn(),
}));

const currentProjectFilesState = {
  files: [] as Array<Record<string, unknown>>,
};

vi.mock("@/lib/api", () => ({
  listProjects: vi.fn(),
  listRuntimeFiles: vi.fn(),
  transferRuntimeFile: vi.fn(),
  updateRuntimeFile: vi.fn(),
}));

vi.mock("@/hooks/useForgeAccountProfile", () => ({
  useForgeAccountProfile: () => ({
    profile: {
      forge_name: "",
    },
    loading: false,
    error: null,
    refresh: vi.fn(),
  }),
}));

vi.mock("@/hooks/useRuntimeFiles", () => ({
  useRuntimeFiles: () => ({
    files: currentProjectFilesState.files,
    loading: false,
    error: null,
    refreshFiles: refreshFilesMock,
    createFile: createFileMock,
  }),
}));

vi.mock("./WorkspaceEventContexts", () => ({
  RUNTIME_FILES_CHANGED_EVENT: "julia:runtime-files-changed",
  PROJECTS_CHANGED_EVENT: "julia:workspace-projects-changed",
  useAgentContext: () => ({
    requestDrawOpen: requestDrawOpenMock,
  }),
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => workspaceStateMock,
}));

const mockedListProjects = vi.mocked(listProjects);
const mockedListRuntimeFiles = vi.mocked(listRuntimeFiles);
const mockedTransferRuntimeFile = vi.mocked(transferRuntimeFile);
const mockedUpdateRuntimeFile = vi.mocked(updateRuntimeFile);

function makeFile(overrides: Record<string, unknown>) {
  return {
    schema: "runtime_file.v1",
    file_id: "file-default",
    title: "untitled.txt",
    location: "untitled.txt",
    source: "upload",
    role: "code",
    description: "",
    notes: "",
    preview: "",
    tags: [],
    favorite: false,
    archived: false,
    media_type: "text/plain",
    size_bytes: 64,
    related_vision_ids: [],
    source_tool_name: "files_panel_upload",
    project_id: null,
    storage_mode: "inline",
    storage_ref: "",
    created_at: "2026-04-15T18:37:32Z",
    updated_at: "2026-04-15T18:37:32Z",
    provenance: {},
    ...overrides,
  };
}

describe("FilesPanel", () => {
  beforeEach(() => {
    refreshFilesMock.mockReset();
    createFileMock.mockReset();
    requestDrawOpenMock.mockReset();
    mockedListProjects.mockReset();
    mockedListRuntimeFiles.mockReset();
    mockedTransferRuntimeFile.mockReset();
    mockedUpdateRuntimeFile.mockReset();
    workspaceStateMock.setCurrentProjectId.mockReset();

    mockedTransferRuntimeFile.mockResolvedValue({} as never);
    mockedUpdateRuntimeFile.mockResolvedValue(makeFile({}) as never);

    mockedListProjects.mockResolvedValue({
      projects: [
        {
          id: "space-project",
          user_id: "user-1",
          name: "Forge_name",
          parameters: {},
          state: { workspace_role: "default_space" },
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
        {
          id: "project-1",
          user_id: "user-1",
          name: "Alpha",
          parameters: {},
          state: {},
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "Beta",
          parameters: {},
          state: {},
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
      ],
    } as never);

    mockedListRuntimeFiles.mockImplementation(async (options) => {
      const projectId = typeof options === "object" && options !== null && "projectId" in options
        ? String(options.projectId ?? "")
        : "";

      if (projectId === "space-project") {
        return {
          count: 1,
          files: [
            makeFile({
              file_id: "file-space",
              title: "brand-kit.md",
              location: "docs/brand-kit.md",
              project_id: "space-project",
            }),
          ],
        } as never;
      }

      if (projectId === "project-1") {
        return {
          count: 1,
          files: [
            makeFile({
              file_id: "file-query",
              title: "query.tsx",
              location: "src/app/query.tsx",
              project_id: "project-1",
              size_bytes: 128,
            }),
          ],
        } as never;
      }

      return {
        count: 1,
        files: [
          makeFile({
            file_id: "file-plan",
            title: "plan.md",
            location: "notes/plan.md",
            project_id: "project-2",
          }),
        ],
      } as never;
    });

    currentProjectFilesState.files = [
      makeFile({
        file_id: "file-query",
        title: "query.tsx",
        location: "src/app/query.tsx",
        project_id: "project-1",
        size_bytes: 128,
      }),
    ];
  });

  it("shows project buttons above current-project tree and switches through the workspace state", async () => {
    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.getByRole("button", { name: "Tree" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Grid" })).toBeInTheDocument();

    const forgeButton = screen.getByRole("button", { name: "Forge_name" });
    const alphaButton = screen.getByRole("button", { name: "Alpha" });
    const betaButton = screen.getByRole("button", { name: "Beta" });

    expect(forgeButton).toBeInTheDocument();
    expect(alphaButton).toHaveAttribute("aria-pressed", "true");
    expect(betaButton).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(betaButton);
    expect(workspaceStateMock.setCurrentProjectId).toHaveBeenCalledWith("project-2");

    fireEvent.click(screen.getByRole("button", { name: /src/i }));
    fireEvent.click(screen.getByRole("button", { name: /app/i }));
    expect(screen.getByText("query.tsx")).toBeInTheDocument();
  });

  it("shows a project root in the tree and strips the synthetic files segment from paths", async () => {
    currentProjectFilesState.files = [
      makeFile({
        file_id: "file-prefixed",
        title: "readme.md",
        location: "files/docs/readme.md",
        project_id: "project-1",
      }),
    ];

    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.getByRole("button", { name: "Alpha" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /docs/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /files/i })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /docs/i }));
    expect(screen.getByText("readme.md")).toBeInTheDocument();
  });

  it("serializes current-project grid cards for query-bar drag and drop", async () => {
    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: "Grid" }));

    const card = screen.getByRole("button", { name: /query\.tsx/i });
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
      fileId: "file-query",
      fromSection: "files",
      token: "src/app/query.tsx",
      label: "query.tsx",
      detail: "src/app/query.tsx",
    });
  });

  it("refreshes the project list when project mutations are signaled", async () => {
    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    mockedListProjects.mockImplementationOnce(async () => ({
      projects: [
        {
          id: "space-project",
          user_id: "user-1",
          name: "Forge_name",
          parameters: {},
          state: { workspace_role: "default_space" },
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
        {
          id: "project-1",
          user_id: "user-1",
          name: "Alpha",
          parameters: {},
          state: {},
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
        {
          id: "project-3",
          user_id: "user-1",
          name: "Gamma",
          parameters: {},
          state: {},
          archived_at: null,
          created_at: "2026-04-15T18:37:32Z",
          updated_at: "2026-04-15T18:37:32Z",
        },
      ],
      files: [],
    } as never));

    act(() => {
      window.dispatchEvent(new CustomEvent("julia:workspace-projects-changed"));
    });

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("button", { name: "Gamma" })).toBeInTheDocument();
  });
});
