import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FocusListResponse } from "@/lib/api";

const selectSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const createSessionMock = vi.hoisted(() => vi.fn(async () => ({ id: "session-new", title: "New session" })));
const deleteSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const updateSessionTitleMock = vi.hoisted(() => vi.fn(async () => {}));
const refreshSessionsMock = vi.hoisted(() => vi.fn(async () => []));
const listFocusesMock = vi.hoisted(() => vi.fn(async (): Promise<FocusListResponse> => ({ focuses: [] })));
const createFocusMock = vi.hoisted(() => vi.fn());
const assignSessionToFocusMock = vi.hoisted(() => vi.fn());
const unassignSessionFromFocusMock = vi.hoisted(() => vi.fn());
const updateFocusMock = vi.hoisted(() => vi.fn());
const deleteFocusMock = vi.hoisted(() => vi.fn());
const setFocusAutoUpdateMock = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
}));
const openCodeContextMock = vi.hoisted(() => ({
  state: {
    session: { id: "session-1", title: "Alpha" },
    sessions: [
      { id: "session-1", title: "Alpha", updatedAt: "2026-03-07T03:18:52.625Z" },
      { id: "session-2", title: "Beta", updatedAt: "2026-03-06T03:18:52.625Z" },
    ],
  },
  selectSession: selectSessionMock,
  createSession: createSessionMock,
  deleteSession: deleteSessionMock,
  updateSessionTitle: updateSessionTitleMock,
  refreshSessions: refreshSessionsMock,
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("../WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: workspaceStateMock,
  }),
}));

vi.mock("@/lib/api", () => ({
  listFocuses: listFocusesMock,
  createFocus: createFocusMock,
  assignSessionToFocus: assignSessionToFocusMock,
  unassignSessionFromFocus: unassignSessionFromFocusMock,
  updateFocus: updateFocusMock,
  deleteFocus: deleteFocusMock,
  setFocusAutoUpdate: setFocusAutoUpdateMock,
}));

import { bindSessionToProject, getProjectForSession, getSessionIdsForProject } from "@/lib/projectSessionBindings";
import { SessionsPanel } from "./SessionsPanel";

describe("SessionsPanel", () => {
  beforeEach(() => {
    selectSessionMock.mockClear();
    createSessionMock.mockClear();
    deleteSessionMock.mockClear();
    updateSessionTitleMock.mockClear();
    refreshSessionsMock.mockClear();
    listFocusesMock.mockReset();
    listFocusesMock.mockResolvedValue({ focuses: [] });
    createFocusMock.mockReset();
    assignSessionToFocusMock.mockReset();
    unassignSessionFromFocusMock.mockReset();
    updateFocusMock.mockReset();
    deleteFocusMock.mockReset();
    setFocusAutoUpdateMock.mockReset();
    openCodeContextMock.state.session = { id: "session-1", title: "Alpha" };
    openCodeContextMock.state.sessions = [
      { id: "session-1", title: "Alpha", updatedAt: "2026-03-07T03:18:52.625Z" },
      { id: "session-2", title: "Beta", updatedAt: "2026-03-06T03:18:52.625Z" },
    ];
    workspaceStateMock.currentProjectId = null;
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("sorts by real update timestamps despite saved order or pins, and reorders on updates", async () => {
    workspaceStateMock.currentProjectId = "project-1";
    bindSessionToProject("project-1", "session-1");
    bindSessionToProject("project-1", "session-2");
    window.localStorage.setItem("julia.sidebar.sessionOrder.v1", JSON.stringify({ "project-1": ["session-1", "session-2"] }));
    window.localStorage.setItem("julia.sidebar.pinnedSessions", JSON.stringify(["session-1"]));
    openCodeContextMock.state.sessions = [
      { id: "session-1", title: "Alpha", updatedAt: "", ...{ time: { created: 1000, updated: 2000 } } },
      { id: "session-2", title: "Beta", updatedAt: "", ...{ time: { created: 500, updated: 3000 } } },
    ];
    const { rerender } = render(<SessionsPanel />);
    const titles = () => screen.getAllByRole("button", { name: /^Session / }).map((row) => row.getAttribute("aria-label"));
    await waitFor(() => expect(titles()).toEqual(["Session Beta", "Session Alpha"]));
    openCodeContextMock.state.sessions = openCodeContextMock.state.sessions.map((session) =>
      session.id === "session-1" ? { ...session, time: { created: 1000, updated: 4000 } } : session,
    );
    rerender(<SessionsPanel />);
    expect(titles()).toEqual(["Session Alpha", "Session Beta"]);
  });

  it("marks the current session row visibly", async () => {
    render(<SessionsPanel />);

    const currentSessionButton = screen.getByLabelText("Session Alpha");
    const currentSessionRow = currentSessionButton.closest(".sidebar-list-item") as HTMLElement;
    const otherSessionRow = screen.getByLabelText("Session Beta").closest(".sidebar-list-item") as HTMLElement;

    expect(currentSessionButton).toHaveAttribute("aria-current", "true");
    expect(currentSessionRow).toHaveClass("sidebar-list-item--active");
    expect(within(currentSessionRow).getByText("Current")).toBeInTheDocument();
    expect(otherSessionRow).not.toHaveClass("sidebar-list-item--active");
    expect(within(otherSessionRow).queryByText("Current")).not.toBeInTheDocument();
  });

  it("shows a loading line, not the empty-project call to action, while sessions load", async () => {
    workspaceStateMock.currentProjectId = "project-loading";
    const state = openCodeContextMock.state as Record<string, unknown>;
    state.connected = false;
    try {
      render(<SessionsPanel />);
      expect(await screen.findByText("Loading sessions…")).toBeInTheDocument();
      expect(screen.queryByText("No sessions for this project yet")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Start project session" })).not.toBeInTheDocument();
    } finally {
      delete state.connected;
    }
  });

  it("keeps the empty-project call to action when loading failed", async () => {
    workspaceStateMock.currentProjectId = "project-loading";
    const state = openCodeContextMock.state as Record<string, unknown>;
    state.connected = false;
    state.error = "Engine offline";
    try {
      render(<SessionsPanel />);
      expect(await screen.findByText("No sessions for this project yet")).toBeInTheDocument();
    } finally {
      delete state.connected;
      delete state.error;
    }
  });

  it("does not bind the active unbound runtime session to an empty project on mount", async () => {
    workspaceStateMock.currentProjectId = "project-empty";

    render(<SessionsPanel />);

    expect(await screen.findByText("No sessions for this project yet")).toBeInTheDocument();
    expect(screen.getByText("Start one when you want a fresh transcript tied to this project.")).toBeInTheDocument();
    expect(getProjectForSession("session-1")).toBeNull();
    expect(getSessionIdsForProject("project-empty")).toEqual([]);
    expect(screen.queryByLabelText("Session Alpha")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Start project session" }));

    await waitFor(() => {
      expect(createSessionMock).toHaveBeenCalledTimes(1);
    });
    expect(getProjectForSession("session-new")).toBe("project-empty");
    expect(getSessionIdsForProject("project-empty")).toEqual(["session-new"]);
  });

  it("lets users clear an empty session search", async () => {
    render(<SessionsPanel />);

    fireEvent.change(screen.getByPlaceholderText("Search sessions…"), { target: { value: "missing" } });

    expect(await screen.findByText("No matching sessions")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));

    expect(screen.getByLabelText("Session Alpha")).toBeInTheDocument();
  });

  it("selects the full title when renaming from the session list", async () => {
    render(<SessionsPanel />);

    fireEvent.doubleClick(screen.getByLabelText("Session Alpha"));

    const input = await screen.findByDisplayValue("Alpha");
    await waitFor(() => {
      expect(document.activeElement).toBe(input);
      expect((input as HTMLInputElement).selectionStart).toBe(0);
      expect((input as HTMLInputElement).selectionEnd).toBe("Alpha".length);
    });

    fireEvent.change(input, { target: { value: "Renamed Alpha" } });
    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(updateSessionTitleMock).toHaveBeenCalledWith("session-1", "Renamed Alpha");
    });
  });

  it("shows pin and delete actions in the context menu", async () => {
    render(<SessionsPanel />);

    fireEvent.contextMenu(screen.getByLabelText("Session Beta"));
    fireEvent.click(screen.getByRole("button", { name: "Pin session" }));

    fireEvent.contextMenu(screen.getByLabelText("Session Beta"));
    expect(screen.getByRole("button", { name: "Unpin session" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete session" }));
    expect(screen.getByRole("dialog", { name: "Delete this session?" })).toBeInTheDocument();
    expect(screen.getByText('This permanently deletes "Beta" and cannot be undone.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete session" }));

    await waitFor(() => {
      expect(deleteSessionMock).toHaveBeenCalledWith("session-2");
    });
  });

  it("uses an overlay dialog for bulk session deletion", async () => {
    openCodeContextMock.state.sessions = [
      { id: "session-1", title: "Alpha", updatedAt: "2026-03-07T03:18:52.625Z" },
      { id: "session-2", title: "Beta", updatedAt: "2026-03-06T03:18:52.625Z" },
      { id: "session-3", title: "Gamma", updatedAt: "2026-03-05T03:18:52.625Z" },
    ];

    render(<SessionsPanel />);

    fireEvent.click(screen.getByRole("button", { name: "Select sessions" }));
    const sessionButtons = screen.getAllByRole("button", { name: "Select" });
    fireEvent.click(sessionButtons[0]);
    fireEvent.click(sessionButtons[1]);
    fireEvent.click(screen.getByText("Delete (2)"));

    expect(screen.getByRole("dialog", { name: "Delete 2 sessions?" })).toBeInTheDocument();
    expect(screen.getByText("This permanently deletes 2 selected sessions and cannot be undone.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete 2 sessions" }));

    await waitFor(() => {
      expect(deleteSessionMock).toHaveBeenCalledWith("session-1");
      expect(deleteSessionMock).toHaveBeenCalledWith("session-2");
    });
  });

  it("clears selected project sessions and pending delete dialogs on project switch", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    bindSessionToProject("project-a", "session-1");
    bindSessionToProject("project-b", "session-2");

    const { rerender } = render(<SessionsPanel />);

    expect(screen.getByLabelText("Session Alpha")).toBeInTheDocument();
    expect(screen.queryByLabelText("Session Beta")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Select sessions" }));
    fireEvent.click(screen.getByRole("button", { name: "Select" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete (1)" }));

    expect(screen.getByRole("dialog", { name: "Delete this session?" })).toBeInTheDocument();

    workspaceStateMock.currentProjectId = "project-b";
    rerender(<SessionsPanel />);

    expect(screen.queryByRole("dialog", { name: "Delete this session?" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete (1)" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Session Alpha")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Session Beta")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Select sessions" }));
    fireEvent.click(screen.getByRole("button", { name: "Select" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete (1)" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete session" }));

    await waitFor(() => {
      expect(deleteSessionMock).toHaveBeenCalledWith("session-2");
    });
    expect(deleteSessionMock).not.toHaveBeenCalledWith("session-1");
  });

  it("refreshes sessions from the header action", async () => {
    render(<SessionsPanel />);

    fireEvent.click(screen.getByRole("button", { name: "Refresh sessions" }));

    await waitFor(() => {
      expect(refreshSessionsMock).toHaveBeenCalledTimes(1);
    });
  });

  it("groups project sessions under focus headings", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    bindSessionToProject("project-a", "session-1");
    bindSessionToProject("project-a", "session-2");
    listFocusesMock.mockResolvedValue({
      focuses: [
        {
          id: "focus-auth",
          project_id: "project-a",
          owner_user_id: "local-owner",
          name: "Auth work",
          instructions: "Stay on login.",
          auto_update_instructions: true,
          is_active: false,
          session_ids: ["session-1"],
          metadata: {},
          created_at: "2026-08-16T00:00:00+00:00",
          updated_at: "2026-08-16T00:00:00+00:00",
        },
      ],
    });

    render(<SessionsPanel />);

    expect(await screen.findByText("Auth work")).toBeInTheDocument();
    expect(screen.getByText("Ungrouped")).toBeInTheDocument();
    expect(screen.getByLabelText("Session Alpha")).toBeInTheDocument();
    expect(screen.getByLabelText("Session Beta")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New focus" })).toBeInTheDocument();
    expect(screen.queryByText("Activate")).not.toBeInTheDocument();
  });

  it("creates a new session under a focus heading", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    bindSessionToProject("project-a", "session-1");
    listFocusesMock.mockResolvedValue({
      focuses: [
        {
          id: "focus-auth",
          project_id: "project-a",
          owner_user_id: "local-owner",
          name: "Auth work",
          instructions: "",
          auto_update_instructions: true,
          is_active: false,
          session_ids: ["session-1"],
          metadata: {},
          created_at: "2026-08-16T00:00:00+00:00",
          updated_at: "2026-08-16T00:00:00+00:00",
        },
      ],
    });
    assignSessionToFocusMock.mockResolvedValue({
      session_id: "session-new",
      project_id: "project-a",
      focus_id: "focus-auth",
      focus: {
        id: "focus-auth",
        project_id: "project-a",
        owner_user_id: "local-owner",
        name: "Auth work",
        instructions: "",
        auto_update_instructions: true,
        is_active: false,
        session_ids: ["session-1", "session-new"],
        metadata: {},
        created_at: "2026-08-16T00:00:00+00:00",
        updated_at: "2026-08-16T00:00:00+00:00",
      },
    });

    render(<SessionsPanel />);
    await screen.findByText("Auth work");
    fireEvent.click(screen.getByRole("button", { name: "New session in Auth work" }));

    await waitFor(() => {
      expect(createSessionMock).toHaveBeenCalledTimes(1);
      expect(assignSessionToFocusMock).toHaveBeenCalledWith("project-a", "focus-auth", "session-new");
    });
  });

  it("drags an ungrouped session onto a focus heading", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    bindSessionToProject("project-a", "session-1");
    bindSessionToProject("project-a", "session-2");
    listFocusesMock.mockResolvedValue({
      focuses: [
        {
          id: "focus-auth",
          project_id: "project-a",
          owner_user_id: "local-owner",
          name: "Auth work",
          instructions: "",
          auto_update_instructions: true,
          is_active: false,
          session_ids: ["session-1"],
          metadata: {},
          created_at: "2026-08-16T00:00:00+00:00",
          updated_at: "2026-08-16T00:00:00+00:00",
        },
      ],
    });
    assignSessionToFocusMock.mockResolvedValue({
      session_id: "session-2",
      project_id: "project-a",
      focus_id: "focus-auth",
      focus: {
        id: "focus-auth",
        project_id: "project-a",
        owner_user_id: "local-owner",
        name: "Auth work",
        instructions: "",
        auto_update_instructions: true,
        is_active: false,
        session_ids: ["session-1", "session-2"],
        metadata: {},
        created_at: "2026-08-16T00:00:00+00:00",
        updated_at: "2026-08-16T00:00:00+00:00",
      },
    });

    render(<SessionsPanel />);
    await screen.findByText("Auth work");

    const store: Record<string, string> = {};
    const dataTransfer = {
      types: ["application/x-fora-session", "text/plain"],
      dropEffect: "none",
      effectAllowed: "none",
      setData: (type: string, value: string) => {
        store[type] = value;
      },
      getData: (type: string) => store[type] ?? "",
    };

    const beta = screen.getByLabelText("Session Beta");
    expect(beta).toHaveAttribute("draggable", "true");
    fireEvent.dragStart(beta, { dataTransfer });

    const heading = document.querySelector(".session-focus-heading__toggle") as HTMLElement;
    fireEvent.dragOver(heading, { dataTransfer });
    fireEvent.drop(heading, { dataTransfer });

    await waitFor(() => {
      expect(assignSessionToFocusMock).toHaveBeenCalledWith("project-a", "focus-auth", "session-2");
    });
  });
});
