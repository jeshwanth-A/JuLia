import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  createRuntimeFile,
  getRuntimeFileContent,
  listProjects,
  listRuntimeRunnableFiles,
  runRuntimeRunnableFile,
  type ProjectRecord,
  type RuntimeRunnableFileRecord,
} from "@/lib/api";

import { ProgramsPanel } from "./ProgramsPanel";

const workspaceStateMock = vi.hoisted(() => ({
  interactionProgramRequest: null as null,
  setInteractionProgramRequest: vi.fn(),
  setResourceSubTab: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  createRuntimeFile: vi.fn(),
  getRuntimeFileContent: vi.fn(),
  listProjects: vi.fn(),
  listRuntimeRunnableFiles: vi.fn(),
  runRuntimeRunnableFile: vi.fn(),
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: {
      interactionProgramRequest: workspaceStateMock.interactionProgramRequest,
    },
    setInteractionProgramRequest: workspaceStateMock.setInteractionProgramRequest,
    setResourceSubTab: workspaceStateMock.setResourceSubTab,
  }),
}));

const mockedCreateRuntimeFile = vi.mocked(createRuntimeFile);
const mockedGetRuntimeFileContent = vi.mocked(getRuntimeFileContent);
const mockedListProjects = vi.mocked(listProjects);
const mockedListRuntimeRunnableFiles = vi.mocked(listRuntimeRunnableFiles);
const mockedRunRuntimeRunnableFile = vi.mocked(runRuntimeRunnableFile);

function makeProject(id: string, name: string, defaultSpace = false): ProjectRecord {
  return {
    id,
    user_id: "user-1",
    name,
    parameters: {},
    state: defaultSpace ? { workspace_role: "default_space" } : {},
    created_at: "2026-05-04T00:00:00Z",
    updated_at: "2026-05-04T00:00:00Z",
  };
}

function makeRunnable(overrides: Partial<RuntimeRunnableFileRecord>): RuntimeRunnableFileRecord {
  return {
    schema: "runtime_runnable_file_v1",
    runnable_file_id: "file-alpha-main",
    file_id: "file-alpha-main",
    project_id: "project-alpha",
    title: "main.py",
    location: "src/main.py",
    extension: ".py",
    runner: "python",
    media_type: "text/x-python",
    size_bytes: 42,
    updated_at: "2026-05-04T10:00:00Z",
    source_editable: true,
    run_requires_confirmation: false,
    ...overrides,
  };
}

describe("ProgramsPanel", () => {
  const defaultProject = makeProject("project-default", "Forge", true);
  const alphaProject = makeProject("project-alpha", "Project Alpha");
  const betaProject = makeProject("project-beta", "Project Beta");
  const alphaRunnable = makeRunnable({});
  const alphaJavascriptFile = makeRunnable({
    runnable_file_id: "file-alpha-script",
    file_id: "file-alpha-script",
    title: "script.js",
    location: "src/script.js",
    extension: ".js",
    runner: "node",
    media_type: "text/javascript",
    updated_at: "2026-05-04T09:00:00Z",
  });
  const alphaHtmlFile = makeRunnable({
    runnable_file_id: "file-alpha-index",
    file_id: "file-alpha-index",
    title: "index.html",
    location: "index.html",
    extension: ".html",
    runner: "html",
    media_type: "text/html",
    updated_at: "2026-05-04T08:00:00Z",
  });

  beforeEach(() => {
    workspaceStateMock.setInteractionProgramRequest.mockReset();
    workspaceStateMock.setResourceSubTab.mockReset();
    mockedCreateRuntimeFile.mockReset();
    mockedGetRuntimeFileContent.mockReset();
    mockedListProjects.mockReset();
    mockedListRuntimeRunnableFiles.mockReset();
    mockedRunRuntimeRunnableFile.mockReset();
    mockedListProjects.mockResolvedValue({
      projects: [defaultProject, alphaProject, betaProject],
    });
    mockedListRuntimeRunnableFiles.mockImplementation(async (options) => {
      const projectId = options?.projectId;
      return {
        schema: "runtime_runnable_files_v1",
        project_id: projectId ?? "",
        count: projectId === "project-alpha" ? 3 : 0,
        runnable_files: projectId === "project-alpha" ? [alphaRunnable, alphaJavascriptFile, alphaHtmlFile] : [],
      };
    });
    mockedRunRuntimeRunnableFile.mockResolvedValue({
      schema: "runtime_runnable_file_run_v1",
      project_id: "project-alpha",
      runnable_file_id: "file-alpha-main",
      file_id: "file-alpha-main",
      status: "completed",
      exit_code: 0,
      stdout: "hello from Forge",
      stderr: "",
    });
  });

  it("aggregates runnable files across projects and runs with the owning project id", async () => {
    render(<ProgramsPanel projectId="project-default" />);

    expect(await screen.findByRole("button", { name: /Open main\.py/i })).toBeInTheDocument();
    expect(screen.getByText(/Same as Files/i)).toBeInTheDocument();
    expect(screen.getByText("script.js")).toBeInTheDocument();
    expect(screen.getByText("index.html")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Run main\.py/i }));

    await waitFor(() => {
      expect(mockedRunRuntimeRunnableFile).toHaveBeenCalledWith(
        "file-alpha-main",
        expect.objectContaining({ project_id: "project-alpha" }),
      );
    });
    const overview = await screen.findByRole("dialog", { name: "Run overview" });
    expect(overview).toBeInTheDocument();
    expect(await screen.findByText("hello from Forge")).toBeInTheDocument();
  });

  it("lets an empty project add a starter runnable file", async () => {
    mockedCreateRuntimeFile.mockResolvedValue({
      schema: "runtime_file_v1",
      file_id: "file-beta-program",
      project_id: "project-beta",
      title: "page.html",
      location: "page.html",
      source: "programs_panel",
      media_type: "text/html",
      size_bytes: 34,
      role: "artifact",
      description: "",
      notes: "",
      preview: "",
      tags: [],
      favorite: false,
      archived: false,
      related_vision_ids: [],
      source_tool_name: "programs_panel_create",
      storage_mode: "managed",
      storage_ref: "files/page.html",
      created_at: "2026-05-04T10:00:00Z",
      updated_at: "2026-05-04T10:00:00Z",
      provenance: {},
    });

    render(<ProgramsPanel projectId="project-alpha" />);

    await screen.findByRole("button", { name: /Project Beta/i });
    fireEvent.click(screen.getByRole("button", { name: /Project Beta/i }));

    expect(await screen.findByText(/No runnable files in Project Beta/i)).toBeInTheDocument();
    const addButtons = screen.getAllByRole("button", { name: "Add runnable" });
    fireEvent.click(addButtons[addButtons.length - 1]);
    fireEvent.click(await screen.findByRole("menuitem", { name: /HTML/i }));

    await waitFor(() => {
      expect(mockedCreateRuntimeFile).toHaveBeenCalledWith(expect.objectContaining({
        project_id: "project-beta",
        filename: expect.stringMatching(/^page-\d+\.html$/),
        media_type: "text/html",
        source_tool_name: "programs_panel_create",
      }));
    });
  });

  it("previews html runnable files in the centered overlay without opening the source editor", async () => {
    mockedRunRuntimeRunnableFile.mockResolvedValueOnce({
      schema: "runtime_runnable_file_run_v1",
      project_id: "project-alpha",
      runnable_file_id: "file-alpha-index",
      file_id: "file-alpha-index",
      status: "completed",
      exit_code: 0,
      stdout: "HTML preview is ready for index.html.",
      stderr: "",
    });
    mockedGetRuntimeFileContent.mockResolvedValue({
      schema: "runtime_file_content_v1",
      file: {
        schema: "runtime_file_v1",
        file_id: "file-alpha-index",
        project_id: "project-alpha",
        title: "index.html",
        location: "index.html",
        source: "programs_panel",
        media_type: "text/html",
        size_bytes: 37,
        role: "artifact",
        description: "",
        notes: "",
        preview: "",
        tags: [],
        favorite: false,
        archived: false,
        related_vision_ids: [],
        source_tool_name: "programs_panel",
        storage_mode: "managed",
        storage_ref: "files/index.html",
        created_at: "2026-05-04T10:00:00Z",
        updated_at: "2026-05-04T10:00:00Z",
        provenance: {},
      },
      content: "<!doctype html><h1>Preview works</h1><script>window.__previewLeak = true;</script>",
      encoding: "utf-8",
      editable: true,
      truncated: false,
      size_bytes: 37,
      line_count: 1,
      error: null,
    });

    render(<ProgramsPanel projectId="project-alpha" />);

    fireEvent.click(await screen.findByRole("button", { name: /Preview index\.html/i }));

    await waitFor(() => {
      expect(mockedRunRuntimeRunnableFile).toHaveBeenCalledWith(
        "file-alpha-index",
        expect.objectContaining({ project_id: "project-alpha" }),
      );
    });
    await waitFor(() => {
      expect(mockedGetRuntimeFileContent).toHaveBeenCalledWith(
        "file-alpha-index",
        expect.objectContaining({ projectId: "project-alpha" }),
      );
    });
    expect(await screen.findByRole("dialog", { name: "Run overview" })).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "HTML preview" })).toBeInTheDocument();
    expect(screen.getByTitle("Preview of index.html")).toHaveAttribute(
      "srcdoc",
      expect.stringContaining("Preview works"),
    );
    expect(screen.getByTitle("Preview of index.html")).not.toHaveAttribute(
      "srcdoc",
      expect.stringContaining("<script"),
    );
    expect(workspaceStateMock.setResourceSubTab).not.toHaveBeenCalled();
  });
});
