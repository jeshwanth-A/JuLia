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
  cancelSubscription: vi.fn(),
  disableDevBypassMode: vi.fn(),
  getAccountLimits: vi.fn(),
  getAccountProfile: vi.fn(),
  getAccountSessions: vi.fn(),
  getAgentBudget: vi.fn(),
  getPlatformHealth: vi.fn(),
  getSellerAnalytics: vi.fn(),
  getSellerFinanceSummary: vi.fn(),
  getSellerOnboarding: vi.fn(),
  getSellerProfile: vi.fn(),
  getSettings: vi.fn(),
  getSubscriptionStatus: vi.fn(),
  getTaxReadiness: vi.fn(),
  listProjects: vi.fn(),
  loadProject: vi.fn(),
  revokeAccountSession: vi.fn(),
  startSubscription: vi.fn(),
  updateAccountProfile: vi.fn(),
  updateSellerProfile: vi.fn(),
  updateSettings: vi.fn(),
}));

import * as api from "@/lib/api";

import SettingsPage from "./page";

function buildAccountProfile(overrides: Record<string, unknown> = {}) {
  return {
    user_id: "forge-user-1",
    email: "maker@example.com",
    username: "maker",
    forge_name: "Foundry",
    display_name: "Forge Maker",
    avatar_url: "",
    bio: "Build tools for teams.",
    member_number: 12,
    member_label: "12",
    card_title: "Forge for Foundry",
    plan_tier: "free",
    storage_used_bytes: 12 * 1024 * 1024,
    storage_cap_bytes: 500 * 1024 * 1024,
    roles: ["buyer"],
    is_admin: false,
    is_seller: false,
    auth_provider_hints: ["password"],
    forge_name_set_at: "2026-04-01T08:30:00+00:00",
    needs_forge_name: false,
    username_last_changed_at: null,
    username_can_change_at: null,
    username_change_cooldown_days: 30,
    created_at: "2026-04-01T08:00:00+00:00",
    updated_at: "2026-04-01T08:00:00+00:00",
    ...overrides,
  } as never;
}

describe("SettingsPage", () => {
  beforeEach(() => {
    useAuthMock.mockReturnValue({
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
    });

    vi.mocked(api.getAccountProfile).mockResolvedValue(buildAccountProfile());
    vi.mocked(api.updateAccountProfile).mockResolvedValue(buildAccountProfile({ username: "builder" }));
    vi.mocked(api.getSettings).mockResolvedValue({
      security: { email_otp_on_login: false, signup_email_otp_required: true },
    });
    vi.mocked(api.updateSettings).mockResolvedValue({
      security: { email_otp_on_login: true, signup_email_otp_required: true },
    });
    vi.mocked(api.getAccountSessions).mockResolvedValue({
      count: 1,
      sessions: [
        {
          id: "session-current",
          provider: "password",
          created_at: "2026-04-01T09:00:00+00:00",
          last_active_at: "2026-04-01T09:10:00+00:00",
        },
      ],
    } as never);
    vi.mocked(api.getSubscriptionStatus).mockResolvedValue({
      user_id: "user-settings",
      plan_id: "pro",
      status: "active",
      provider: "stripe",
      started_at: null,
      current_period_end: null,
      purchased_plugin_ids: [],
    } as never);
    vi.mocked(api.getAgentBudget).mockResolvedValue({
      budget_total_usd: 20,
      budget_remaining_usd: 12,
      budget_spent_usd: 8,
      tokens_used: 12345,
      compute_seconds: 10,
      gpu_minutes: 2,
      approved_actions: 1,
      blocked_actions: 0,
    });
    vi.mocked(api.getAccountLimits).mockResolvedValue({
      plan: { plan_tier: "free" },
      quota_policy: { max_storage_bytes: 500 * 1024 * 1024, max_upload_bandwidth_day_bytes: 100 * 1024 * 1024 },
      upload_policy: { max_file_size_bytes: 25 * 1024 * 1024 },
      abuse_state: {},
      spend_summary: {},
    } as never);
    vi.mocked(api.listProjects).mockResolvedValue({ projects: [] } as never);
    vi.mocked(api.loadProject).mockResolvedValue({ project: { id: "proj-1" } } as never);
    vi.mocked(api.revokeAccountSession).mockResolvedValue({ session_id: "session-current", revoked: true } as never);
    vi.mocked(api.startSubscription).mockResolvedValue({
      user_id: "user-settings",
      plan_id: "pro",
      status: "active",
      provider: "stripe",
      started_at: null,
      current_period_end: null,
      purchased_plugin_ids: [],
    } as never);
    vi.mocked(api.cancelSubscription).mockResolvedValue({
      user_id: "user-settings",
      plan_id: "pro",
      status: "inactive",
      provider: "stripe",
      started_at: null,
      current_period_end: null,
      purchased_plugin_ids: [],
    } as never);
    vi.mocked(api.getSellerProfile).mockResolvedValue({ display_name: "Seller" } as never);
    vi.mocked(api.updateSellerProfile).mockResolvedValue({ display_name: "Seller" } as never);
    vi.mocked(api.getSellerAnalytics).mockResolvedValue({ active_listings_count: 2, pending_reviews_count: 1 } as never);
    vi.mocked(api.getSellerFinanceSummary).mockResolvedValue({ total_earnings_cents: 2000 } as never);
    vi.mocked(api.getSellerOnboarding).mockResolvedValue({ onboarding_status: "active" } as never);
    vi.mocked(api.getTaxReadiness).mockResolvedValue({ ready: true } as never);
    vi.mocked(api.getPlatformHealth).mockResolvedValue({ pending_submissions_count: 4 } as never);
  });

  it("renders the unified section rail and keeps appearance out of settings", async () => {
    render(<SettingsPage />);

    expect(await screen.findByText("Profile Details")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Billing & Usage/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Security & Sessions/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Seller/i })).toBeInTheDocument();
    expect(screen.queryByLabelText("Theme")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Personalization/i })).not.toBeInTheDocument();
  });

  it("persists the login verification toggle from the security section", async () => {
    render(<SettingsPage />);

    fireEvent.click(screen.getByRole("button", { name: /Security & Sessions/i }));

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

  it("shows seller as coming soon for non-seller accounts", async () => {
    render(<SettingsPage />);

    fireEvent.click(screen.getByRole("button", { name: /Seller/i }));

    expect(await screen.findByRole("heading", { name: "Coming soon" })).toBeInTheDocument();
    expect(screen.getByText(/Marketplace onboarding, payouts, listings, and public seller identity will appear here/i)).toBeInTheDocument();
  });

  it("shows admin overview and admin otp control for admins", async () => {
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
    vi.mocked(api.getAccountProfile).mockResolvedValue(buildAccountProfile({ roles: ["admin"], is_admin: true }));

    render(<SettingsPage />);

    expect(await screen.findByRole("button", { name: /Admin/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Security & Sessions/i }));
    expect(await screen.findByRole("checkbox", { name: /Require an email code during signup/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Admin/i }));
    expect(await screen.findByText(/Operational Snapshot/i)).toBeInTheDocument();
  });
});
