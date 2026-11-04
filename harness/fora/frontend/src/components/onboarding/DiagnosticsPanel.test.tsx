import React from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const fetchApiMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  fetchApi: (...args: unknown[]) => fetchApiMock(...args),
}));

import { DiagnosticsPanel } from "./DiagnosticsPanel";

describe("DiagnosticsPanel", () => {
  beforeEach(() => {
    fetchApiMock.mockReset();
  });

  it("probes through the app's authenticated fetch so a signed-in user reads as signed in", async () => {
    fetchApiMock.mockResolvedValue({ ok: true, status: 200 });

    render(<DiagnosticsPanel />);

    expect(await screen.findByText("Authenticated session detected.")).toBeInTheDocument();
    expect(screen.getByText("All diagnostics passed.")).toBeInTheDocument();
    expect(fetchApiMock.mock.calls.map((call) => call[0])).toEqual([
      "/api/health",
      "/api/auth/me",
      "/api/tools",
    ]);
  });

  it("still reports a logged-out visitor", async () => {
    fetchApiMock.mockImplementation(async (path: string) =>
      path === "/api/health" ? { ok: true, status: 200 } : { ok: false, status: 401 },
    );

    render(<DiagnosticsPanel />);

    expect(
      await screen.findByText("No active session. Login required for workspace routes."),
    ).toBeInTheDocument();
    expect(screen.getByText("Workspace services are protected until login.")).toBeInTheDocument();
  });
});
