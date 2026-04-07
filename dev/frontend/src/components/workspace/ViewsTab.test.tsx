import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WORKSPACE_APPEARANCE_CACHE_KEY } from "@/lib/workspaceAppearance";

const settingsState = vi.hoisted(() => ({
  value: {
    core: {
      theme: "opencode",
      font_family: "IBM Plex Mono",
      font_size: 16,
      accent_color: "#336699",
    },
  } as Record<string, unknown>,
}));

function mergePatch(base: Record<string, unknown>, patch: Record<string, unknown>): Record<string, unknown> {
  const next: Record<string, unknown> = { ...base };
  for (const [key, value] of Object.entries(patch)) {
    if (value && typeof value === "object" && !Array.isArray(value) && next[key] && typeof next[key] === "object" && !Array.isArray(next[key])) {
      next[key] = mergePatch(next[key] as Record<string, unknown>, value as Record<string, unknown>);
      continue;
    }
    next[key] = value;
  }
  return next;
}

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: null,
    isAuthenticated: false,
    loading: false,
  }),
}));

vi.mock("@/hooks/useUserProfile", () => ({
  useUserProfile: () => ({
    profile: null,
    loading: false,
    error: null,
    updateProfile: vi.fn(),
  }),
}));

vi.mock("@/hooks/usePreferenceLearning", () => ({
  usePreferenceLearning: () => ({
    proposals: [],
    events: [],
    loading: false,
    error: null,
  }),
}));

vi.mock("@/hooks/usePersonalizationConvergence", () => ({
  usePersonalizationConvergence: () => ({
    report: null,
    loading: false,
    error: null,
  }),
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

const getSettingsMock = vi.hoisted(() => vi.fn(async () => settingsState.value));
const updateSettingsMock = vi.hoisted(() =>
  vi.fn(async (patch: Record<string, unknown>) => {
    settingsState.value = mergePatch(settingsState.value, patch);
    return settingsState.value;
  }),
);

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getSettings: getSettingsMock,
    updateSettings: updateSettingsMock,
  };
});

import { WorkspaceStateProvider } from "./WorkspaceStateContext";
import { ViewsTab } from "./ViewsTab";

function installMatchMedia(matches: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation(() => ({
      matches,
      media: "(prefers-color-scheme: dark)",
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
      onchange: null,
    })),
  });
}

describe("ViewsTab", () => {
  beforeEach(() => {
    settingsState.value = {
      core: {
        theme: "opencode",
        font_family: "IBM Plex Mono",
        font_size: 16,
        accent_color: "#336699",
      },
      plugin: {
        loop: {
          query_mode: "forge_choose",
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: true,
          thinking_display: "collapsible",
        },
      },
    };
    getSettingsMock.mockClear();
    updateSettingsMock.mockClear();
    window.localStorage.clear();
    document.documentElement.dataset.theme = "";
    document.documentElement.style.colorScheme = "";
    installMatchMedia(false);
    window.localStorage.setItem(
      "julia-workspace-state-v1",
      JSON.stringify({
        splitRatio: 0.63,
        chatOpen: false,
        contextOpen: true,
        sidebarOpen: false,
        sidebarWidth: 318,
        sidebarTab: "sessions",
        currentProjectId: "project-1",
        contextTab: "views",
        resourceSubTab: "views",
      }),
    );
  });

  it("saves, resets, reapplies views, and persists theme choice", async () => {
    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByRole("button", { name: "Light" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Light" }));
    await waitFor(() => {
      expect(window.localStorage.getItem("julia-theme-preference")).toBe("light");
      expect(document.documentElement.dataset.theme).toBe("light");
    });

    fireEvent.click(screen.getByRole("button", { name: "Save this view" }));
    const savedView = JSON.parse(window.localStorage.getItem("julia-saved-workspace-view-v1") ?? "{}");
    expect(savedView.theme_preference).toBe("light");
    expect(savedView.layout.sidebar_width).toBe(318);
    expect(savedView.layout.sidebar_open).toBe(false);
    expect(savedView.layout.chat_open).toBe(false);
    expect(screen.getByLabelText("Saved view")).toHaveValue("saved");

    fireEvent.click(screen.getByRole("button", { name: "Reset view" }));
    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        core: {
          theme: "julia",
          font_family: "Cascadia Mono",
          font_size: 15,
          accent_color: "#4e9ec7",
        },
      });
      expect(window.localStorage.getItem("julia-theme-preference")).toBe("system");
      const workspaceState = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(workspaceState.sidebarOpen).toBe(true);
      expect(workspaceState.chatOpen).toBe(true);
      expect(workspaceState.contextOpen).toBe(true);
      expect(workspaceState.sidebarWidth).toBe(252);
      expect(workspaceState.splitRatio).toBe(0.5);
    });

    fireEvent.click(screen.getByRole("button", { name: "Apply saved view" }));
    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenLastCalledWith({
        core: {
          theme: "opencode",
          font_family: "IBM Plex Mono",
          font_size: 16,
          accent_color: "#336699",
        },
      });
      expect(window.localStorage.getItem("julia-theme-preference")).toBe("light");
      const workspaceState = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}");
      expect(workspaceState.sidebarOpen).toBe(false);
      expect(workspaceState.chatOpen).toBe(false);
      expect(workspaceState.sidebarWidth).toBe(318);
      expect(workspaceState.splitRatio).toBe(0.63);
    });
  });

  it("hydrates immediately from cached appearance settings", async () => {
    window.localStorage.setItem(WORKSPACE_APPEARANCE_CACHE_KEY, JSON.stringify(settingsState.value));

    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    expect(screen.queryByText("Loading workspace appearance...")).toBeNull();
    expect(screen.getByRole("button", { name: "Light" })).toBeInTheDocument();

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalledTimes(1);
    });
  });

  it("updates live chat display controls from the views panel", async () => {
    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText("Chat View")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(/Show thinking in transcript/i));
    fireEvent.click(screen.getByLabelText(/Show tool output cards/i));
    fireEvent.click(screen.getByLabelText(/Show governed progress in transcript/i));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalled();
    });

    const lastCall = updateSettingsMock.mock.calls.at(-1)?.[0] as Record<string, unknown> | undefined;
    expect(lastCall).toEqual(
      expect.objectContaining({
        plugin: expect.objectContaining({
          loop: expect.objectContaining({
            show_governed_progress: true,
          }),
        }),
      }),
    );
  });
});
