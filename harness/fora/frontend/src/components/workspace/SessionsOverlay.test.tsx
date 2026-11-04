import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const setSessionsOverlayOpenMock = vi.hoisted(() => vi.fn());
const selectSessionMock = vi.hoisted(() => vi.fn(async () => {}));
const createSessionMock = vi.hoisted(() => vi.fn(async () => ({ id: "session-new", title: "New Session" })));
const refreshSessionsMock = vi.hoisted(() => vi.fn(async () => []));
const refreshSessionStatusesMock = vi.hoisted(() => vi.fn(async () => {}));

const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
  sessionsOverlayOpen: true,
}));

const openCodeStateMock = vi.hoisted(() => ({
  session: { id: "session-1", title: "Session 1" },
  sessions: [
    { id: "session-1", title: "Session 1", updatedAt: "2026-03-07T03:00:00.000Z" },
    { id: "session-2", title: "Session 2", updatedAt: "2026-03-06T03:00:00.000Z" },
    { id: "session-3", title: "Session 3", updatedAt: "2026-03-05T03:00:00.000Z" },
  ],
  sessionStatuses: {},
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: workspaceStateMock,
    setSessionsOverlayOpen: setSessionsOverlayOpenMock,
  }),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => ({
    state: openCodeStateMock,
    selectSession: selectSessionMock,
    createSession: createSessionMock,
    refreshSessions: refreshSessionsMock,
    refreshSessionStatuses: refreshSessionStatusesMock,
  }),
}));

import { SessionsOverlay } from "./SessionsOverlay";

describe("SessionsOverlay", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    workspaceStateMock.sessionsOverlayOpen = true;
    workspaceStateMock.currentProjectId = null;
  });

  it("renders sessions list and highlights first item by default", () => {
    render(<SessionsOverlay />);

    expect(screen.getByRole("dialog", { name: "Sessions" })).toBeInTheDocument();
    const rows = screen.getAllByRole("option");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveAttribute("aria-selected", "true");
    expect(rows[0]).toHaveClass("sessions-overview__row--selected");
    expect(rows[1]).toHaveAttribute("aria-selected", "false");
  });

  it("navigates down and up using arrow keys and wraps around", () => {
    render(<SessionsOverlay />);

    const rows = screen.getAllByRole("option");
    expect(rows[0]).toHaveAttribute("aria-selected", "true");

    // Press ArrowDown -> moves to item 1
    fireEvent.keyDown(window, { key: "ArrowDown" });
    expect(rows[0]).toHaveAttribute("aria-selected", "false");
    expect(rows[1]).toHaveAttribute("aria-selected", "true");

    // Press ArrowDown -> moves to item 2
    fireEvent.keyDown(window, { key: "ArrowDown" });
    expect(rows[2]).toHaveAttribute("aria-selected", "true");

    // Press ArrowDown -> wraps to item 0
    fireEvent.keyDown(window, { key: "ArrowDown" });
    expect(rows[0]).toHaveAttribute("aria-selected", "true");

    // Press ArrowUp -> wraps to item 2
    fireEvent.keyDown(window, { key: "ArrowUp" });
    expect(rows[2]).toHaveAttribute("aria-selected", "true");

    // Press ArrowUp -> moves to item 1
    fireEvent.keyDown(window, { key: "ArrowUp" });
    expect(rows[1]).toHaveAttribute("aria-selected", "true");
  });

  it("opens selected session when pressing Enter", async () => {
    render(<SessionsOverlay />);

    // Arrow down to Session 2
    fireEvent.keyDown(window, { key: "ArrowDown" });
    expect(screen.getAllByRole("option")[1]).toHaveAttribute("aria-selected", "true");

    // Press Enter
    fireEvent.keyDown(window, { key: "Enter" });

    await waitFor(() => {
      expect(selectSessionMock).toHaveBeenCalledWith("session-2");
      expect(setSessionsOverlayOpenMock).toHaveBeenCalledWith(false);
    });
  });

  it("navigates and selects with Enter while focus is in the search input", async () => {
    render(<SessionsOverlay />);

    const input = screen.getByRole("searchbox", { name: "Search sessions" });

    // Press ArrowDown while typing/focused in search input
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(screen.getAllByRole("option")[1]).toHaveAttribute("aria-selected", "true");

    // Press Enter in search input
    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(selectSessionMock).toHaveBeenCalledWith("session-2");
      expect(setSessionsOverlayOpenMock).toHaveBeenCalledWith(false);
    });
  });

  it("filters sessions and resets selected index to top match on filter change", async () => {
    render(<SessionsOverlay />);

    const input = screen.getByRole("searchbox", { name: "Search sessions" });
    fireEvent.change(input, { target: { value: "Session 3" } });

    const rows = screen.getAllByRole("option");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveAttribute("aria-selected", "true");
    expect(rows[0]).toHaveTextContent("Session 3");

    fireEvent.keyDown(window, { key: "Enter" });

    await waitFor(() => {
      expect(selectSessionMock).toHaveBeenCalledWith("session-3");
      expect(setSessionsOverlayOpenMock).toHaveBeenCalledWith(false);
    });
  });

  it("updates selected index on mouse enter", async () => {
    render(<SessionsOverlay />);

    const rows = screen.getAllByRole("option");
    fireEvent.mouseEnter(rows[2]);

    expect(rows[2]).toHaveAttribute("aria-selected", "true");

    fireEvent.keyDown(window, { key: "Enter" });

    await waitFor(() => {
      expect(selectSessionMock).toHaveBeenCalledWith("session-3");
    });
  });

  it("does not select highlighted session when Enter is pressed on an action button", async () => {
    render(<SessionsOverlay />);

    const newBtn = screen.getByRole("button", { name: "New session" });
    newBtn.focus();

    fireEvent.keyDown(newBtn, { key: "Enter" });

    // selectSession should not be called
    expect(selectSessionMock).not.toHaveBeenCalled();
  });

  it("does not select session or close when Enter originates from an external textarea (e.g. QueryBar)", async () => {
    render(<SessionsOverlay />);

    const externalTextarea = document.createElement("textarea");
    externalTextarea.className = "query-bar__textarea";
    document.body.appendChild(externalTextarea);
    externalTextarea.focus();

    fireEvent.keyDown(externalTextarea, { key: "Enter" });

    expect(selectSessionMock).not.toHaveBeenCalled();
    expect(setSessionsOverlayOpenMock).not.toHaveBeenCalledWith(false);

    document.body.removeChild(externalTextarea);
  });

  it("ignores Enter when repeat is true", async () => {
    render(<SessionsOverlay />);

    fireEvent.keyDown(window, { key: "Enter", repeat: true });

    expect(selectSessionMock).not.toHaveBeenCalled();
    expect(setSessionsOverlayOpenMock).not.toHaveBeenCalledWith(false);
  });
});
