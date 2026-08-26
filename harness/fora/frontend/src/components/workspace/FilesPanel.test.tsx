import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { act } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  deleteRuntimeFile,
  downloadRuntimeFile,
  getRuntimeFileContent,
  getRuntimeFilePreview,
  listProjects,
  listRuntimeFiles,
  transferRuntimeFile,
  updateRuntimeFileContent,
  updateRuntimeFile,
} from "@/lib/api";

import { CONTEXT_FILE_DRAG_MIME, decodeContextDragPayload } from "./contextDrag";
import { FilesPanel } from "./FilesPanel";

const refreshFilesMock = vi.fn();
const createFileMock = vi.fn();
const requestDrawOpenMock = vi.fn();
const workspaceStateMock = vi.hoisted(() => ({
  state: {
    interactionFileRequest: null,
  },
  setCurrentProjectId: vi.fn(),
  setInteractionFileRequest: vi.fn(),
}));

const currentProjectFilesState = {
  files: [] as Array<Record<string, unknown>>,
};

vi.mock("@/lib/api", () => ({
  deleteRuntimeFile: vi.fn(),
  downloadRuntimeFile: vi.fn(),
  getRuntimeFileContent: vi.fn(),
  getRuntimeFilePreview: vi.fn(),
  listProjects: vi.fn(),
  listRuntimeFiles: vi.fn(),
  transferRuntimeFile: vi.fn(),
  updateRuntimeFileContent: vi.fn(),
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
const mockedGetRuntimeFilePreview = vi.mocked(getRuntimeFilePreview);
const mockedGetRuntimeFileContent = vi.mocked(getRuntimeFileContent);
const mockedTransferRuntimeFile = vi.mocked(transferRuntimeFile);
const mockedUpdateRuntimeFile = vi.mocked(updateRuntimeFile);
const mockedUpdateRuntimeFileContent = vi.mocked(updateRuntimeFileContent);
const mockedDeleteRuntimeFile = vi.mocked(deleteRuntimeFile);
const mockedDownloadRuntimeFile = vi.mocked(downloadRuntimeFile);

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
    mockedGetRuntimeFilePreview.mockReset();
    mockedGetRuntimeFileContent.mockReset();
    mockedTransferRuntimeFile.mockReset();
    mockedUpdateRuntimeFile.mockReset();
    mockedUpdateRuntimeFileContent.mockReset();
    mockedDeleteRuntimeFile.mockReset();
    mockedDownloadRuntimeFile.mockReset();
    workspaceStateMock.setCurrentProjectId.mockReset();
    workspaceStateMock.setInteractionFileRequest.mockReset();
    workspaceStateMock.state.interactionFileRequest = null;

    mockedGetRuntimeFilePreview.mockResolvedValue({
      file_id: "file-query",
      preview_kind: "code",
      media_type: "text/plain",
      size_bytes: 128,
      text_excerpt: "console.log('hello');",
      editable: true,
      warnings: [],
    } as never);
    mockedGetRuntimeFileContent.mockResolvedValue({
      file_id: "file-query",
      content: "console.log('hello');",
      editable: true,
      truncated: false,
      file: makeFile({
        file_id: "file-query",
        title: "query.tsx",
        location: "src/app/query.tsx",
        project_id: "project-1",
        size_bytes: 128,
      }),
    } as never);
    mockedTransferRuntimeFile.mockResolvedValue({} as never);
    mockedUpdateRuntimeFile.mockResolvedValue(makeFile({}) as never);
    mockedUpdateRuntimeFileContent.mockResolvedValue({
      file_id: "file-query",
      content: "console.log('updated');",
      editable: true,
      truncated: false,
      file: makeFile({
        file_id: "file-query",
        title: "query.tsx",
        location: "src/app/query.tsx",
        project_id: "project-1",
        size_bytes: 128,
      }),
    } as never);
    mockedDeleteRuntimeFile.mockResolvedValue({ deleted: true } as never);
    mockedDownloadRuntimeFile.mockResolvedValue(undefined);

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

  it("shows project buttons above current-project tree and switches panel-local view", async () => {
    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.getByRole("button", { name: "Tree" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Grid" })).toBeInTheDocument();

    const allButton = screen.getByRole("button", { name: "All Projects" });
    const alphaButton = screen.getByRole("button", { name: "Alpha" });
    const betaButton = screen.getByRole("button", { name: "Beta" });

    expect(allButton).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Forge_name" })).toBeNull();
    expect(allButton).toHaveAttribute("aria-pressed", "false");
    expect(alphaButton).toHaveAttribute("aria-pressed", "true");
    expect(betaButton).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(betaButton);
    await waitFor(() => {
      expect(betaButton).toHaveAttribute("aria-pressed", "true");
      expect(alphaButton).toHaveAttribute("aria-pressed", "false");
    });
    expect(workspaceStateMock.setCurrentProjectId).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /src/i }));
    fireEvent.click(screen.getByRole("button", { name: /app/i }));
    expect(screen.getByText("query.tsx")).toBeInTheDocument();
  });

  it("opens a compact title and content editor from a file click", async () => {
    mockedUpdateRuntimeFile.mockResolvedValueOnce(makeFile({
      file_id: "file-query",
      title: "query-updated.tsx",
      location: "src/app/query.tsx",
      project_id: "project-1",
      size_bytes: 128,
    }) as never);

    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /src/i }));
    fireEvent.click(screen.getByRole("button", { name: /app/i }));
    const row = screen.getByText("query.tsx").closest(".files-panel__row");
    expect(row).not.toBeNull();
    fireEvent.click(row as HTMLElement);

    const titleInput = await screen.findByLabelText("File title");
    expect(screen.getByRole("dialog", { name: "File overview" })).toHaveClass("files-panel__overview-dialog");
    expect(titleInput).toHaveValue("query.tsx");
    expect(await screen.findByDisplayValue("console.log('hello');")).toBeInTheDocument();
    expect(screen.queryByText("Path")).not.toBeInTheDocument();
    expect(screen.queryByText("Role")).not.toBeInTheDocument();
    expect(screen.queryByText("Tags")).not.toBeInTheDocument();
    expect(screen.queryByText("Description")).not.toBeInTheDocument();
    expect(screen.queryByText("Notes")).not.toBeInTheDocument();
    expect(screen.queryByText("Archived")).not.toBeInTheDocument();
    expect(screen.queryByText(/Transfer to project/i)).not.toBeInTheDocument();

    fireEvent.change(titleInput, { target: { value: "query-updated.tsx" } });
    fireEvent.change(screen.getByDisplayValue("console.log('hello');"), { target: { value: "console.log('updated');" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(mockedUpdateRuntimeFileContent).toHaveBeenCalledWith("file-query", {
        project_id: "project-1",
        content: "console.log('updated');",
      });
      expect(mockedUpdateRuntimeFile).toHaveBeenCalledWith("file-query", {
        project_id: "project-1",
        title: "query-updated.tsx",
      });
    });
  });

  it("keeps download, favorite, and delete actions in the file context menu", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /src/i }));
    fireEvent.click(screen.getByRole("button", { name: /app/i }));
    const row = screen.getByText("query.tsx").closest(".files-panel__row");
    expect(row).not.toBeNull();

    fireEvent.contextMenu(row as HTMLElement);
    fireEvent.click(await screen.findByRole("menuitem", { name: "Download" }));

    await waitFor(() => {
      expect(mockedDownloadRuntimeFile).toHaveBeenCalledWith("file-query", {
        projectId: "project-1",
        filename: "query.tsx",
      });
    });

    fireEvent.contextMenu(row as HTMLElement);
    fireEvent.click(await screen.findByRole("menuitem", { name: "Add favorite" }));

    await waitFor(() => {
      expect(mockedUpdateRuntimeFile).toHaveBeenCalledWith("file-query", {
        project_id: "project-1",
        favorite: true,
      });
    });

    fireEvent.contextMenu(row as HTMLElement);
    fireEvent.click(await screen.findByRole("menuitem", { name: "Delete" }));

    await waitFor(() => {
      expect(mockedDeleteRuntimeFile).toHaveBeenCalledWith("file-query", {
        projectId: "project-1",
        deleteFile: true,
      });
    });

    confirmSpy.mockRestore();
  });

  it("highlights only All Projects when the aggregate view is selected", async () => {
    currentProjectFilesState.files = [];

    render(<FilesPanel projectId="space-project" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.getByRole("button", { name: "All Projects" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Alpha" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "Beta" })).toHaveAttribute("aria-pressed", "false");
  });

  it("keeps unique project-switcher entries when no default-space project exists", async () => {
    mockedListProjects.mockResolvedValueOnce({
      projects: [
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

    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.getByRole("button", { name: "All Projects" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Alpha" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Beta" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "All Projects" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "Alpha" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Beta" })).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(screen.getByRole("button", { name: "Beta" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Beta" })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByRole("button", { name: "Alpha" })).toHaveAttribute("aria-pressed", "false");
    expect(workspaceStateMock.setCurrentProjectId).not.toHaveBeenCalled();

    expect(
      errorSpy.mock.calls.some(([message]) =>
        String(message).includes("Encountered two children with the same key"),
      ),
    ).toBe(false);

    errorSpy.mockRestore();
  });

  it("opens the shared draw canvas from the files panel", async () => {
    render(<FilesPanel projectId="project-1" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByTitle("Draw canvas"));

    expect(requestDrawOpenMock).toHaveBeenCalledWith("files");
  });

  it("renders the All Projects tree with empty project directories still visible", async () => {
    mockedListProjects.mockResolvedValueOnce({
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
    } as never);

    mockedListRuntimeFiles.mockImplementation(async (options) => {
      const nextProjectId = typeof options === "object" && options !== null && "projectId" in options
        ? String(options.projectId ?? "")
        : "";

      if (nextProjectId === "space-project") {
        return {
          count: 0,
          files: [],
        } as never;
      }

      if (nextProjectId === "project-1") {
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
        count: 0,
        files: [],
      } as never;
    });

    currentProjectFilesState.files = [];

    render(<FilesPanel projectId="space-project" />);

    await waitFor(() => expect(mockedListProjects).toHaveBeenCalledTimes(1));

    expect(screen.queryByRole("button", { name: "Forge_name" })).toBeNull();
    expect(screen.getAllByRole("button", { name: /Gamma/i })).toHaveLength(2);
    expect(screen.queryByText("No files in All Projects.")).toBeNull();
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
