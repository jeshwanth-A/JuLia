import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const loadProjectMock = vi.hoisted(() => vi.fn(async () => ({})));
const saveProjectMock = vi.hoisted(() => vi.fn(async () => ({})));
const navigationMock = vi.hoisted(() => ({
  searchParams: new URLSearchParams(),
}));
const workspaceStateMock = vi.hoisted(() => ({
  state: {
    splitRatio: 0.5,
    chatOpen: true,
    contextOpen: true,
    sidebarOpen: true,
    sidebarWidth: 252,
    currentProjectId: null as string | null,
    isLoading: false,
    error: null,
    sessionsOverlayOpen: false,
    shellView: "workspace" as const,
  },
  setIsLoading: vi.fn(),
  setError: vi.fn(),
  setSplitRatio: vi.fn(),
  setChatOpen: vi.fn(),
  setContextOpen: vi.fn(),
  setResourceSubTab: vi.fn(),
  setSidebarOpen: vi.fn(),
  setSidebarTab: vi.fn(),
  setSidebarWidth: vi.fn(),
  setCurrentProjectId: vi.fn(),
  setMemoryOverlayOpen: vi.fn(),
  setSessionsOverlayOpen: vi.fn(),
  setSettingsOverlayOpen: vi.fn(),
  setStoreOverlayOpen: vi.fn(),
}));
const openCodeContextMock = vi.hoisted(() => ({
  state: {
    session: { id: "session-1" },
  },
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => navigationMock.searchParams,
}));

vi.mock("@/components/ErrorBoundary", () => ({
  ErrorBoundary: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/hooks/useGlobalShortcuts", () => ({
  useGlobalShortcuts: vi.fn(),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  OpenCodeProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/lib/api", () => ({
  loadProject: loadProjectMock,
  saveProject: saveProjectMock,
}));

vi.mock("./AgentChatPanel", () => ({
  AgentChatPanel: () => (
    <div>
      <span>Chat Panel Stub</span>
      <input aria-label="Chat sentinel" />
    </div>
  ),
}));

vi.mock("./ContextPanel", () => ({
  ContextPanel: () => <div>Context Panel Stub</div>,
}));

vi.mock("./Sidebar", () => ({
  Sidebar: () => <div>Workspace Sidebar Stub</div>,
}));

vi.mock("./SettingsOverlay", () => ({
  SettingsOverlay: () => null,
}));

vi.mock("./AboutOverlay", () => ({
  AboutOverlay: () => null,
}));

vi.mock("./StoreOverlay", () => ({
  StoreOverlay: () => null,
}));

vi.mock("./MemoryOverlay", () => ({
  MemoryOverlay: () => null,
}));

vi.mock("./SessionsOverlay", () => ({
  SessionsOverlay: () => null,
}));

vi.mock("./ViewsOverlay", () => ({
  ViewsOverlay: () => null,
}));

vi.mock("./WorkspaceModeSwitcher", () => ({
  WorkspaceModeSwitcher: () => <div>Chrome Tabs Stub</div>,
}));

vi.mock("./DifferencePanel", () => ({
  DifferencePanel: () => <div>Difference Panel Stub</div>,
}));

vi.mock("./MonitorPanel", () => ({
  MonitorPanel: () => <div>Monitor Panel Stub</div>,
}));

vi.mock("./WorkspaceEventContexts", () => ({
  WorkspaceEventsProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("./WorkspaceStateContext", () => ({
  DEFAULT_SIDEBAR_WIDTH: 252,
  DEFAULT_SPLIT_RATIO: 0.5,
  MIN_SIDEBAR_WIDTH: 200,
  MAX_SIDEBAR_WIDTH: 400,
  WorkspaceStateProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  useWorkspaceState: () => workspaceStateMock,
}));

import { WorkspaceShell } from "./WorkspaceShell";

function installMatchMedia(matches: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation(() => ({
      matches,
      media: "(test)",
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
      onchange: null,
    })),
  });
}

describe("WorkspaceShell", () => {
  beforeEach(() => {
    window.localStorage.clear();
    workspaceStateMock.state.splitRatio = 0.5;
    workspaceStateMock.state.chatOpen = true;
    workspaceStateMock.state.contextOpen = true;
    workspaceStateMock.state.sidebarOpen = true;
    workspaceStateMock.state.sidebarWidth = 252;
    workspaceStateMock.state.currentProjectId = null;
    workspaceStateMock.state.isLoading = false;
    workspaceStateMock.state.error = null;
    workspaceStateMock.state.sessionsOverlayOpen = false;
    workspaceStateMock.setIsLoading.mockReset();
    workspaceStateMock.setError.mockReset();
    workspaceStateMock.setSplitRatio.mockReset();
    workspaceStateMock.setChatOpen.mockReset();
    workspaceStateMock.setContextOpen.mockReset();
    workspaceStateMock.setResourceSubTab.mockReset();
    workspaceStateMock.setSidebarOpen.mockReset();
    workspaceStateMock.setSidebarTab.mockReset();
    workspaceStateMock.setSidebarWidth.mockReset();
    workspaceStateMock.setCurrentProjectId.mockReset();
    workspaceStateMock.setMemoryOverlayOpen.mockReset();
    workspaceStateMock.setSessionsOverlayOpen.mockReset();
    workspaceStateMock.setSettingsOverlayOpen.mockReset();
    workspaceStateMock.setStoreOverlayOpen.mockReset();
    navigationMock.searchParams = new URLSearchParams();
    openCodeContextMock.state.session = { id: "session-1" };
    loadProjectMock.mockClear();
    saveProjectMock.mockClear();
    installMatchMedia(false);
    globalThis.ResizeObserver = class {
      constructor(callback: ResizeObserverCallback) {
        void callback;
      }
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(
      () =>
        ({
          width: 1200,
          height: 800,
          top: 0,
          left: 0,
          right: 1200,
          bottom: 800,
          x: 0,
          y: 0,
          toJSON: () => ({}),
        }) as DOMRect,
    );
  });

  it("switches between workspace, chat, and context in compact mode", async () => {
    installMatchMedia(true);

    render(<WorkspaceShell />);

    expect(await screen.findByText("Chat Panel Stub")).toBeInTheDocument();
    expect(screen.getByText("Workspace")).toBeInTheDocument();
    expect(screen.getByText("Context")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Workspace" }));
    expect(await screen.findByText("Workspace Sidebar Stub")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Context" }));
    expect(await screen.findByText("Context Panel Stub")).toBeInTheDocument();
  });

  it("uses the sidebar width from workspace state", async () => {
    workspaceStateMock.state.sidebarWidth = 320;

    render(<WorkspaceShell />);

    await waitFor(() => {
      expect(screen.getByLabelText("Workspace navigation")).toHaveStyle({ width: "320px" });
    });
  });

  it("routes legacy items panel links to sessions", async () => {
    navigationMock.searchParams = new URLSearchParams("panel=work-items");

    render(<WorkspaceShell />);

    await waitFor(() => {
      expect(workspaceStateMock.setSidebarOpen).toHaveBeenCalledWith(true);
      expect(workspaceStateMock.setSidebarTab).toHaveBeenCalledWith("sessions");
    });
  });

  it("resets sidebar width from the resize handle", async () => {
    render(<WorkspaceShell />);

    fireEvent.doubleClick(screen.getByTitle("Drag to resize sidebar, double-click to reset"));
    expect(workspaceStateMock.setSidebarWidth).toHaveBeenCalledWith(252);
  });

  it("keeps the chat panel mounted when the active runtime session changes", async () => {
    const { rerender } = render(<WorkspaceShell />);

    const sentinel = await screen.findByLabelText("Chat sentinel");
    fireEvent.change(sentinel, { target: { value: "in-flight query" } });

    openCodeContextMock.state.session = { id: "session-2" };
    rerender(<WorkspaceShell />);

    expect(screen.getByLabelText("Chat sentinel")).toHaveValue("in-flight query");
  });

  it("clears a stale remembered project when loading it returns missing", async () => {
    workspaceStateMock.state.currentProjectId = "project-missing";
    loadProjectMock.mockRejectedValueOnce(new Error("Unknown project 'project-missing'"));

    render(<WorkspaceShell />);

    await waitFor(() => {
      expect(loadProjectMock).toHaveBeenCalledWith("project-missing");
      expect(workspaceStateMock.setCurrentProjectId).toHaveBeenCalledWith(null);
      expect(workspaceStateMock.setSidebarTab).toHaveBeenCalledWith("projects");
      expect(workspaceStateMock.setError).toHaveBeenCalledWith(null);
    });
  });
});
