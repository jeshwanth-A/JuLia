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

import { SAVED_WORKSPACE_VIEW_STORAGE_KEY, WorkspaceStateProvider } from "./WorkspaceStateContext";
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
          show_token_usage: true,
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
        contextTab: "files",
        resourceSubTab: "files",
      }),
    );
  });

  it("keeps view actions and layout hidden by default while preserving appearance controls", async () => {
    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    const darkThemeButton = await screen.findByRole("button", { name: "Dark" });
    expect(darkThemeButton).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Light" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "System" })).not.toBeInTheDocument();

    await waitFor(() => {
      expect(window.localStorage.getItem("julia-theme-preference")).toBe("dark");
      expect(document.documentElement.dataset.theme).toBe("dark");
    });

    expect(screen.queryByRole("heading", { name: "View Actions" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Layout" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save this view" })).not.toBeInTheDocument();
  });

  it("hydrates immediately from cached appearance settings", async () => {
    window.localStorage.setItem(WORKSPACE_APPEARANCE_CACHE_KEY, JSON.stringify(settingsState.value));

    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    expect(screen.queryByText("Loading workspace appearance...")).toBeNull();
    expect(screen.getByRole("button", { name: "Dark" })).toBeDisabled();

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalledTimes(1);
    });
  });

  it("exposes UI, Content, and Code font selectors and font size controls", async () => {
    window.localStorage.setItem(
      WORKSPACE_APPEARANCE_CACHE_KEY,
      JSON.stringify({
        core: {
          theme: "julia",
          font_family: "Cerebri Sans",
          font_family_content: "Roboto Mono",
          font_family_code: "Roboto Mono",
          font_size: 18,
          font_size_query: 18,
          font_size_response: 18,
          accent_color: "#4e9ec7",
        },
      }),
    );

    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("UI font")).toBeInTheDocument();
      expect(screen.getByText("Content font")).toBeInTheDocument();
      expect(screen.getByText("Code font")).toBeInTheDocument();
      expect(screen.getByText("UI size")).toBeInTheDocument();
      expect(screen.getByText("Query bar")).toBeInTheDocument();
      expect(screen.getByText("Response")).toBeInTheDocument();
    });
  });

  it("updates live chat display controls from the views panel", async () => {
    render(
      <WorkspaceStateProvider>
        <ViewsTab />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText("View")).toBeInTheDocument();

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

  it("normalizes stale saved item views to sessions", async () => {
    window.localStorage.setItem(
      SAVED_WORKSPACE_VIEW_STORAGE_KEY,
      JSON.stringify({
        version: 1,
        saved_at: new Date().toISOString(),
        theme_preference: "dark",
        appearance: {
          core_theme: "opencode",
          font_family: "IBM Plex Mono",
          font_size: 16,
          accent_color: "#336699",
        },
        layout: {
          split_ratio: 0.55,
          sidebar_open: true,
          chat_open: true,
          context_open: true,
          sidebar_tab: "work-items",
          resource_sub_tab: "files",
          sidebar_width: 300,
        },
      }),
    );

    render(
      <WorkspaceStateProvider>
        <ViewsTab showViewActions />
      </WorkspaceStateProvider>,
    );

    const applyButton = await screen.findByRole("button", { name: "Apply saved view" });
    await waitFor(() => expect(applyButton).not.toBeDisabled());
    fireEvent.click(applyButton);

    await waitFor(() => {
      const payload = JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") || "{}") as { sidebarTab?: string };
      expect(payload.sidebarTab).toBe("sessions");
    });
  });
});
