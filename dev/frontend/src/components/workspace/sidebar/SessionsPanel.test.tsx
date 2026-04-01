import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const selectSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const createSessionMock = vi.hoisted(() => vi.fn(async () => ({ id: "session-new", title: "New session" })));
const deleteSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const updateSessionTitleMock = vi.hoisted(() => vi.fn(async () => {}));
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
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("../WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: { currentProjectId: null },
  }),
}));

import { SessionsPanel } from "./SessionsPanel";

describe("SessionsPanel", () => {
  beforeEach(() => {
    selectSessionMock.mockClear();
    createSessionMock.mockClear();
    deleteSessionMock.mockClear();
    updateSessionTitleMock.mockClear();
    openCodeContextMock.state.session = { id: "session-1", title: "Alpha" };
    openCodeContextMock.state.sessions = [
      { id: "session-1", title: "Alpha", updatedAt: "2026-03-07T03:18:52.625Z" },
      { id: "session-2", title: "Beta", updatedAt: "2026-03-06T03:18:52.625Z" },
    ];
    window.localStorage.clear();
    vi.restoreAllMocks();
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
});
