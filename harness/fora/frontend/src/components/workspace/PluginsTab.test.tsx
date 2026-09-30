import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  disablePlugin,
  enablePlugin,
  getSettings,
  getSettingsSchema,
  listPlugins,
  updateSettings,
  type PluginRecord,
  type PluginSettingsSchemaGroup,
  type SettingsPayload,
} from "@/lib/api";
import { PluginsTab } from "./PluginsTab";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    listPlugins: vi.fn(),
    getSettingsSchema: vi.fn(),
    getSettings: vi.fn(),
    enablePlugin: vi.fn(),
    disablePlugin: vi.fn(),
    updateSettings: vi.fn(),
  };
});

const mockedListPlugins = vi.mocked(listPlugins);
const mockedGetSettingsSchema = vi.mocked(getSettingsSchema);
const mockedGetSettings = vi.mocked(getSettings);
const mockedEnablePlugin = vi.mocked(enablePlugin);
const mockedDisablePlugin = vi.mocked(disablePlugin);
const mockedUpdateSettings = vi.mocked(updateSettings);

function createMockPlugin(overrides: Partial<PluginRecord> = {}): PluginRecord {
  return {
    id: "github",
    name: "GitHub",
    version: "0.1.0",
    description: "GitHub repositories, issues, pull requests and code search via personal access token.",
    entry: "github.main:create_plugin",
    enabled: true,
    loaded: true,
    author: "Fora",
    type: "integration",
    installed: true,
    ...overrides,
  };
}

const mockSchemaGroup: PluginSettingsSchemaGroup = {
  plugin_id: "github",
  plugin_name: "GitHub",
  plugin_type: "integration",
  namespace: "github",
  schema: [
    {
      key: "token",
      path: "plugin.github.token",
      label: "GitHub Personal Access Token",
      type: "string",
      default: "",
    },
    {
      key: "default_owner",
      path: "plugin.github.default_owner",
      label: "Default Owner",
      type: "string",
      default: "",
    },
  ],
};

const mockSettings: SettingsPayload = {
  plugin: {
    github: {
      token: "ghp_mock_token",
      default_owner: "octocat",
      default_repo: "hello-world",
      base_url: "https://api.github.com",
      timeout_seconds: 20,
    },
  },
};

describe("PluginsTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedListPlugins.mockResolvedValue({ plugins: [createMockPlugin()] });
    mockedGetSettingsSchema.mockResolvedValue({ schema: [mockSchemaGroup] });
    mockedGetSettings.mockResolvedValue(mockSettings);
    mockedEnablePlugin.mockImplementation(async (id) => createMockPlugin({ id, enabled: true }));
    mockedDisablePlugin.mockImplementation(async (id) => createMockPlugin({ id, enabled: false }));
    mockedUpdateSettings.mockImplementation(async (patch) => ({ ...mockSettings, ...patch }));
  });

  it("renders GitHub plugin with title, chips, and schema settings", async () => {
    render(<PluginsTab />);

    await waitFor(() => {
      expect(screen.getAllByText("GitHub").length).toBeGreaterThan(0);
      expect(screen.getByText("Enabled")).toBeInTheDocument();
      expect(screen.getByText("Loaded")).toBeInTheDocument();
      expect(screen.getByText("0.1.0")).toBeInTheDocument();
    });

    expect(screen.getByText("Default Owner")).toBeInTheDocument();
  });

  it("filters visible plugins using search input", async () => {
    render(<PluginsTab />);

    await waitFor(() => {
      expect(screen.getAllByText("GitHub").length).toBeGreaterThan(0);
    });

    const searchInput = screen.getByPlaceholderText("Search plugins...");
    fireEvent.change(searchInput, { target: { value: "nonexistent" } });

    expect(screen.queryByText("GitHub")).not.toBeInTheDocument();
    expect(screen.getByText("No plugins match your search.")).toBeInTheDocument();

    fireEvent.change(searchInput, { target: { value: "git" } });
    expect(screen.getAllByText("GitHub").length).toBeGreaterThan(0);
  });

  it("disables an enabled plugin when toggle button is clicked", async () => {
    render(<PluginsTab />);

    await waitFor(() => {
      expect(screen.getAllByText("GitHub").length).toBeGreaterThan(0);
    });

    const toggleBtn = screen.getByRole("button", { name: "Disable github" });
    fireEvent.click(toggleBtn);

    await waitFor(() => {
      expect(mockedDisablePlugin).toHaveBeenCalledWith("github");
    });
  });

  it("renders Sentry plugin when returned by listPlugins or schemas", async () => {
    mockedListPlugins.mockResolvedValue({
      plugins: [
        createMockPlugin(),
        createMockPlugin({
          id: "sentry",
          name: "Sentry",
          description: "Sentry error tracking and crash reporting.",
          enabled: true,
          loaded: true,
          version: "1.0.0",
        }),
      ],
    });

    render(<PluginsTab />);

    await waitFor(() => {
      expect(screen.getAllByText("Sentry").length).toBeGreaterThan(0);
      expect(screen.getByText("Sentry error tracking and crash reporting.")).toBeInTheDocument();
    });
  });

  it("displays error state when listPlugins fails", async () => {
    mockedListPlugins.mockRejectedValue(new Error("Network connection error"));

    render(<PluginsTab />);

    await waitFor(() => {
      expect(screen.getByText("Network connection error")).toBeInTheDocument();
    });
  });
});
