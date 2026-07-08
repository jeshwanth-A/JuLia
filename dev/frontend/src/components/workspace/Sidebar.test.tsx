import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
    process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "true";
    window.localStorage.clear();
    document.cookie = "forge_runtime_mode=; Path=/; Max-Age=0";
    document.cookie = "forgefora_self_dev=; Path=/; Max-Age=0";
    workspaceStateMock.state.sidebarTab = "projects";
    workspaceStateMock.setSidebarTab.mockReset();
    workspaceStateMock.setAboutOverlayOpen.mockReset();
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
    window.localStorage.clear();
    document.cookie = "forge_runtime_mode=; Path=/; Max-Age=0";
    document.cookie = "forgefora_self_dev=; Path=/; Max-Age=0";
  });

  it("renders the segmented workspace nav with projects intact", () => {
    render(<Sidebar />);

    expect(screen.getByText("Forge for Foundry")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Projects" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sessions" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Items" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Activity" })).toBeNull();
  });

  it("persists the selected runtime view from the dev mode switcher", async () => {
    render(<Sidebar />);

    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    expect(window.localStorage.getItem("forge.runtimeMode")).toBe("publish");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Publish" })).toHaveAttribute("aria-pressed", "true");
    });
  });

  it("does not expose a Forgefora toggle (creator home is the JuLia project)", () => {
    render(<Sidebar />);

    expect(screen.queryByRole("button", { name: "Forge" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Forgefora" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Dev" }));
    expect(screen.queryByRole("checkbox", { name: "Forgefora" })).toBeNull();
    expect(window.localStorage.getItem("forge.runtimeMode")).not.toBe("forge");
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
