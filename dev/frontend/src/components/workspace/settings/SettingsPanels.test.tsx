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
  it("uses compact labeled model pickers instead of dumping every model into the closed panel", async () => {
    const onPatch = vi.fn();
    const onRemove = vi.fn();

    render(
      <TaskRoutingSection
        headings={[
          { name: "Frontend", default_model: "openai/gpt-5", guidance: "Prioritize workspace UX." },
          { name: "Backend", default_model: "openai/gpt-5.5" },
        ]}
        modelOptions={[
          "openai/gpt-5",
          "google/gemma-4-31b-it",
          "openai/gpt-5.5",
        ]}
        onAdd={vi.fn()}
        onPatch={onPatch}
        onRemove={onRemove}
      />,
    );

    expect(screen.getByRole("button", { name: "Add guild preset" })).toHaveTextContent("Add preset");
    fireEvent.click(screen.getByRole("button", { name: "Remove Frontend" }));
    expect(onRemove).toHaveBeenCalledWith(0);
    fireEvent.change(screen.getByRole("textbox", { name: "Guidance for Frontend" }), {
      target: { value: "Prefer focused browser proof." },
    });
    expect(onPatch).toHaveBeenCalledWith(0, { guidance: "Prefer focused browser proof." });

    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /gemma-4-31b-it/i })).not.toBeInTheDocument();

    const frontendModelPicker = screen.getByRole("button", { name: "Default model for Frontend" });
    expect(frontendModelPicker).toHaveTextContent("gpt-5");

    fireEvent.click(frontendModelPicker);
    fireEvent.change(await screen.findByPlaceholderText("Search guild models..."), {
      target: { value: "gemma" },
    });
    fireEvent.click(await screen.findByRole("option", { name: /gemma-4-31b-it/i }));

    expect(onPatch).toHaveBeenCalledWith(0, { default_model: "google/gemma-4-31b-it" });
  });

  it("keeps a saved model visible when it is no longer in the live catalog", () => {
    render(
      <TaskRoutingSection
        headings={[{ name: "Verifier", default_model: "custom/model-x" }]}
        modelOptions={["openai/gpt-5"]}
        onAdd={vi.fn()}
        onPatch={vi.fn()}
        onRemove={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "Default model for Verifier" })).toHaveTextContent("model-x");
  });

  it("shows a plain empty state instead of pointing users at a symbol button", () => {
    render(
      <TaskRoutingSection
        headings={[]}
        modelOptions={["openai/gpt-5"]}
        onAdd={vi.fn()}
        onPatch={vi.fn()}
        onRemove={vi.fn()}
      />,
    );

    expect(screen.getByText("No guild presets configured. Add a preset to start.")).toBeInTheDocument();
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
});
