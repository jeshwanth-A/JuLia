import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const getAgentBudgetMock = vi.hoisted(() => vi.fn());
const getBrainStatusMock = vi.hoisted(() => vi.fn());
const getMonitorSnapshotMock = vi.hoisted(() => vi.fn());
const getApiBaseUrlMock = vi.hoisted(() => vi.fn(() => "http://127.0.0.1:8000"));
const getActiveForgeRuntimeModeMock = vi.hoisted(() => vi.fn(() => "dev"));
const getDevStackMock = vi.hoisted(() => vi.fn());
const postDevStackMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  getApiBaseUrl: () => getApiBaseUrlMock(),
  getAgentBudget: (...args: unknown[]) => getAgentBudgetMock(...args),
  getBrainStatus: (...args: unknown[]) => getBrainStatusMock(...args),
  getMonitorSnapshot: (...args: unknown[]) => getMonitorSnapshotMock(...args),
  getDevStack: (...args: unknown[]) => getDevStackMock(...args),
  postDevStack: (...args: unknown[]) => postDevStackMock(...args),
}));

vi.mock("@/lib/forgeRuntimeMode", () => ({
  getActiveForgeRuntimeMode: () => getActiveForgeRuntimeModeMock(),
}));

import { MonitorPanel } from "./MonitorPanel";

const snapshot = {
  checked_at: "2026-08-07T00:00:00Z",
  overall: {
    status: "ok",
    readiness: "degraded",
    ready: true,
    service: "forge-api",
    release: "0.1.0",
    environment: "dev",
    mode: "dev",
  },
  app: {
    product: "Fora",
    engine_lineage: "JuLia / Forge",
    release: "0.1.0",
    environment: "dev",
    api_mode: "dev",
    project_root: "C:/JuLia",
    profile_root: "C:/JuLia/user/profiles/local",
    persistence: { status: "degraded", mode: "sqlite", using_supabase: false },
    auth: { status: "ok", mode: "mock" },
    engine: { status: "ok", healthy: true, host: "127.0.0.1", port: 4096 },
    storage: {
      label: "App data (JuLia profile)",
      total_bytes: 12 * 1024 * 1024,
      roots: {
        state: { path: "C:/state", exists: true, bytes: 5 * 1024 * 1024 },
        cache: { path: "C:/cache", exists: true, bytes: 2 * 1024 * 1024 },
        sessions: { path: "C:/sessions", exists: true, bytes: 1 * 1024 * 1024 },
        files: { path: "C:/files", exists: true, bytes: 3 * 1024 * 1024 },
        visions: { path: "C:/visions", exists: true, bytes: 0 },
        logs: { path: "C:/logs", exists: true, bytes: 512 * 1024 },
        packages_installed: { path: "C:/packages", exists: true, bytes: 400 * 1024 },
        profile: { path: "C:/profile", exists: true, bytes: 12 * 1024 * 1024 },
      },
    },
    shell_modes: {
      dev: "Full builder shell",
      publish: "Difference-filtered public shell",
    },
  },
  system: {
    hostname: "jashu-pc",
    disk: {
      total_bytes: 500 * 1024 ** 3,
      used_bytes: 200 * 1024 ** 3,
      free_bytes: 300 * 1024 ** 3,
      used_percent: 40,
      threshold_bytes: 2 * 1024 ** 3,
      status: "ok",
      mount_hint: "C:\\",
    },
    memory: {
      source: "windows",
      total_bytes: 32 * 1024 ** 3,
      available_bytes: 16 * 1024 ** 3,
      used_bytes: 16 * 1024 ** 3,
      percent: 50,
    },
  },
  observability: {
    request_ids: true,
    structured_logs: true,
    metrics_path: "/metrics",
  },
  slo: {
    availability_target_percent: 99.9,
    latency_p95_target_ms: 750,
    error_rate_target_ratio: 0.01,
  },
};

function clickTab(label: string) {
  fireEvent.click(screen.getByText(label, { selector: ".monitor-tabs__label" }));
}

describe("MonitorPanel", () => {
  beforeEach(() => {
    window.localStorage.clear();
    getAgentBudgetMock.mockRejectedValue(new Error("auth"));
    getBrainStatusMock.mockRejectedValue(new Error("missing"));
    getMonitorSnapshotMock.mockResolvedValue(snapshot);
    getDevStackMock.mockResolvedValue({
      agents: [{ id: "forge", title: "Forge" }],
      engines: [{ id: "opencode", title: "OpenCode" }],
      selected: { agent_id: "forge", engine_id: "opencode" },
    });
    postDevStackMock.mockResolvedValue({});
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/runtime/opencode/health")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ status: "ok", healthy: true }),
          };
        }
        return { ok: false, status: 404, json: async () => ({}) };
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("renders tabbed monitor with overview metrics", async () => {
    render(<MonitorPanel />);

    expect(screen.getByRole("heading", { name: "Monitor" })).toBeInTheDocument();
    expect(screen.getByText("Overview", { selector: ".monitor-tabs__label" })).toBeInTheDocument();
    expect(screen.getByText("App", { selector: ".monitor-tabs__label" })).toBeInTheDocument();
    expect(screen.getByText("System", { selector: ".monitor-tabs__label" })).toBeInTheDocument();
    expect(screen.getByText("Signals", { selector: ".monitor-tabs__label" })).toBeInTheDocument();

    await waitFor(() => {
      expect(getMonitorSnapshotMock).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.getByText(/forge-api/i)).toBeInTheDocument();
    });

    expect(screen.getByText("App storage", { selector: ".monitor-metric__label" })).toBeInTheDocument();
    expect(screen.getByText("System disk", { selector: ".monitor-metric__label" })).toBeInTheDocument();
    expect(screen.getByText("System RAM", { selector: ".monitor-metric__label" })).toBeInTheDocument();
    expect(getDevStackMock).toHaveBeenCalled();
    expect(screen.getByRole("region", { name: "Agent and engine stack" })).toBeInTheDocument();
  });

  it("shows app storage roots and shell modes on App tab", async () => {
    render(<MonitorPanel />);

    await waitFor(() => {
      expect(getMonitorSnapshotMock).toHaveBeenCalled();
    });

    clickTab("App");

    expect(await screen.findByText(/App storage \(JuLia \/ Fora data\)/i)).toBeInTheDocument();
    expect(screen.getByText("State")).toBeInTheDocument();
    expect(screen.getByText("Cache")).toBeInTheDocument();
    expect(screen.getByText("Packages installed")).toBeInTheDocument();
    expect(screen.getAllByText("Full builder shell").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Difference-filtered public shell").length).toBeGreaterThan(0);
  });

  it("shows system disk and RAM on System tab", async () => {
    render(<MonitorPanel />);

    await waitFor(() => {
      expect(getMonitorSnapshotMock).toHaveBeenCalled();
    });

    clickTab("System");

    expect(await screen.findByRole("heading", { name: /^System disk$/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^System memory$/i })).toBeInTheDocument();
    expect(screen.getByText("Hostname", { selector: ".monitor-metric__label" })).toBeInTheDocument();
    expect(screen.getAllByText("jashu-pc").length).toBeGreaterThan(0);
    expect(screen.getByText(/what the OS owns/i)).toBeInTheDocument();
  });
});
