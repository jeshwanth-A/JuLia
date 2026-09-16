import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ContextPanel } from "./ContextPanel";
import { WorkspaceEventsProvider } from "./WorkspaceEventContexts";
import { WorkspaceStateProvider } from "./WorkspaceStateContext";

const getSettingsMock = vi.hoisted(() => vi.fn(async () => ({})));
const listProjectsMock = vi.hoisted(() =>
  vi.fn(async () => ({ projects: [{ id: "project-1", name: "Project 1" }] })),
);
const mockOpenCodeContextValue = vi.hoisted(() => ({
  state: {
    connected: true,
    supportedModels: [],
    currentModel: "openai/gpt-5",
    currentAgent: "build",
    currentVariant: "medium",
    agents: [],
    models: [],
  },
  refreshRuntimeConnection: vi.fn(async () => true),
  listAvailableProviders: vi.fn(async () => ({ all: [], connected: [] })),
  listProviderAuthMethods: vi.fn(async () => ({})),
  connectProviderApiKey: vi.fn(async () => {}),
  reconnectProvider: vi.fn(async () => {}),
  authorizeProviderOAuth: vi.fn(async () => ({ instructions: "", url: "", method: "code" })),
  completeProviderOAuth: vi.fn(async () => {}),
  disconnectProvider: vi.fn(async () => {}),
  deleteProviderCredentials: vi.fn(async () => {}),
}));

vi.mock("./ProjectHubTab", () => ({
  ProjectHubTab: () => <div>Projects body</div>,
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => mockOpenCodeContextValue,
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

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getSettings: getSettingsMock,
    getSettingsSchema: vi.fn(async () => ({ schema: [] })),
    listProjects: listProjectsMock,
    listTools: vi.fn(async () => ({ tools: [] })),
    updateSettings: vi.fn(async () => ({})),
    updateTool: vi.fn(async () => ({})),
  };
});

vi.mock("@/hooks/useRuntimeFiles", () => ({
  useRuntimeFiles: () => ({
    files: [],
    loading: false,
    error: null,
    refreshFiles: vi.fn(),
    createFile: vi.fn(),
    toggleFavorite: vi.fn(),
    removeFile: vi.fn(),
  }),
}));

vi.mock("./FilesPanel", () => ({
  FilesPanel: () => (
    <div>
      <button type="button">Add File</button>
      <button type="button">Draw Canvas</button>
      <button type="button">Refresh</button>
    </div>
  ),
}));

vi.mock("./WorkspaceEventContexts", async () => {
  const actual = await vi.importActual<typeof import("./WorkspaceEventContexts")>("./WorkspaceEventContexts");
  return {
    ...actual,
    useWorkspaceContext: () => ({ submitQuery: vi.fn(), requestAttachOpen: vi.fn(), registerSubmitHandler: vi.fn(), registerAttachHandler: vi.fn() }),
    useAgentContext: () => ({ requestDrawOpen: vi.fn(), registerDrawHandler: vi.fn() }),
  };
});

describe("ContextPanel", () => {
  beforeEach(() => {
    listProjectsMock.mockResolvedValue({ projects: [{ id: "project-1", name: "Project 1" }] });
    window.localStorage.clear();
  });

  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows the two-row right-rail launcher with settings utility only", async () => {
    getSettingsMock.mockClear();
    window.localStorage.setItem("julia-workspace-state-v1", JSON.stringify({
      splitRatio: 0.5,
      chatOpen: true,
      contextOpen: true,
      sidebarOpen: true,
      sidebarWidth: 252,
        sidebarTab: "projects",
      currentProjectId: "project-1",
      contextTab: "files",
      resourceSubTab: "files",
    }));
    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    expect(screen.getByRole("tab", { name: "Files" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Run" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Models" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Tools" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Agent" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Focus" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Views" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Store" })).toBeNull();
    expect(screen.getByRole("button", { name: "Settings" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "About" })).toBeNull();
    expect(screen.queryByText("Inspector")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Files" })).toBeNull();
    expect(screen.getByRole("button", { name: "Add File" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Draw Canvas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
  });

  it("keeps store removed in desktop runtime view", async () => {
    window.localStorage.setItem("forge.runtimeMode", "desktop");

    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    expect(screen.queryByRole("button", { name: "Store" })).toBeNull();
    expect(screen.getByRole("button", { name: "Settings" })).toBeInTheDocument();
  });

  it("maps restored project hub state to the Models tab", async () => {
    getSettingsMock.mockClear();
    window.localStorage.setItem("julia-workspace-state-v1", JSON.stringify({
      splitRatio: 0.5,
      chatOpen: true,
      contextOpen: true,
      sidebarOpen: true,
      sidebarWidth: 252,
      sidebarTab: "projects",
      currentProjectId: null,
      contextTab: "files",
      resourceSubTab: "project-hub",
    }));

    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    expect(await screen.findByRole("heading", { name: "Provider & Model Runtime" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Models" })).toHaveAttribute("aria-selected", "true");
  });

  it("switches tabs into the tools surface", async () => {
    getSettingsMock.mockClear();
    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Tools" }));
    expect(await screen.findByText("No project tools in All Projects.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Hide" })).not.toBeInTheDocument();
  });

  it("keeps the legacy context tab in sync with split resource tabs", async () => {
    getSettingsMock.mockClear();
    window.localStorage.setItem("julia-workspace-state-v1", JSON.stringify({
      splitRatio: 0.5,
      chatOpen: true,
      contextOpen: true,
      sidebarOpen: true,
      sidebarWidth: 252,
      sidebarTab: "projects",
      currentProjectId: "project-1",
      contextTab: "files",
      resourceSubTab: "files",
    }));

    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    await waitFor(() => {
      const persisted = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(persisted).toMatchObject({
        currentProjectId: "project-1",
        resourceSubTab: "files",
      });
    });

    fireEvent.click(screen.getByRole("tab", { name: "Tools" }));

    await waitFor(() => {
      const persisted = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(persisted).toMatchObject({
        contextTab: "tools",
        resourceSubTab: "tools",
      });
    });

    fireEvent.click(screen.getByRole("tab", { name: "Models" }));

    await waitFor(() => {
      const persisted = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(persisted).toMatchObject({
        contextTab: "settings",
        resourceSubTab: "models",
      });
    });
  });

  it("wraps the Models tab in a scroll container and keeps provider runtime out of Forge", async () => {
    getSettingsMock.mockClear();
    listProjectsMock.mockClear();
    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    await waitFor(() => {
      expect(listProjectsMock).toHaveBeenCalled();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Models" }));

    const runtimeHeading = await screen.findByRole("heading", { name: "Provider & Model Runtime" });
    expect(runtimeHeading.closest(".context-tab-scroll-wrap")).not.toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "Agent" }));
    await screen.findByRole("heading", { name: "Action Policy" });
    expect(screen.queryByRole("heading", { name: "Provider & Model Runtime" })).not.toBeInTheDocument();
  });

  it("falls back to files when legacy workspace state points at the removed views tab", async () => {
    getSettingsMock.mockClear();
    window.localStorage.setItem("julia-workspace-state-v1", JSON.stringify({
      splitRatio: 0.5,
      chatOpen: true,
      contextOpen: true,
      sidebarOpen: true,
      sidebarWidth: 252,
      sidebarTab: "projects",
      currentProjectId: "project-1",
      contextTab: "views",
      resourceSubTab: "views",
    }));

    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Files" })).toHaveAttribute("aria-selected", "true");
    });
    expect(screen.getByRole("button", { name: "Add File" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Views" })).toBeNull();
  });

  it("renders a collapse control when the panel can close", async () => {
    const onCollapse = vi.fn();

    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel onCollapse={onCollapse} />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Collapse context panel" }));
    expect(onCollapse).toHaveBeenCalledTimes(1);
  });
});
