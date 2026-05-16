import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const workspaceStateMock = vi.hoisted(() => ({
  state: {
    sidebarTab: "projects",
  },
  setSidebarTab: vi.fn(),
  setAboutOverlayOpen: vi.fn(),
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => workspaceStateMock,
}));

vi.mock("@/hooks/useForgeAccountProfile", () => ({
  useForgeAccountProfile: () => ({
    profile: {
      card_title: "Forge for Foundry",
    },
  }),
}));

vi.mock("@/components/workspace/sidebar/ProjectsPanel", () => ({
  ProjectsPanel: () => <div>Projects body</div>,
}));

vi.mock("@/components/workspace/sidebar/SessionsPanel", () => ({
  SessionsPanel: () => <div>Sessions body</div>,
}));

import { Sidebar } from "./Sidebar";

describe("Sidebar", () => {
  beforeEach(() => {
    workspaceStateMock.state.sidebarTab = "projects";
    workspaceStateMock.setSidebarTab.mockReset();
    workspaceStateMock.setAboutOverlayOpen.mockReset();
  });

  it("renders the segmented workspace nav with projects intact", () => {
    render(<Sidebar />);

    expect(screen.getByText("Forge for Foundry")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Projects" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sessions" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Items" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Activity" })).toBeNull();
  });

  it("switches to sessions tab", () => {
    render(<Sidebar />);

    fireEvent.click(screen.getByRole("tab", { name: "Sessions" }));
    expect(workspaceStateMock.setSidebarTab).toHaveBeenCalledWith("sessions");
  });

  it("opens the about overlay from the brand mark", () => {
    render(<Sidebar />);

    fireEvent.click(screen.getByRole("button", { name: "Open About" }));
    expect(workspaceStateMock.setAboutOverlayOpen).toHaveBeenCalledWith(true);
  });

  it("renders a collapse control when collapse is available", () => {
    const onCollapse = vi.fn();

    render(<Sidebar onCollapse={onCollapse} />);

    fireEvent.click(screen.getByRole("button", { name: "Collapse workspace sidebar" }));
    expect(onCollapse).toHaveBeenCalledTimes(1);
  });
});
