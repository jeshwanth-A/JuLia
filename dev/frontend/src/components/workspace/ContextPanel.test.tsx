import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ContextPanel } from "./ContextPanel";
import { WorkspaceEventsProvider } from "./WorkspaceEventContexts";
import { WorkspaceStateProvider } from "./WorkspaceStateContext";

const getSettingsMock = vi.hoisted(() => vi.fn(async () => ({})));

vi.mock("./ProjectHubTab", () => ({
  ProjectHubTab: () => <div>Projects body</div>,
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => ({
    state: {
      connected: true,
      supportedModels: [],
      currentModel: "openai/gpt-5",
      currentAgent: "build",
      currentVariant: "medium",
      agents: [],
      models: [],
    },
    listAvailableProviders: vi.fn(async () => ({ all: [], connected: [] })),
    listProviderAuthMethods: vi.fn(async () => ({})),
    connectProviderApiKey: vi.fn(async () => {}),
    reconnectProvider: vi.fn(async () => {}),
    disconnectProvider: vi.fn(async () => {}),
  }),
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
    listProjects: vi.fn(async () => ({ projects: [] })),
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
  it("shows the three centered right-rail rows with flat actions", async () => {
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
    expect(screen.getByRole("tab", { name: "Programs" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Project Hub" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Tools" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Forge" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Views" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Store" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Settings" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "About" })).toBeInTheDocument();
    expect(screen.queryByText("Inspector")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Files" })).toBeNull();
    expect(screen.getByRole("button", { name: "Add File" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Draw Canvas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
  });

  it("renders project hub content when restored from workspace state", async () => {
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

    expect(await screen.findByText("Projects body")).toBeInTheDocument();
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
    expect(await screen.findByText("No tools found for this project.")).toBeInTheDocument();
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

    fireEvent.click(screen.getByRole("tab", { name: "Tools" }));

    await waitFor(() => {
      const persisted = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(persisted).toMatchObject({
        contextTab: "tools",
        resourceSubTab: "tools",
      });
    });

    fireEvent.click(screen.getByRole("tab", { name: "Forge" }));

    await waitFor(() => {
      const persisted = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(persisted).toMatchObject({
        contextTab: "settings",
        resourceSubTab: "agent",
      });
    });
  });

  it("wraps the agent tab in a scroll container", async () => {
    getSettingsMock.mockClear();
    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Forge" }));

    const runtimeHeading = await screen.findByRole("heading", { name: "Provider & Model Runtime" });
    expect(runtimeHeading.closest(".context-tab-scroll-wrap")).not.toBeNull();
  });

  it("keeps the views tab mounted after the first open", async () => {
    getSettingsMock.mockClear();
    render(
      <WorkspaceEventsProvider>
        <WorkspaceStateProvider>
          <ContextPanel />
        </WorkspaceStateProvider>
      </WorkspaceEventsProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Views" }));
    expect(await screen.findByRole("button", { name: "Save this view" })).toBeInTheDocument();

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalled();
    });
    const initialCallCount = getSettingsMock.mock.calls.length;

    fireEvent.click(screen.getByRole("tab", { name: "Files" }));
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Files" })).toHaveAttribute("aria-selected", "true");
    });

    fireEvent.click(screen.getByRole("tab", { name: "Views" }));
    expect(await screen.findByRole("button", { name: "Save this view" })).toBeInTheDocument();
    expect(getSettingsMock.mock.calls.length).toBe(initialCallCount);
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
