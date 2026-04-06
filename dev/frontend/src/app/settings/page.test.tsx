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

vi.mock("next/navigation", () => ({
  usePathname: () => "/settings",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/hooks/useGlobalShortcuts", () => ({
  useGlobalShortcuts: () => {},
}));

vi.mock("@/hooks/useKeyboardScroll", () => ({
  useKeyboardScroll: () => {},
}));

vi.mock("@/components/account/RequireForgeName", () => ({
  RequireForgeName: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const useAuthMock = vi.hoisted(() =>
  vi.fn(() => ({
    user: {
      id: "user-settings",
      email: "settings@example.com",
      name: "Settings User",
      roles: ["buyer"],
      is_admin: false,
      is_seller: false,
    },
    isAuthenticated: true,
    loading: false,
    signOut: vi.fn(async () => {}),
  })),
);

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => useAuthMock(),
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  disableDevBypassMode: vi.fn(),
  getCurrentUser: vi.fn(),
  getSettings: vi.fn(),
  getSubscriptionStatus: vi.fn(),
  updateSettings: vi.fn(),
}));

import * as api from "@/lib/api";

import SettingsPage from "./page";

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue({
      user: {
        id: "user-settings",
        email: "settings@example.com",
        name: "Settings User",
        roles: ["buyer"],
        is_admin: false,
        is_seller: false,
      },
    });
    vi.mocked(api.getSettings).mockResolvedValue({
      core: { theme: "julia", font_family: "Cascadia Mono", font_size: 15, accent_color: "#4e9ec7" },
    });
    vi.mocked(api.getSubscriptionStatus).mockResolvedValue({
      user_id: "user-settings",
      plan_id: "pro",
      status: "active",
      provider: "stripe",
      started_at: null,
      current_period_end: null,
      purchased_plugin_ids: [],
    });
    vi.mocked(api.updateSettings).mockResolvedValue({
      core: { theme: "opencode", font_family: "Cascadia Mono", font_size: 15, accent_color: "#4e9ec7" },
    });
  });

  it("sends a patch update after editing a setting", async () => {
    render(<SettingsPage />);

    const input = await screen.findByLabelText("Theme");
    expect(screen.getByRole("option", { name: "Emerald" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "OpenCode" })).not.toBeInTheDocument();
    fireEvent.change(input, { target: { value: "opencode" } });

    await waitFor(() => {
      expect(api.updateSettings).toHaveBeenCalledWith({
        core: { theme: "opencode" },
      });
    });
  });

  it("shows account actions and role-based navigation", async () => {
    render(<SettingsPage />);

    expect(await screen.findByText("Settings User")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open account hub" })).toHaveAttribute("href", "/account");
    expect(screen.getAllByRole("button", { name: "Log out" }).length).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("link", { name: /Become Seller/ }).some((link) => link.getAttribute("href") === "/seller/onboarding"),
    ).toBe(true);
    expect(screen.getByRole("link", { name: /Open Workspace/ })).toHaveAttribute("href", "/workspace");
    expect(screen.getByText(/Role & Navigation/i)).toBeInTheDocument();
  });

  it("switches the left rail to admin destinations for admins", async () => {
    useAuthMock.mockReturnValue({
      user: {
        id: "admin-settings",
        email: "admin@example.com",
        name: "Admin User",
        roles: ["admin"],
        is_admin: true,
        is_seller: false,
      },
      isAuthenticated: true,
      loading: false,
      signOut: vi.fn(async () => {}),
    });

    render(<SettingsPage />);

    expect(await screen.findByRole("link", { name: /Submissions/ })).toHaveAttribute("href", "/admin/submissions");
    expect(screen.queryByRole("link", { name: /Become Seller/ })).not.toBeInTheDocument();
  });

  it("persists the email login verification toggle", async () => {
    render(<SettingsPage />);

    const toggle = await screen.findByRole("checkbox", {
      name: /Verify every login with an email code/i,
    });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(api.updateSettings).toHaveBeenCalledWith({
        security: { email_otp_on_login: true },
      });
    });
  });
});
