import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/components/layout/AppHeader", () => ({
  AppHeader: ({ title }: { title: string }) => <div>{title}</div>,
}));

vi.mock("@/hooks/useGlobalShortcuts", () => ({
  useGlobalShortcuts: () => {},
}));

vi.mock("@/hooks/useKeyboardScroll", () => ({
  useKeyboardScroll: () => {},
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  cancelSubscription: vi.fn(),
  getAgentBudget: vi.fn(),
  getCurrentUser: vi.fn(),
  getSubscriptionStatus: vi.fn(),
  startSubscription: vi.fn(),
}));

import * as api from "@/lib/api";

import AccountPage from "./page";

describe("AccountPage", () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue({
      user: {
        id: "buyer_phase10",
        name: "Phase 10 Buyer",
        email: "buyer@example.com",
        roles: ["buyer"],
        is_admin: false,
        is_seller: false,
      },
    } as never);
    vi.mocked(api.getSubscriptionStatus).mockResolvedValue({
      plan_id: "free",
      status: "inactive",
      purchased_plugin_ids: ["phase10-release-tool"],
    } as never);
    vi.mocked(api.getAgentBudget).mockResolvedValue({
      budget_spent_usd: 12.5,
      budget_total_usd: 50,
      gpu_minutes: 38,
      tokens_used: 42000,
    } as never);
    vi.mocked(api.startSubscription).mockResolvedValue({
      plan_id: "pro",
      status: "pending",
      purchased_plugin_ids: ["phase10-release-tool"],
      checkout_url: "https://checkout.example.com/pro",
    } as never);
  });

  it("renders account shell data and starts subscription checkout", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    render(<AccountPage />);

    expect(await screen.findByText("Phase 10 Buyer")).toBeInTheDocument();
    expect(screen.getByText("phase10-release-tool")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Upgrade to Pro" }));

    await waitFor(() => {
      expect(api.startSubscription).toHaveBeenCalledWith("pro");
    });
    expect(openSpy).toHaveBeenCalledWith(
      "https://checkout.example.com/pro",
      "_blank",
      "noopener,noreferrer",
    );
  });
});
