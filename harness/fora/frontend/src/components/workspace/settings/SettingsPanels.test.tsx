import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { OpenCodeProviderSettingsSection, PermissionsSettingsSection, TaskRoutingSection } from "./SettingsPanels";

describe("OpenCodeProviderSettingsSection", () => {
  const baseProps = {
    runtimeConnected: true,
    saveState: "idle" as const,
    error: null,
    providerError: null,
    selectedProviderId: "openai",
    selectedMethods: [
      { type: "oauth" as const, label: "ChatGPT Pro/Plus (browser)" },
      { type: "api" as const, label: "Manually enter API Key" },
    ],
    selectedMethodIndex: 0,
    selectedMethod: { type: "oauth" as const, label: "ChatGPT Pro/Plus (browser)" },
    apiKey: "",
    busyProviderId: null,
    oauthCompleting: false,
    loading: false,
    allProviderStatuses: [],
    onRefresh: vi.fn(),
    onSelectProvider: vi.fn(),
    onSelectMethod: vi.fn(),
    onChangeApiKey: vi.fn(),
    onConnect: vi.fn(),
    onDisconnect: vi.fn(),
    onReconnect: vi.fn(),
    onRequestDelete: vi.fn(),
  };

  it("uses searchable pickers for provider setup instead of native selects", async () => {
    const onSelectProvider = vi.fn();
    const onSelectMethod = vi.fn();

    render(
      <OpenCodeProviderSettingsSection
        {...baseProps}
        providers={[
          { id: "openai", name: "OpenAI", env: [], models: {} },
          { id: "anthropic", name: "Anthropic", env: [], models: {} },
          { id: "google", name: "Google", env: [], models: {} },
          { id: "nvidia", name: "Nvidia", env: [], models: {} },
          { id: "openrouter", name: "OpenRouter", env: [], models: {} },
          { id: "groq", name: "Groq", env: [], models: {} },
          { id: "mistral", name: "Mistral", env: [], models: {} },
          { id: "xai", name: "xAI", env: [], models: {} },
          { id: "togetherai", name: "Together AI", env: [], models: {} },
        ]}
        onSelectProvider={onSelectProvider}
        onSelectMethod={onSelectMethod}
      />,
    );

    expect(screen.queryByRole("combobox", { name: "Provider" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Auth method" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Provider" }));
    fireEvent.change(await screen.findByPlaceholderText("Search providers..."), {
      target: { value: "google" },
    });
    fireEvent.click(await screen.findByRole("option", { name: /google/i }));
    expect(onSelectProvider).toHaveBeenCalledWith("google");

    fireEvent.click(screen.getByRole("button", { name: "Auth method" }));
    fireEvent.click(await screen.findByRole("option", { name: /manually enter api key/i }));
    expect(onSelectMethod).toHaveBeenCalledWith(1);
  });
});

describe("TaskRoutingSection", () => {
  it("is legacy and points users at model availability specializations", () => {
    render(
      <TaskRoutingSection
        headings={[]}
        modelOptions={["openai/gpt-5"]}
        onAdd={vi.fn()}
        onPatch={vi.fn()}
        onRemove={vi.fn()}
      />,
    );

    expect(screen.getByText(/Model specializations \(legacy\)/i)).toBeInTheDocument();
    expect(screen.getByText(/No rows\. Use Options/i)).toBeInTheDocument();
  });
});

describe("PermissionsSettingsSection", () => {
  it("labels repeated action-policy choices with their policy row", () => {
    const onChangeDefaultPermission = vi.fn();
    const onChangePermissionPolicy = vi.fn();

    render(
      <PermissionsSettingsSection
        defaultPermission="allow"
        permissionOptions={["allow", "ask", "deny"]}
        permissionPolicies={[
          {
            id: "files",
            label: "Change workspace records",
            description: "Create, edit, move, promote, or delete files and saved views.",
            toolIds: ["write_file"],
            mode: "ask",
          },
        ]}
        onChangeDefaultPermission={onChangeDefaultPermission}
        onChangePermissionPolicy={onChangePermissionPolicy}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Set Everything else action policy to ask" }));
    expect(onChangeDefaultPermission).toHaveBeenCalledWith("ask");

    fireEvent.click(screen.getByRole("button", { name: "Set Change workspace records action policy to deny" }));
    expect(onChangePermissionPolicy).toHaveBeenCalledWith(["write_file"], "deny");
  });

  it("shows Ultimate master and greys out policy rows when Ultimate is on", () => {
    const onChangeUltimateAccess = vi.fn();
    const onChangePermissionPolicy = vi.fn();

    render(
      <PermissionsSettingsSection
        defaultPermission="ask"
        permissionOptions={["allow", "ask", "deny"]}
        permissionPolicies={[
          {
            id: "files",
            label: "Change workspace records",
            description: "Create, edit, move, promote, or delete files and saved views.",
            toolIds: ["write_file"],
            mode: "ask",
          },
        ]}
        ultimateAccess
        ultimateAvailable
        onChangeDefaultPermission={vi.fn()}
        onChangePermissionPolicy={onChangePermissionPolicy}
        onChangeUltimateAccess={onChangeUltimateAccess}
      />,
    );

    expect(screen.getByText("Ultimate")).toBeInTheDocument();
    expect(screen.getByLabelText("Ultimate access locks")).toBeInTheDocument();
    expect(screen.getByText("network: on")).toBeInTheDocument();
    const ultimateToggle = screen.getByRole("checkbox", { name: "Ultimate access" });
    expect(ultimateToggle).toBeChecked();

    const denyButton = screen.getByRole("button", {
      name: "Set Change workspace records action policy to deny",
    });
    expect(denyButton).toBeDisabled();
    fireEvent.click(denyButton);
    expect(onChangePermissionPolicy).not.toHaveBeenCalled();

    fireEvent.click(ultimateToggle);
    expect(onChangeUltimateAccess).toHaveBeenCalledWith(false);
  });

  it("hides Ultimate when not available (Publish)", () => {
    render(
      <PermissionsSettingsSection
        defaultPermission="ask"
        permissionOptions={["allow", "ask", "deny"]}
        permissionPolicies={[]}
        ultimateAccess
        ultimateAvailable={false}
        onChangeDefaultPermission={vi.fn()}
        onChangePermissionPolicy={vi.fn()}
        onChangeUltimateAccess={vi.fn()}
      />,
    );

    expect(screen.queryByText("Ultimate")).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Ultimate access" })).not.toBeInTheDocument();
  });
});
