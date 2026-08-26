import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const setShellView = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  state: {
    shellView: "workspace" as "workspace" | "difference" | "monitor",
  },
  setShellView,
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => workspaceStateMock,
}));

import { WorkspaceModeSwitcher } from "./WorkspaceModeSwitcher";

describe("WorkspaceModeSwitcher", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "true";
    window.localStorage.clear();
    document.cookie = "forge_runtime_mode=; Path=/; Max-Age=0";
    workspaceStateMock.state.shellView = "workspace";
    setShellView.mockReset();
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
    window.localStorage.clear();
    document.cookie = "forge_runtime_mode=; Path=/; Max-Age=0";
    vi.restoreAllMocks();
  });

  it("renders ordered views then full screen option", () => {
    render(<WorkspaceModeSwitcher />);

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Dev", "Fora", "difference", "monitor"]);
    expect(screen.getByRole("button", { name: "full screen" })).toBeInTheDocument();
    expect(screen.getByRole("tablist", { name: "Fora views" })).toBeInTheDocument();
  });

  it("selecting publish switches runtime mode and returns to workspace", async () => {
    render(<WorkspaceModeSwitcher />);

    fireEvent.click(screen.getByRole("tab", { name: "Fora" }));
    expect(window.localStorage.getItem("forge.runtimeMode")).toBe("publish");
    expect(setShellView).toHaveBeenCalledWith("workspace");
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Fora" })).toHaveAttribute("aria-selected", "true");
    });
  });

  it("selecting difference/monitor switches shell view (full screen pages, no overlay)", () => {
    render(<WorkspaceModeSwitcher />);

    fireEvent.click(screen.getByRole("tab", { name: "difference" }));
    expect(setShellView).toHaveBeenCalledWith("difference");

    fireEvent.click(screen.getByRole("tab", { name: "monitor" }));
    expect(setShellView).toHaveBeenCalledWith("monitor");
  });

  it("highlights difference when shell view is difference", () => {
    workspaceStateMock.state.shellView = "difference";
    render(<WorkspaceModeSwitcher />);

    expect(screen.getByRole("tab", { name: "difference" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Dev" })).toHaveAttribute("aria-selected", "false");
  });

  it("toggles browser fullscreen on full screen option", async () => {
    const requestFullscreen = vi.fn().mockResolvedValue(undefined);
    const exitFullscreen = vi.fn().mockResolvedValue(undefined);
    const shell = document.createElement("div");
    shell.className = "app-shell";
    shell.requestFullscreen = requestFullscreen;
    document.body.appendChild(shell);
    Object.defineProperty(document, "exitFullscreen", {
      configurable: true,
      value: exitFullscreen,
    });
    Object.defineProperty(document, "fullscreenElement", {
      configurable: true,
      get: () => null,
    });

    render(<WorkspaceModeSwitcher />);
    fireEvent.click(screen.getByRole("button", { name: "full screen" }));

    await waitFor(() => {
      expect(requestFullscreen).toHaveBeenCalled();
    });

    document.body.removeChild(shell);
  });
});
