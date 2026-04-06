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

vi.mock("@/components/account/RequireForgeName", () => ({
  RequireForgeName: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  getAccountLimits: vi.fn(),
  getAccountProfile: vi.fn(),
  getAccountSessions: vi.fn(),
  revokeAccountSession: vi.fn(),
  updateAccountProfile: vi.fn(),
}));

import * as api from "@/lib/api";

import AccountPage from "./page";

describe("AccountPage", () => {
  beforeEach(() => {
    vi.mocked(api.getAccountProfile).mockResolvedValue({
      user_id: "forge-user-1",
      email: "maker@example.com",
      username: "maker",
      forge_name: "Foundry",
      display_name: "Forge Maker",
      avatar_url: "",
      bio: "",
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
    } as never);
    vi.mocked(api.getAccountLimits).mockResolvedValue({
      plan: { plan_tier: "free" },
      quota_policy: {
        max_storage_bytes: 500 * 1024 * 1024,
        max_upload_bandwidth_day_bytes: 100 * 1024 * 1024,
      },
      upload_policy: {
        max_file_size_bytes: 25 * 1024 * 1024,
      },
      abuse_state: { state: "normal" },
      spend_summary: {},
    } as never);
    vi.mocked(api.getAccountSessions).mockResolvedValue({
      count: 2,
      sessions: [
        {
          id: "session-current",
          provider: "password",
          created_at: "2026-04-01T09:00:00+00:00",
          last_active_at: "2026-04-01T09:10:00+00:00",
        },
        {
          id: "session-older",
          provider: "password",
          created_at: "2026-03-31T09:00:00+00:00",
          last_active_at: "2026-03-31T10:00:00+00:00",
        },
      ],
    } as never);
    vi.mocked(api.updateAccountProfile).mockResolvedValue({
      user_id: "forge-user-1",
      email: "maker@example.com",
      username: "builder",
      forge_name: "Foundry",
      display_name: "Forge Maker",
      avatar_url: "",
      bio: "",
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
      username_last_changed_at: "2026-04-01T10:00:00+00:00",
      username_can_change_at: "2026-05-01T10:00:00+00:00",
      username_change_cooldown_days: 30,
      created_at: "2026-04-01T08:00:00+00:00",
      updated_at: "2026-04-01T10:00:00+00:00",
    } as never);
  });

  it("renders the Forge beta account card, quota messaging, and sessions", async () => {
    render(<AccountPage />);

    expect(await screen.findByText("Forge for Foundry")).toBeInTheDocument();
    expect(screen.getByText("Forge Maker")).toBeInTheDocument();
    expect(screen.getByText("Forge name: Foundry")).toBeInTheDocument();
    expect(screen.getByText("Member #12")).toBeInTheDocument();
    expect(screen.getByText("FREE")).toBeInTheDocument();
    expect(screen.getByText("Email + password")).toBeInTheDocument();
    expect(screen.getByText(/BYOK only/i)).toBeInTheDocument();
    expect(screen.getByText(/12\.0 MB \/ 500\.0 MB/)).toBeInTheDocument();
    expect(screen.getByText(/Most recent session/i)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Revoke" })).toHaveLength(2);
  });

  it("updates the username through the account profile endpoint", async () => {
    render(<AccountPage />);

    expect(await screen.findByText("Forge for Foundry")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByPlaceholderText("New username"), {
      target: { value: "builder" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(api.updateAccountProfile).toHaveBeenCalledWith({ username: "builder" });
    });

    expect(await screen.findByText("Forge for Foundry")).toBeInTheDocument();
    expect(screen.getByText(/Username cooldown active until/i)).toBeInTheDocument();
  });
});
