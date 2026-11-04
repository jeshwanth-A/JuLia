import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listProjectsMock = vi.hoisted(() => vi.fn());
const deleteProjectMock = vi.hoisted(() => vi.fn(async () => ({ deleted: true })));
const archiveProjectMock = vi.hoisted(() => vi.fn(async () => ({ project: {} })));
const createProjectMock = vi.hoisted(() => vi.fn());
const duplicateProjectMock = vi.hoisted(() => vi.fn());
const updateProjectMock = vi.hoisted(() => vi.fn());
const getProjectMock = vi.hoisted(() => vi.fn(async () => ({ project: { state: {} } })));
const getProjectBudgetPolicyMock = vi.hoisted(() => vi.fn(async () => ({ spend_warning_cents: 0 })));
const getProjectProfileMock = vi.hoisted(() => vi.fn(async () => ({ project_conventions: {} })));
const getProjectSettingsMock = vi.hoisted(() => vi.fn(async (): Promise<{ package_activation: string[] }> => ({ package_activation: [] })));
const listPluginsMock = vi.hoisted(() => vi.fn(async (): Promise<{ plugins: Array<Record<string, unknown>> }> => ({ plugins: [] })));
const listToolsMock = vi.hoisted(() => vi.fn(async () => ({ tools: [] })));
const pickLocalDirectoryMock = vi.hoisted(() => vi.fn(async () => ({ directory: null as string | null })));
const updateProjectBudgetPolicyMock = vi.hoisted(() => vi.fn(async () => ({})));
const updateProjectProfileMock = vi.hoisted(() => vi.fn(async () => ({})));
const updateProjectSettingsMock = vi.hoisted(() => vi.fn(async () => ({})));
const createSessionMock = vi.hoisted(() => vi.fn());
const selectSessionMock = vi.hoisted(() => vi.fn());
const openCodeStateMock = vi.hoisted(() => ({
  session: null as { id: string; title?: string } | null,
  sessions: [] as Array<{ id: string; title?: string; updatedAt?: string }>,
}));
const setCurrentProjectIdMock = vi.hoisted(() => vi.fn());
const setSidebarTabMock = vi.hoisted(() => vi.fn());
const bindSessionToProjectMock = vi.hoisted(() => vi.fn());
const getLastSessionForProjectMock = vi.hoisted(() => vi.fn(() => null as string | null));
const getProjectForSessionMock = vi.hoisted(() => vi.fn(() => null as string | null));
const getSessionIdsForProjectMock = vi.hoisted(() => vi.fn(() => [] as string[]));
const removeProjectSessionBindingsMock = vi.hoisted(() => vi.fn());
const setLastSessionForProjectMock = vi.hoisted(() => vi.fn());
const toastErrorMock = vi.hoisted(() => vi.fn());
const toastSuccessMock = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => ({
    state: openCodeStateMock,
    createSession: createSessionMock,
    selectSession: selectSessionMock,
  }),
}));

vi.mock("@/lib/api", () => ({
  archiveProject: archiveProjectMock,
  createProject: createProjectMock,
  deleteProject: deleteProjectMock,
  duplicateProject: duplicateProjectMock,
  getProjectBudgetPolicy: getProjectBudgetPolicyMock,
  getProject: getProjectMock,
  getProjectProfile: getProjectProfileMock,
  getProjectSettings: getProjectSettingsMock,
  listFocuses: vi.fn(async () => ({ focuses: [] })),
  listPlugins: listPluginsMock,
  listProjects: listProjectsMock,
  listTools: listToolsMock,
  pickLocalDirectory: pickLocalDirectoryMock,
  previewTurnPayload: vi.fn(async () => ({ collaboration_policy: { ask_before_irreversible: true, inline_explanation_depth: "concise", tone: "friendly" }, merge_provenance: {} })),
  resetProjectProfile: vi.fn(async () => ({})),
  unassignSessionFromFocus: vi.fn(async () => ({})),
  updateProject: updateProjectMock,
  updateProjectBudgetPolicy: updateProjectBudgetPolicyMock,
  updateProjectProfile: updateProjectProfileMock,
  updateProjectSettings: updateProjectSettingsMock,
}));

vi.mock("@/lib/projectSessionBindings", () => ({
  PROJECT_SESSION_BINDINGS_EVENT: "project-session-bindings",
  bindSessionToProject: bindSessionToProjectMock,
  getLastSessionForProject: getLastSessionForProjectMock,
  getProjectForSession: getProjectForSessionMock,
  getSessionIdsForProject: getSessionIdsForProjectMock,
  removeProjectSessionBindings: removeProjectSessionBindingsMock,
  setLastSessionForProject: setLastSessionForProjectMock,
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: toastErrorMock,
    success: toastSuccessMock,
  },
}));

vi.mock("../WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: {
      currentProjectId: "project-1",
    },
    setCurrentProjectId: setCurrentProjectIdMock,
    setSidebarTab: setSidebarTabMock,
  }),
}));

import { ProjectsPanel } from "./ProjectsPanel";

describe("ProjectsPanel", () => {
  beforeEach(() => {
    listProjectsMock.mockReset();
    deleteProjectMock.mockClear();
    archiveProjectMock.mockClear();
    createProjectMock.mockClear();
    duplicateProjectMock.mockClear();
    updateProjectMock.mockClear();
    getProjectMock.mockClear();
    getProjectBudgetPolicyMock.mockClear();
    getProjectProfileMock.mockClear();
    getProjectSettingsMock.mockClear();
    listPluginsMock.mockClear();
    listToolsMock.mockClear();
    pickLocalDirectoryMock.mockReset();
    pickLocalDirectoryMock.mockResolvedValue({ directory: null });
    updateProjectBudgetPolicyMock.mockClear();
    updateProjectProfileMock.mockClear();
    updateProjectSettingsMock.mockClear();
    createSessionMock.mockClear();
    selectSessionMock.mockClear();
    openCodeStateMock.session = null;
    openCodeStateMock.sessions = [];
    setCurrentProjectIdMock.mockClear();
    setSidebarTabMock.mockClear();
    bindSessionToProjectMock.mockClear();
    getLastSessionForProjectMock.mockReset();
    getLastSessionForProjectMock.mockReturnValue(null);
    getProjectForSessionMock.mockReset();
    getProjectForSessionMock.mockReturnValue(null);
    getSessionIdsForProjectMock.mockReset();
    getSessionIdsForProjectMock.mockReturnValue([]);
    removeProjectSessionBindingsMock.mockClear();
    setLastSessionForProjectMock.mockClear();
    toastErrorMock.mockClear();
    toastSuccessMock.mockClear();
    window.localStorage.clear();
  });

  it("marks the current project row visibly", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "My Space",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "Other Space",
          parameters: {},
          state: {},
          created_at: "2026-04-21T10:00:00Z",
          updated_at: "2026-04-21T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    const trigger = await screen.findByRole("button", { name: "Project My Space" });
    expect(trigger).toBeInTheDocument();

    // Open dropdown
    fireEvent.click(trigger);

    const projectButtons = screen.getAllByRole("button", { name: "Project My Space" });
    const currentProjectButton = projectButtons.find((btn) => btn.classList.contains("sidebar-list-item-btn"))!;
    const currentProjectRow = currentProjectButton.closest(".sidebar-list-item") as HTMLElement;
    const otherProjectRow = screen.getByRole("button", { name: "Project Other Space" }).closest(".sidebar-list-item") as HTMLElement;

    expect(currentProjectButton).toHaveAttribute("aria-current", "true");
    expect(currentProjectRow).toHaveClass("sidebar-list-item--active");
    expect(within(currentProjectRow).getByText("Current")).toBeInTheDocument();
    expect(otherProjectRow).not.toHaveClass("sidebar-list-item--active");
    expect(within(otherProjectRow).queryByText("Current")).not.toBeInTheDocument();
  });

  it("moves a dragged session onto another project", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "My Space",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "Other Space",
          parameters: {},
          state: {},
          created_at: "2026-04-21T10:00:00Z",
          updated_at: "2026-04-21T10:00:00Z",
        },
      ],
    });
    getProjectForSessionMock.mockReturnValue("project-1");

    render(<ProjectsPanel />);

    // Open dropdown to see other project
    const trigger = await screen.findByRole("button", { name: "Project My Space" });
    fireEvent.click(trigger);

    const otherRow = (await screen.findByRole("button", { name: "Project Other Space" })).closest(".sidebar-list-item") as HTMLElement;

    const dataTransfer = {
      types: ["application/x-fora-session", "text/plain"],
      dropEffect: "none",
      effectAllowed: "move",
      getData: (type: string) => (type === "application/x-fora-session" || type === "text/plain"
        ? JSON.stringify({ sessionId: "session-9", title: "Alpha" })
        : ""),
      setData: vi.fn(),
    };

    fireEvent.dragOver(otherRow, { dataTransfer });
    fireEvent.drop(otherRow, { dataTransfer });

    await waitFor(() => {
      expect(bindSessionToProjectMock).toHaveBeenCalledWith("project-2", "session-9");
      expect(setLastSessionForProjectMock).toHaveBeenCalledWith("project-2", "session-9");
    });
    expect(toastSuccessMock).toHaveBeenCalled();
  });

  it("clears the active project when deleting the last remaining project", async () => {
    listProjectsMock
      .mockResolvedValueOnce({
        projects: [
          {
            id: "project-1",
            user_id: "user-1",
            name: "My Space",
            parameters: {},
            state: { workspace_role: "default_space" },
            created_at: "2026-04-22T10:00:00Z",
            updated_at: "2026-04-22T10:00:00Z",
          },
        ],
      })
      .mockResolvedValueOnce({ projects: [] });

    render(<ProjectsPanel />);

    const projectButton = await screen.findByRole("button", { name: "Project My Space" });
    fireEvent.contextMenu(projectButton);
    fireEvent.click(screen.getByRole("button", { name: "Delete project" }));

    expect(screen.getByRole("dialog", { name: "Delete this project?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete project" }));

    await waitFor(() => {
      expect(deleteProjectMock).toHaveBeenCalledWith("project-1");
      expect(setCurrentProjectIdMock).toHaveBeenCalledWith(null);
    });
  });

  it("clears a stale active project when no projects exist locally", async () => {
    window.localStorage.setItem("julia-active-project-id", "project-1");
    window.localStorage.setItem(
      "julia-workspace-state-v1",
      JSON.stringify({ currentProjectId: "project-1", sidebarTab: "projects" }),
    );
    listProjectsMock.mockResolvedValueOnce({ projects: [] });

    render(<ProjectsPanel />);

    await waitFor(() => {
      expect(setCurrentProjectIdMock).toHaveBeenCalledWith(null);
      expect(setSidebarTabMock).toHaveBeenCalledWith("projects");
    });
    expect(window.localStorage.getItem("julia-active-project-id")).toBeNull();
    expect(JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}")).not.toHaveProperty("currentProjectId");
  });

  it("opens project settings from the left projects list", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "My Space",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Open settings for My Space" }));

    expect(await screen.findByRole("dialog", { name: "Project settings" })).toBeInTheDocument();
    expect(getProjectProfileMock).toHaveBeenCalledWith("project-1", expect.any(AbortSignal));
    expect(screen.getByRole("button", { name: "Save settings" })).toBeInTheDocument();
    expect(screen.getByLabelText("Project color picker")).toHaveValue("#888888");
    expect(screen.getByRole("textbox", { name: "Project color hex value" })).toHaveAttribute("placeholder", "#888888");
    expect(screen.getByRole("button", { name: "Save project color" })).toHaveTextContent("Save color");
    expect(screen.queryByRole("textbox", { name: "#888888" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Project directory path" })).toHaveValue("");
    expect(screen.getByRole("button", { name: "Choose folder" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Detach project directory" })).toBeDisabled();

    fireEvent.keyDown(document, { key: "Escape" });

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Project settings" })).not.toBeInTheDocument();
    });
  });

  it("keeps project setup saves disabled until a setting changes", async () => {
    const project = {
      id: "project-1",
      user_id: "user-1",
      name: "My Space",
      parameters: {},
      state: { color: "#7E1B1B" },
      created_at: "2026-04-22T10:00:00Z",
      updated_at: "2026-04-22T10:00:00Z",
    };
    listProjectsMock.mockResolvedValueOnce({ projects: [project] });
    listPluginsMock.mockResolvedValueOnce({
      plugins: [
        {
          id: "memory",
          name: "Memory",
          version: "1.0.0",
          description: "Conversation memory and context retention",
          author: "Forge",
          type: "memory",
          installed: true,
          enabled: true,
          loaded: true,
        },
      ],
    });
    getProjectProfileMock.mockResolvedValueOnce({
      project_conventions: { description: "Keep replies short." },
    });
    getProjectSettingsMock.mockResolvedValueOnce({ package_activation: ["memory"] });
    getProjectBudgetPolicyMock.mockResolvedValueOnce({ spend_warning_cents: 5000 });
    updateProjectMock.mockResolvedValueOnce({ project });

    render(<ProjectsPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Open settings for My Space" }));

    const saveSettings = await screen.findByRole("button", { name: "Save settings" });
    const saveColor = screen.getByRole("button", { name: "Save project color" });
    const saveProjectSetup = screen.getByRole("button", { name: "Save project setup" });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Memory Conversation memory and context retention/ })).toBeInTheDocument();
      expect(saveSettings).toBeDisabled();
      expect(saveColor).toBeDisabled();
      expect(saveProjectSetup).toBeDisabled();
    });

    const autoUpdate = screen.getByRole("checkbox", {
      name: "Allow Forge to update project instructions and goals",
    });
    expect(autoUpdate).toBeChecked();
    fireEvent.click(autoUpdate);
    expect(autoUpdate).not.toBeChecked();
    expect(saveSettings).toBeEnabled();
    expect(saveProjectSetup).toBeEnabled();

    fireEvent.click(saveSettings);

    await waitFor(() => {
      expect(updateProjectMock).toHaveBeenCalledWith("project-1", {
        state: expect.objectContaining({ auto_update_instructions: false }),
        workspace_path: "",
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "Instructions for Forge" }), {
      target: { value: "Keep replies short. Prefer focused tests." },
    });

    expect(saveSettings).toBeEnabled();
    expect(saveProjectSetup).toBeEnabled();
    expect(saveColor).toBeDisabled();

    fireEvent.change(screen.getByRole("textbox", { name: "Project color hex value" }), {
      target: { value: "#123456" },
    });

    expect(saveColor).toBeEnabled();
  });

  it("picks a project directory from the local Dev website", async () => {
    const project = {
      id: "project-1",
      user_id: "user-1",
      name: "My Space",
      parameters: {},
      state: {},
      created_at: "2026-04-22T10:00:00Z",
      updated_at: "2026-04-22T10:00:00Z",
    };
    listProjectsMock.mockResolvedValueOnce({ projects: [project] });
    pickLocalDirectoryMock.mockResolvedValueOnce({ directory: "/tmp/my-project" });

    render(<ProjectsPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Open settings for My Space" }));
    fireEvent.click(await screen.findByRole("button", { name: "Choose folder" }));

    await waitFor(() => {
      expect(pickLocalDirectoryMock).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("textbox", { name: "Project directory path" })).toHaveValue("/tmp/my-project");
    });
  });

  it("deduplicates repeated package cards in project settings", async () => {
    const project = {
      id: "project-1",
      user_id: "user-1",
      name: "My Space",
      parameters: {},
      state: {},
      created_at: "2026-04-22T10:00:00Z",
      updated_at: "2026-04-22T10:00:00Z",
    };
    listProjectsMock.mockResolvedValueOnce({ projects: [project] });
    listPluginsMock.mockResolvedValueOnce({
      plugins: [
        {
          id: "phase-3-a",
          name: "Phase 3 Package",
          version: "0.1.0",
          description: "Private draft listing",
          author: "Forge",
          type: "tool",
          installed: true,
          enabled: false,
          loaded: false,
        },
        {
          id: "phase-3-b",
          name: "Phase 3 Package",
          version: "0.1.0",
          description: "Private draft listing",
          author: "Forge",
          type: "tool",
          installed: true,
          enabled: false,
          loaded: false,
        },
        {
          id: "memory",
          name: "Memory",
          version: "1.0.0",
          description: "Conversation memory and context retention",
          author: "Forge",
          type: "memory",
          installed: true,
          enabled: false,
          loaded: false,
        },
      ],
    });
    getProjectSettingsMock.mockResolvedValueOnce({ package_activation: ["phase-3-a", "phase-3-a", "memory"] });
    updateProjectMock.mockResolvedValueOnce({ project });

    render(<ProjectsPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Open settings for My Space" }));

    await waitFor(() => {
      expect(screen.getAllByText("Phase 3 Package")).toHaveLength(1);
    });
    expect(screen.getByText("Memory")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

    await waitFor(() => {
      expect(updateProjectSettingsMock).toHaveBeenCalledWith("project-1", {
        package_activation: ["phase-3-a", "memory"],
      });
    });
  });

  it("names a project before creating and selecting it", async () => {
    listProjectsMock.mockResolvedValueOnce({ projects: [] });
    createProjectMock.mockResolvedValueOnce({
      project: {
        id: "project-new",
        user_id: "user-1",
        name: "Launch Site",
        parameters: {},
        state: {},
        created_at: "2026-04-22T10:00:00Z",
        updated_at: "2026-04-22T10:00:00Z",
      },
    });

    render(<ProjectsPanel />);

    const trigger = await screen.findByRole("button", { name: "Project Select Project" });
    fireEvent.click(trigger);

    fireEvent.click(await screen.findByRole("button", { name: "Create Project" }));
    const input = screen.getByRole("textbox", { name: "Project name" });
    fireEvent.change(input, { target: { value: "Launch Site" } });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => {
      expect(createProjectMock).toHaveBeenCalledWith({ name: "Launch Site" });
      expect(setCurrentProjectIdMock).toHaveBeenCalledWith("project-new");
    });
  });

  it("does not create or bind a session when opening an empty project", async () => {
    openCodeStateMock.session = { id: "session-active", title: "Active session" };
    openCodeStateMock.sessions = [
      { id: "session-active", title: "Active session", updatedAt: "2026-04-22T10:00:00Z" },
    ];
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-empty",
          user_id: "user-1",
          name: "Empty Project",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
      ],
    });
    getSessionIdsForProjectMock.mockReturnValue([]);

    render(<ProjectsPanel />);

    const trigger = await screen.findByRole("button", { name: "Project Select Project" });
    fireEvent.click(trigger);

    fireEvent.click(await screen.findByRole("button", { name: "Project Empty Project" }));

    await waitFor(() => {
      expect(setCurrentProjectIdMock).toHaveBeenCalledWith("project-empty");
      expect(setSidebarTabMock).toHaveBeenCalledWith("sessions");
    });
    expect(createSessionMock).not.toHaveBeenCalled();
    expect(selectSessionMock).not.toHaveBeenCalled();
    expect(bindSessionToProjectMock).not.toHaveBeenCalled();
    expect(setLastSessionForProjectMock).not.toHaveBeenCalled();
  });

  it("renders the project dropdown bar and opens dropdown on click showing projects and lock status", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "Global Testing",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "JuLia",
          parameters: {},
          state: { creator_home: true },
          created_at: "2026-04-21T10:00:00Z",
          updated_at: "2026-04-21T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    expect(screen.getByText("Project")).toBeInTheDocument();
    const trigger = await screen.findByRole("button", { name: "Project Global Testing" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    // Click to open dropdown
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Project JuLia" })).toBeInTheDocument();
    expect(screen.getByLabelText("Locked")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Project" })).toBeInTheDocument();
  });

  it("opens context menu on right click with Settings, Duplicate, Archive, and Delete options", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "Global Testing",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    const projectTrigger = await screen.findByRole("button", { name: "Project Global Testing" });
    fireEvent.contextMenu(projectTrigger);

    expect(screen.getByRole("button", { name: "Settings" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Duplicate" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete project" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Archive project" })).toBeInTheDocument();

    // Clicking Settings from context menu opens the settings overlay
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(await screen.findByRole("dialog", { name: "Project settings" })).toBeInTheDocument();
  });

  it("supports multi-select, select-all excluding locked projects, and bulk delete", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "Project One",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "Project Two",
          parameters: {},
          state: {},
          created_at: "2026-04-21T10:00:00Z",
          updated_at: "2026-04-21T10:00:00Z",
        },
        {
          id: "project-locked-julia",
          user_id: "user-1",
          name: "JuLia",
          parameters: {},
          state: {},
          locked: true,
          created_at: "2026-04-20T10:00:00Z",
          updated_at: "2026-04-20T10:00:00Z",
        },
        {
          id: "project-locked-creator",
          user_id: "user-1",
          name: "creator",
          parameters: {},
          state: { creator_home: true },
          locked: true,
          created_at: "2026-04-19T10:00:00Z",
          updated_at: "2026-04-19T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    // Trigger select mode via the header button
    const selectBtn = await screen.findByRole("button", { name: "Select projects" });
    fireEvent.click(selectBtn);

    // Dropdown should now be open with bulk bar
    expect(screen.getByRole("button", { name: "Select all" })).toBeInTheDocument();
    const deleteBulkBtn = screen.getByRole("button", { name: "Delete" });
    expect(deleteBulkBtn).toBeDisabled();

    // Locked projects should not have select checkboxes
    expect(screen.getAllByRole("button", { name: "Select" })).toHaveLength(2); // Only Project One and Project Two
    expect(screen.getAllByLabelText("Locked project cannot be selected")).toHaveLength(2);

    // Click "Select all"
    fireEvent.click(screen.getByRole("button", { name: "Select all" }));

    // Both selectable projects should now be selected
    expect(screen.getByRole("button", { name: "Deselect all" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete (2)" })).toBeEnabled();

    // Clicking a locked project in select mode should not select it or change delete count
    const lockedRow = screen.getByRole("button", { name: "Project JuLia" });
    fireEvent.click(lockedRow);
    expect(screen.getByRole("button", { name: "Delete (2)" })).toBeInTheDocument();

    // Click "Delete (2)"
    fireEvent.click(screen.getByRole("button", { name: "Delete (2)" }));

    // Confirm dialog should open
    expect(screen.getByRole("dialog", { name: "Delete 2 projects?" })).toBeInTheDocument();
    expect(screen.getByText(/permanently deletes 2 selected projects/i)).toBeInTheDocument();

    // Confirm delete
    fireEvent.click(screen.getByRole("button", { name: "Delete 2 projects" }));

    await waitFor(() => {
      expect(deleteProjectMock).toHaveBeenCalledWith("project-1");
      expect(deleteProjectMock).toHaveBeenCalledWith("project-2");
      expect(deleteProjectMock).not.toHaveBeenCalledWith("project-locked-julia");
      expect(deleteProjectMock).not.toHaveBeenCalledWith("project-locked-creator");
    });
  });

  it("toggles individual project selection and cancels selection", async () => {
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        {
          id: "project-1",
          user_id: "user-1",
          name: "Alpha",
          parameters: {},
          state: {},
          created_at: "2026-04-22T10:00:00Z",
          updated_at: "2026-04-22T10:00:00Z",
        },
        {
          id: "project-2",
          user_id: "user-1",
          name: "Beta",
          parameters: {},
          state: {},
          created_at: "2026-04-21T10:00:00Z",
          updated_at: "2026-04-21T10:00:00Z",
        },
      ],
    });

    render(<ProjectsPanel />);

    const selectBtn = await screen.findByRole("button", { name: "Select projects" });
    fireEvent.click(selectBtn);

    // Click project row for Alpha to select it
    const dropdownList = document.querySelector(".sidebar-project-dropdown-list") as HTMLElement;
    const alphaBtn = within(dropdownList).getByRole("button", { name: "Project Alpha" });
    fireEvent.click(alphaBtn);

    expect(screen.getByRole("button", { name: "Delete (1)" })).toBeEnabled();

    // Click Alpha checkbox to deselect
    const deselectBtn = screen.getByRole("button", { name: "Deselect" });
    fireEvent.click(deselectBtn);

    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();

    // Cancel selection mode
    fireEvent.click(screen.getByRole("button", { name: "Cancel selection" }));
    expect(screen.queryByRole("button", { name: "Select all" })).not.toBeInTheDocument();
  });
});
