import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  applyPreset: vi.fn(),
  cancelSubscription: vi.fn(),
  createPluginCheckout: vi.fn(),
  disablePlugin: vi.fn(),
  enablePlugin: vi.fn(),
  getCurrentUser: vi.fn(),
  getSettings: vi.fn(),
  getSubscriptionStatus: vi.fn(),
  installPlugin: vi.fn(),
  listMarketplacePlugins: vi.fn(),
  listPlugins: vi.fn(),
  logoutAuth: vi.fn(),
  startSubscription: vi.fn(),
  uninstallPlugin: vi.fn(),
  uploadPlugin: vi.fn(),
}));

import * as api from "@/lib/api";

import PluginsPageImpl from "./page";
const PluginsPage = PluginsPageImpl as unknown as import("react").ComponentType;

describe("PluginsPage", () => {
  beforeEach(() => {
    vi.mocked(api.listPlugins).mockResolvedValue({
      plugins: [],
    } as never);
    vi.mocked(api.getSettings).mockResolvedValue({
      plugins: {},
    } as never);
    vi.mocked(api.getCurrentUser).mockResolvedValue({
      user: {
        id: "admin-1",
        email: "admin@example.com",
        name: "Admin",
        roles: ["admin"],
        is_admin: true,
        is_seller: false,
      },
    } as never);
    vi.mocked(api.listMarketplacePlugins).mockResolvedValue({
      items: [
        {
          id: "pro-automation",
          name: "Pro Automation",
          description: "Paid automation workflow for release-gate coverage.",
          author: "Forge",
          type: "tool",
          version: "1.0.0",
          price_cents: 2500,
          currency: "usd",
          installed: false,
        },
      ],
      total: 1,
      page: 1,
    } as never);
    vi.mocked(api.getSubscriptionStatus).mockResolvedValue({
      plan_id: "free",
      status: "inactive",
      purchased_plugin_ids: [],
    } as never);
    vi.mocked(api.createPluginCheckout).mockResolvedValue({
      provider: "stripe",
      status: "pending",
      plugin_id: "pro-automation",
      session_id: "cs_test_phase10",
      checkout_url: "https://checkout.example.com/session",
      amount_cents: 2500,
      currency: "usd",
      order_id: "order_phase10",
    } as never);
  });

  it("starts marketplace checkout from the admin-only marketplace card", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    render(<PluginsPage />);

    expect(await screen.findByText("Pro Automation")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Buy Now" }));

    await waitFor(() => {
      expect(api.createPluginCheckout).toHaveBeenCalledWith("pro-automation");
    });
    expect(openSpy).toHaveBeenCalledWith(
      "https://checkout.example.com/session",
      "_blank",
      "noopener,noreferrer",
    );
  });

  it("shows coming soon to signed-out visitors instead of loading marketplace flows", async () => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(null as never);

    render(<PluginsPage />);

    expect(await screen.findByText("Coming soon")).toBeInTheDocument();
    expect(api.listMarketplacePlugins).not.toHaveBeenCalled();
    expect(api.createPluginCheckout).not.toHaveBeenCalled();
  });
});
