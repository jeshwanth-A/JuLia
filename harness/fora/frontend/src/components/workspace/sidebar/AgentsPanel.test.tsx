import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// ─── Mock useAgents ───────────────────────────────────────────────────────────

const spawnAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const updateAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const deleteAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const enableAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const disableAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const switchAgentMock = vi.hoisted(() => vi.fn(async () => {}));
const fetchAgentsMock = vi.hoisted(() => vi.fn(async () => {}));
const fetchAdapterManifestsMock = vi.hoisted(() => vi.fn(async () => {}));
const fetchAdapterSettingsSchemaMock = vi.hoisted(() => vi.fn(async () => null));

const useAgentsMockState = vi.hoisted(() => ({
  agents: [
    {
      agent_id: "agent.react",
      name: "ReAct",
      description: "Primary agent",
      adapter: "react",
      capabilities: { can_manage_files: true, can_manage_visions: false },
      enabled: true,
      metadata: {},
      active: true,
      connection_state: "ok",
      health: { ok: true, status: "ok", connection_state: "ok" },
      status: "enabled",
    },
    {
      agent_id: "agent.other",
      name: "Other",
      description: "",
      adapter: "mystery_adapter",
      capabilities: {},
      enabled: false,
      metadata: {},
      active: false,
      connection_state: "misconfigured",
      health: { ok: false, status: "misconfigured", connection_state: "misconfigured" },
      status: "misconfigured",
    },
  ],
  activeAgentId: "agent.react",
  loading: false,
  error: null,
  fetchAgents: fetchAgentsMock,
  spawnAgent: spawnAgentMock,
  updateAgent: updateAgentMock,
  deleteAgent: deleteAgentMock,
  enableAgent: enableAgentMock,
  disableAgent: disableAgentMock,
  switchAgent: switchAgentMock,
  adapterManifests: [
    {
      adapter_id: "react",
      label: "ReAct",
      mode: "embedded",
      description: "Built-in ReAct adapter",
      settings_schema: {},
      health: { ok: true, status: "ok", connection_state: "ok" },
      connection_state: "ok",
      feature_flags: {},
    },
    {
      adapter_id: "codex",
      label: "Codex",
      mode: "external",
      description: "Codex external brain",
      settings_schema: {
        api_key: { type: "string", secret: true, description: "API key" },
        model: { type: "string", description: "Model", default: "gpt-5.3-codex" },
        reasoning_effort: {
          type: "string",
          description: "Reasoning effort",
          default: "medium",
        },
      },
      health: { ok: true, status: "ok", connection_state: "ok" },
      connection_state: "ok",
      feature_flags: { supports_local_protocol_service: true },
    },
    {
      adapter_id: "reference_external",
      label: "Reference External",
      mode: "external",
      description: "Reference external adapter",
      settings_schema: {
        api_key: { type: "string", secret: true, description: "API key" },
        engine_url: { type: "string", description: "Runtime URL" },
        timeout_seconds: { type: "number", description: "Timeout", default: 18 },
      },
      health: { ok: true, status: "ok", connection_state: "ok" },
      connection_state: "ok",
      feature_flags: {},
    },
  ],
  manifestsLoading: false,
  manifestsError: null,
  fetchAdapterManifests: fetchAdapterManifestsMock,
  fetchAdapterSettingsSchema: fetchAdapterSettingsSchemaMock,
}));

vi.mock("@/hooks/useAgents", () => ({
  useAgents: () => useAgentsMockState,
}));

import { AgentsPanel } from "./AgentsPanel";

// ─── Tests ────────────────────────────────────────────────────────────────────

describe("AgentsPanel", () => {
  beforeEach(() => {
    spawnAgentMock.mockClear();
    updateAgentMock.mockClear();
    deleteAgentMock.mockClear();
    enableAgentMock.mockClear();
    disableAgentMock.mockClear();
    switchAgentMock.mockClear();
    fetchAgentsMock.mockClear();
    fetchAdapterManifestsMock.mockClear();
    fetchAdapterSettingsSchemaMock.mockClear();
    useAgentsMockState.loading = false;
    useAgentsMockState.error = null;
    useAgentsMockState.adapterManifests = [
      {
        adapter_id: "react",
        label: "ReAct",
        mode: "embedded",
        description: "Built-in ReAct adapter",
        settings_schema: {},
        health: { ok: true, status: "ok", connection_state: "ok" },
        connection_state: "ok",
        feature_flags: {},
      },
      {
        adapter_id: "codex",
        label: "Codex",
        mode: "external",
        description: "Codex external brain",
        settings_schema: {
          api_key: { type: "string", secret: true, description: "API key" },
          model: { type: "string", description: "Model", default: "gpt-5.3-codex" },
          reasoning_effort: {
            type: "string",
            description: "Reasoning effort",
            default: "medium",
          },
        },
        health: { ok: true, status: "ok", connection_state: "ok" },
        connection_state: "ok",
        feature_flags: { supports_local_protocol_service: true },
      },
      {
        adapter_id: "reference_external",
        label: "Reference External",
        mode: "external",
        description: "Reference external adapter",
        settings_schema: {
          api_key: { type: "string", secret: true, description: "API key" },
          engine_url: { type: "string", description: "Runtime URL" },
          timeout_seconds: { type: "number", description: "Timeout", default: 18 },
        },
        health: { ok: true, status: "ok", connection_state: "ok" },
        connection_state: "ok",
        feature_flags: {},
      },
    ];
    useAgentsMockState.manifestsLoading = false;
  });

  // ── Adapter dropdown populated from backend manifests ──────────────────────

  it("populates adapter dropdown from backend manifests, not hardcoded list", async () => {
    render(<AgentsPanel />);

    // Open create form
    fireEvent.click(screen.getByTestId("spawn-toggle-btn"));

    await screen.findByTestId("create-agent-form");

    const select = screen.getByTestId("adapter-select") as HTMLSelectElement;
    const options = Array.from(select.options).map(o => o.value);

    expect(options).toContain("react");
    expect(options).toContain("codex");
    expect(options).toContain("reference_external");
    // Must NOT have any option with the legacy hardcoded stub label
    const optionTexts = Array.from(select.options).map(o => o.text);
    expect(optionTexts.join(" ")).not.toContain("fallback stub");
  });

  // ── Health badge reflects connection_state ─────────────────────────────────

  it("shows correct health badge for each agent connection_state", () => {
    render(<AgentsPanel />);

    const reactCard = screen.getByTestId("agent-card-agent.react");
    const okBadge = reactCard.querySelector("[data-testid='health-badge']") as HTMLElement;
    expect(okBadge.dataset.connectionState).toBe("ok");

    const otherCard = screen.getByTestId("agent-card-agent.other");
    const badBadge = otherCard.querySelector("[data-testid='health-badge']") as HTMLElement;
    expect(badBadge.dataset.connectionState).toBe("misconfigured");
  });

  // ── Edit form submits via updateAgent (PATCH), not spawnAgent (POST) ────────

  it("edit form calls updateAgent and not spawnAgent on save", async () => {
    fetchAdapterSettingsSchemaMock.mockResolvedValue(null);
    render(<AgentsPanel />);

    // Open edit form for agent.react
    fireEvent.click(screen.getByTestId("edit-btn-agent.react"));
    await screen.findByTestId("agent-edit-form");

    // Change name
    const nameInput = screen.getAllByPlaceholderText("Agent name")[0] as HTMLInputElement;
    fireEvent.change(nameInput, { target: { value: "ReAct Renamed" } });

    // Save
    fireEvent.click(screen.getByTestId("edit-save-btn"));

    await waitFor(() => {
      expect(updateAgentMock).toHaveBeenCalledOnce();
      expect(updateAgentMock).toHaveBeenCalledWith(
        "agent.react",
        expect.objectContaining({ name: "ReAct Renamed" })
      );
      expect(spawnAgentMock).not.toHaveBeenCalled();
    });
  });

  // ── Secret fields render as password inputs ────────────────────────────────

  it("renders secret adapter settings fields as password inputs", async () => {
    fetchAdapterSettingsSchemaMock.mockResolvedValue({
      adapter_id: "codex",
      settings_schema: {
        api_key: { type: "string" as const, secret: true, description: "API Key" },
        model: { type: "string" as const, description: "Model" },
      },
      secret_fields: ["api_key"],
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
    } as any);

    render(<AgentsPanel />);

    // Open edit for agent.react (adapter = react, will fetch the Codex schema when switching adapter)
    fireEvent.click(screen.getByTestId("edit-btn-agent.react"));
    await screen.findByTestId("agent-edit-form");

    // Switch adapter to codex to trigger schema fetch
    const adapterSelect = screen.getAllByTestId("adapter-select")[0] as HTMLSelectElement;
    fireEvent.change(adapterSelect, { target: { value: "codex" } });

    await waitFor(() => expect(fetchAdapterSettingsSchemaMock).toHaveBeenCalledWith("codex"));

    // api_key field should be a password input
    const apiKeyField = await screen.findByTestId("settings-field-api_key") as HTMLInputElement;
    expect(apiKeyField.type).toBe("password");
    expect(apiKeyField.dataset.secret).toBe("true");

    // model field should render as a normal text input
    const modelField = screen.getByTestId("settings-field-model") as HTMLInputElement;
    expect(modelField.type).toBe("text");
  });

  // ── Unsupported adapter shows warning badge ────────────────────────────────

  it("shows unsupported adapter warning badge when adapter not in manifest list", () => {
    render(<AgentsPanel />);

    // agent.other has adapter 'mystery_adapter' which is not in manifests
    const otherCard = screen.getByTestId("agent-card-agent.other");
    const badge = otherCard.querySelector("[data-testid='unsupported-adapter-badge']");
    expect(badge).not.toBeNull();
  });

  it("does not show unsupported badge for a known adapter", () => {
    render(<AgentsPanel />);

    const reactCard = screen.getByTestId("agent-card-agent.react");
    const badge = reactCard.querySelector("[data-testid='unsupported-adapter-badge']");
    expect(badge).toBeNull();
  });

  // ── Create agent calls spawnAgent and closes form ─────────────────────────

  it("creating a new agent calls spawnAgent and closes the create form", async () => {
    render(<AgentsPanel />);

    fireEvent.click(screen.getByTestId("spawn-toggle-btn"));
    await screen.findByTestId("create-agent-form");

    const idInput = screen.getByTestId("new-agent-id-input") as HTMLInputElement;
    fireEvent.change(idInput, { target: { value: "agent.new" } });

    fireEvent.click(screen.getByTestId("spawn-btn"));

    await waitFor(() => {
      expect(spawnAgentMock).toHaveBeenCalledOnce();
      expect(spawnAgentMock).toHaveBeenCalledWith(
        expect.objectContaining({ agent_id: "agent.new" })
      );
    });

    // Form should close
    expect(screen.queryByTestId("create-agent-form")).toBeNull();
  });

  it("does not fall back to react when no adapter has been selected", async () => {
    useAgentsMockState.adapterManifests = [];
    render(<AgentsPanel />);

    fireEvent.click(screen.getByTestId("spawn-toggle-btn"));
    await screen.findByTestId("create-agent-form");

    const idInput = screen.getByTestId("new-agent-id-input") as HTMLInputElement;
    fireEvent.change(idInput, { target: { value: "agent.manual" } });
    fireEvent.click(screen.getByTestId("spawn-btn"));

    await waitFor(() => {
      expect(spawnAgentMock).not.toHaveBeenCalled();
      expect(screen.getByText("Choose an adapter before spawning.")).toBeTruthy();
    });
  });

  // ── Lifecycle buttons work independently of edit form ─────────────────────

  it("Switch button calls switchAgent without opening edit form", async () => {
    render(<AgentsPanel />);

    // agent.other is not active, should have a switch button
    fireEvent.click(screen.getByTestId("switch-btn-agent.other"));

    await waitFor(() => {
      expect(switchAgentMock).toHaveBeenCalledWith("agent.other");
    });

    // Edit form should not appear
    expect(screen.queryByTestId("agent-edit-form")).toBeNull();
  });

  it("Enable/Disable toggle calls correct function", async () => {
    render(<AgentsPanel />);

    // agent.react is enabled, so toggle should call disableAgent
    fireEvent.click(screen.getByTestId("toggle-btn-agent.react"));
    await waitFor(() => expect(disableAgentMock).toHaveBeenCalledWith("agent.react"));

    // agent.other is disabled, so toggle should call enableAgent
    fireEvent.click(screen.getByTestId("toggle-btn-agent.other"));
    await waitFor(() => expect(enableAgentMock).toHaveBeenCalledWith("agent.other"));
  });
});
