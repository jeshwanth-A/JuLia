import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  getPlatformHealth: vi.fn(),
}));

import * as api from "@/lib/api";

import AdminDashboardPageImpl from "./page";
const AdminDashboardPage = AdminDashboardPageImpl as unknown as import("react").ComponentType;

describe("AdminDashboardPage", () => {
  beforeEach(() => {
    vi.mocked(api.getPlatformHealth).mockResolvedValue({
      submission_backlog: 4,
      abuse_cases: 3,
      payout_failures: 2,
      pending_refunds: 5,
      open_disputes: 1,
      open_review_reports: 6,
    } as never);
  });

  it("renders platform health cards from the release-gate health payload", async () => {
    render(<AdminDashboardPage />);

    expect(await screen.findByText("4")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText("6")).toBeInTheDocument();
  });
});
