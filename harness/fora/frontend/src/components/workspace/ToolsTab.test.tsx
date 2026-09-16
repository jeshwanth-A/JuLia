import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { createTool, deleteTool, listProjects, listTools, testTool, updateTool, type ProjectRecord, type ToolRecord } from "@/lib/api";

import { CONTEXT_FILE_DRAG_MIME, decodeContextDragPayload } from "./contextDrag";
import { ToolsTab } from "./ToolsTab";
import { QUERY_ATTACH_TOKEN_EVENT, TOOLS_STATE_CHANGE_EVENT } from "./WorkspaceEventContexts";
import { WORKSPACE_STATE_STORAGE_KEY, WorkspaceStateProvider } from "./WorkspaceStateContext";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    listProjects: vi.fn(),
    listTools: vi.fn(),
    createTool: vi.fn(async ({ tool }: { tool?: ToolRecord } = {}) => ({ registered: true, tool })),
    deleteTool: vi.fn(async () => ({ deleted: true })),
    testTool: vi.fn(async () => ({ tool: undefined, tool_id: "project_macro", passed: true, status: "passed" })),
    updateTool: vi.fn(async ({ tool }: { tool?: ToolRecord } = {}) => ({ tool })),
  };
});

const mockedCreateTool = vi.mocked(createTool);
const mockedDeleteTool = vi.mocked(deleteTool);
const mockedListProjects = vi.mocked(listProjects);
const mockedListTools = vi.mocked(listTools);
const mockedTestTool = vi.mocked(testTool);
const mockedUpdateTool = vi.mocked(updateTool);

function project(overrides: Partial<ProjectRecord>): ProjectRecord {
  return {
    id: "project-a",
    user_id: "user-1",
    name: "Alpha",
    parameters: {},
    state: {},
    created_at: "2026-04-29T00:00:00Z",
    updated_at: "2026-04-29T00:00:00Z",
    ...overrides,
  };
}

function tool(overrides: Partial<ToolRecord>): ToolRecord {
  return {
    id: "read_file",
    name: "read_file",
    description: "Read a project file.",
    category: "files",
    tool_type: "system",
    interaction_type: "toggle",
    enabled: true,
    requires_model: false,
    parameters: {},
    schema: {
      type: "object",
      properties: {},
    },
    scope_class: "system",
    authority_class: "locked_base",
    ui_visibility: "visible",
    prompt_visibility: "visible",
    risk_level: "low",
    source_owner: "forge",
    ...overrides,
  };
}

function renderToolsTab() {
  return render(
    <WorkspaceStateProvider>
      <ToolsTab />
    </WorkspaceStateProvider>,
  );
}

describe("ToolsTab", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    mockedUpdateTool.mockResolvedValue({ tool: tool({}) });
    mockedCreateTool.mockResolvedValue({
      registered: true,
      tool: tool({
        id: "project_new",
        name: "project_new",
        description: "New project tool.",
        category: "project",
        tool_type: "dynamic",
        scope_class: "project",
        project_id: "project-a",
        authority_class: "project_package",
        ui_visibility: "scoped",
        prompt_visibility: "scoped",
        is_dynamic: true,
        source: "dynamic",
      }),
    });
    mockedDeleteTool.mockResolvedValue({ deleted: true });
    mockedTestTool.mockResolvedValue({ tool: undefined, tool_id: "project_macro", passed: true, status: "passed" });
    mockedListProjects.mockResolvedValue({
      projects: [
        project({ id: "project-a", name: "Alpha" }),
        project({ id: "project-b", name: "Beta" }),
      ],
    });
    mockedListTools.mockImplementation(async (options) => {
      const projectId =
        options && typeof options === "object" && "projectId" in options
          ? String(options.projectId ?? "")
          : "";
      const baseTools = [
        tool({ id: "read_file", name: "read_file", category: "files" }),
        tool({
          id: "generate_image",
          name: "generate_image",
          description: "Generate an image from a prompt.",
          category: "vision",
          authority_class: "forge_domain",
          risk_level: "routine",
        }),
        tool({
          id: "run_script",
          name: "run_script",
          description: "Run a script through the governed runtime.",
          category: "execution",
          authority_class: "gated_risky",
          ui_visibility: "gated",
          prompt_visibility: "gated",
          risk_level: "high",
        }),
        tool({
          id: "list_files",
          name: "list_files",
          description: "Legacy file list.",
          category: "files",
          authority_class: "compatibility_hidden",
          ui_visibility: "hidden",
          prompt_visibility: "hidden",
          risk_level: "compatibility",
        }),
        tool({
          id: "register_vision_tool",
          name: "register_vision_tool",
          description: "Deprecated alias.",
          category: "vision",
          authority_class: "deprecated_remove",
          ui_visibility: "hidden",
          prompt_visibility: "hidden",
          risk_level: "deprecated",
        }),
        tool({
          id: "bash",
          name: "bash",
          description: "Kernel shell primitive.",
          category: "kernel",
          authority_class: "kernel_primitive",
          ui_visibility: "hidden",
          prompt_visibility: "hidden",
          risk_level: "internal",
          source_owner: "opencode_kernel",
        }),
      ];
      if (projectId === "project-a") {
        return {
          tools: [
            ...baseTools,
            tool({
              id: "project_macro",
              name: "project_macro",
              description: "Project generated macro.",
              category: "project",
              tool_type: "dynamic",
              scope_class: "project",
              project_id: "project-a",
              authority_class: "project_package",
              ui_visibility: "scoped",
              prompt_visibility: "scoped",
              risk_level: "declared",
              source_owner: "project",
              is_dynamic: true,
              source: "dynamic",
              install_status: "installed",
              test_status: "untested",
            }),
          ],
        };
      }
      return { tools: baseTools };
    });
  });

  it("shows All Projects as scoped additions without inherited Fora tools or hidden internals", async () => {
    window.localStorage.setItem(WORKSPACE_STATE_STORAGE_KEY, JSON.stringify({
      splitRatio: 0.5,
      chatOpen: true,
      contextOpen: true,
      sidebarOpen: true,
      sidebarWidth: 252,
      sidebarTab: "projects",
      currentProjectId: "project-a",
      contextTab: "tools",
      resourceSubTab: "tools",
    }));

    renderToolsTab();

    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    expect(screen.queryByText("read_file")).not.toBeInTheDocument();
    expect(screen.queryByText("generate_image")).not.toBeInTheDocument();
    expect(screen.queryByText("run_script")).not.toBeInTheDocument();
    expect(screen.queryByText("list_files")).not.toBeInTheDocument();
    expect(screen.queryByText("register_vision_tool")).not.toBeInTheDocument();
    expect(screen.queryByText("bash")).not.toBeInTheDocument();
    expect(mockedListTools.mock.calls.every(([options]) => !(
      options && typeof options === "object" && "includeHidden" in options
    ))).toBe(true);
    expect(screen.getByRole("button", { name: "All Projects" })).toBeInTheDocument();
    expect(screen.getByText("Visible 1")).toBeInTheDocument();
    expect(screen.getByText("Scoped 1")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Search tools..."), { target: { value: "image" } });
    await waitFor(() => {
      expect(screen.queryByText("project_macro")).not.toBeInTheDocument();
    });
    expect(screen.queryByText("generate_image")).not.toBeInTheDocument();
    expect(screen.getByText("Visible 0")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Search tools..."), { target: { value: "bash" } });
    await waitFor(() => {
      expect(screen.queryByText("bash")).not.toBeInTheDocument();
    });
    expect(screen.getByText("Visible 0")).toBeInTheDocument();
  });

  it("keeps Forge scoped to non-project tools while project scopes show additions only", async () => {
    renderToolsTab();

    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    expect(screen.queryByText("read_file")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Fora" }));
    expect(await screen.findByText("read_file")).toBeInTheDocument();
    expect(screen.getByText("generate_image")).toBeInTheDocument();
    expect(screen.getByText("run_script")).toBeInTheDocument();
    expect(screen.queryByText("project_macro")).not.toBeInTheDocument();
    expect(screen.getByText("Visible 3")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Alpha" }));
    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    expect(screen.queryByText("read_file")).not.toBeInTheDocument();
    expect(screen.queryByText("generate_image")).not.toBeInTheDocument();
    expect(screen.queryByText("run_script")).not.toBeInTheDocument();
    expect(screen.getByText("Visible 1")).toBeInTheDocument();
  });

  it("shows create, edit, test, and delete controls for scoped dynamic tools", async () => {
    vi.spyOn(window, "prompt").mockReturnValue("{}");
    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderToolsTab();

    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Test" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Alpha" }));
    fireEvent.click(await screen.findByRole("button", { name: "New" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "project_new" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "New project tool." } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockedCreateTool).toHaveBeenCalled());
    expect(mockedCreateTool.mock.calls[0]?.[1]).toEqual({ projectId: "project-a" });

    fireEvent.click(await screen.findByRole("button", { name: "Test" }));
    await waitFor(() => expect(mockedTestTool).toHaveBeenCalledWith(
      "project_macro",
      { arguments: {} },
      { projectId: "project-a" },
    ));

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(mockedDeleteTool).toHaveBeenCalledWith(
      "project_macro",
      { projectId: "project-a" },
    ));
  });

  it("supports switching between Tree and Grid view modes", async () => {
    renderToolsTab();

    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    const gridBtn = screen.getByRole("button", { name: "Grid" });
    const treeBtn = screen.getByRole("button", { name: "Tree" });

    expect(treeBtn).toHaveAttribute("aria-pressed", "true");
    expect(gridBtn).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(gridBtn);
    expect(gridBtn).toHaveAttribute("aria-pressed", "true");
    expect(treeBtn).toHaveAttribute("aria-pressed", "false");

    expect(screen.getByText("project_macro")).toBeInTheDocument();

    fireEvent.click(treeBtn);
    expect(treeBtn).toHaveAttribute("aria-pressed", "true");
  });

  it("opens tool inspector modal, shows schema tabs, and runs tests", async () => {
    renderToolsTab();

    expect(await screen.findByText("project_macro")).toBeInTheDocument();
    fireEvent.click(screen.getByText("project_macro"));

    expect(await screen.findByRole("dialog", { name: "Tool overview" })).toBeInTheDocument();
    expect(screen.getByText("Overview & Schema")).toBeInTheDocument();
    expect(screen.getByText("Test Runner")).toBeInTheDocument();
    expect(screen.getByText("Raw Schema")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Test Runner"));
    expect(screen.getByRole("button", { name: "Run Test" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Run Test" }));
    await waitFor(() => expect(mockedTestTool).toHaveBeenCalled());

    fireEvent.click(screen.getByText("Raw Schema"));
    expect(screen.getByText(/properties/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog", { name: "Tool overview" })).not.toBeInTheDocument();
  });

  it("encodes drag payload with tool metadata and plain text tag", async () => {
    renderToolsTab();

    const toolElem = (await screen.findByText("project_macro")).closest("[draggable]") as HTMLElement;
    expect(toolElem).toBeInTheDocument();

    const setData = vi.fn();
    const dragEvent = {
      dataTransfer: {
        setData,
        effectAllowed: "none",
      },
    };

    fireEvent.dragStart(toolElem, dragEvent);
    expect(setData).toHaveBeenCalledWith(
      CONTEXT_FILE_DRAG_MIME,
      expect.any(String),
    );
    expect(setData).toHaveBeenCalledWith("text/plain", "#tool:project_macro");

    const payloadRaw = setData.mock.calls.find(([mime]) => mime === CONTEXT_FILE_DRAG_MIME)?.[1];
    expect(payloadRaw).toBeDefined();
    const decoded = decodeContextDragPayload(payloadRaw);
    expect(decoded).toMatchObject({
      fileId: "project_macro",
      fromSection: "tool",
      name: "project_macro",
      kind: "tool",
      token: "project_macro",
    });
  });

  it("opens context menu on right-click and attaches tool to query prompt", async () => {
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");
    renderToolsTab();

    const toolElem = (await screen.findByText("project_macro")).closest("[draggable]") as HTMLElement;
    expect(toolElem).toBeInTheDocument();

    fireEvent.contextMenu(toolElem, { clientX: 120, clientY: 240 });
    expect(await screen.findByRole("menu")).toBeInTheDocument();

    const attachBtn = screen.getByRole("menuitem", { name: "Attach #project_macro" });
    expect(attachBtn).toBeInTheDocument();

    fireEvent.click(attachBtn);
    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: QUERY_ATTACH_TOKEN_EVENT,
        detail: { token: "project_macro", kind: "tool", trigger: "#", label: "project_macro" },
      }),
    );
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("dispatches TOOLS_STATE_CHANGE_EVENT when toggling tool enabled state", async () => {
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");
    mockedUpdateTool.mockResolvedValueOnce({
      tool: tool({ id: "project_macro", name: "project_macro", enabled: false, project_id: "project-a" }),
    });

    renderToolsTab();
    expect(await screen.findByText("project_macro")).toBeInTheDocument();

    const toggleBtn = screen.getByRole("button", { name: "Disable project_macro" });
    fireEvent.click(toggleBtn);

    await waitFor(() => expect(mockedUpdateTool).toHaveBeenCalledWith(
      "project_macro",
      { enabled: false },
      { projectId: "project-a" },
    ));

    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: TOOLS_STATE_CHANGE_EVENT,
        detail: { toolId: "project_macro", enabled: false },
      }),
    );
  });
});
