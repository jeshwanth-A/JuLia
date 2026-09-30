import React from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href?: string;
  } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={typeof href === "string" ? href : ""} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  getSellerAnalytics: vi.fn(),
  getSellerFinanceSummary: vi.fn(),
  listSellerNotifications: vi.fn(),
}));

import * as api from "@/lib/api";

import SellerDashboardPageImpl from "./page";
const SellerDashboardPage = SellerDashboardPageImpl as unknown as import("react").ComponentType;

describe("SellerDashboardPage", () => {
  beforeEach(() => {
    vi.mocked(api.getSellerAnalytics).mockResolvedValue({
      listing_count: 3,
      pending_submission_count: 2,
      completed_order_count: 7,
    } as never);
    vi.mocked(api.getSellerFinanceSummary).mockResolvedValue({
      gross_cents: 15400,
      net_cents: 12050,
      available_payout_cents: 7300,
    } as never);
    vi.mocked(api.listSellerNotifications).mockResolvedValue({
      items: [
        {
          id: "notif_phase10",
          title: "Listing review completed",
          body: "Your latest listing is ready for storefront launch.",
        },
      ],
    } as never);
  });

  it("renders seller metrics from the backend finance and analytics contract", async () => {
    render(<SellerDashboardPage />);

    expect(await screen.findByText("$120.50")).toBeInTheDocument();
    expect(screen.getByText("$154.00")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(
      screen.getByText("Your latest listing is ready for storefront launch."),
    ).toBeInTheDocument();
  });
});
