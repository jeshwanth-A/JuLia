import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const selectSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const createSessionMock = vi.hoisted(() => vi.fn(async () => ({ id: "session-new", title: "New session" })));
const deleteSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const updateSessionTitleMock = vi.hoisted(() => vi.fn(async () => {}));
const refreshSessionsMock = vi.hoisted(() => vi.fn(async () => []));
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

import { bindSessionToProject, getProjectForSession, getSessionIdsForProject } from "@/lib/projectSessionBindings";
import { SessionsPanel } from "./SessionsPanel";

describe("SessionsPanel", () => {
  beforeEach(() => {
    selectSessionMock.mockClear();
    createSessionMock.mockClear();
    deleteSessionMock.mockClear();
    updateSessionTitleMock.mockClear();
    refreshSessionsMock.mockClear();
    openCodeContextMock.state.session = { id: "session-1", title: "Alpha" };
    openCodeContextMock.state.sessions = [
      { id: "session-1", title: "Alpha", updatedAt: "2026-03-07T03:18:52.625Z" },
      { id: "session-2", title: "Beta", updatedAt: "2026-03-06T03:18:52.625Z" },
    ];
    workspaceStateMock.currentProjectId = null;
    window.localStorage.clear();
    vi.restoreAllMocks();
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
});
