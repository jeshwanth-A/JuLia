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
    isLoading: false,
    loading: false,
    signIn: vi.fn(async () => ({})),
    signInWithGoogle: vi.fn(async () => {}),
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
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

vi.mock("@/lib/forgeConfig", () => ({
  FORGE_GOOGLE_OAUTH_ENABLED: true,
}));

import * as api from "@/lib/api";

import SettingsPage from "./page";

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
      isLoading: false,
      loading: false,
      signIn: vi.fn(async () => ({})),
      signInWithGoogle: vi.fn(async () => {}),
      signOut: vi.fn(async () => {}),
    });

    vi.mocked(api.getSettings).mockResolvedValue({
      security: { email_otp_on_login: true, signup_email_otp_required: true },
    });
    vi.mocked(api.updateSettings).mockResolvedValue({
      security: { email_otp_on_login: true, signup_email_otp_required: true },
    });
  });

  it("renders only Account, Fora Plus, and About", async () => {
    render(<SettingsPage />);

    expect(await screen.findByText("settings@example.com")).toBeInTheDocument();
    expect(screen.getByText("Fora Plus", { selector: ".settings-section-rail__label" })).toBeInTheDocument();
    expect(screen.getByText("About", { selector: ".settings-section-rail__label" })).toBeInTheDocument();
    expect(screen.getByText("Account", { selector: ".settings-section-rail__label" })).toBeInTheDocument();

    expect(screen.queryByText("Billing & Usage")).not.toBeInTheDocument();
    expect(screen.queryByText("Security & Sessions")).not.toBeInTheDocument();
    expect(screen.queryByText("Seller", { selector: ".settings-section-rail__label" })).not.toBeInTheDocument();
    expect(screen.queryByText("Admin", { selector: ".settings-section-rail__label" })).not.toBeInTheDocument();
  });

  it("shows simple signed-in account with email OTP", async () => {
    render(<SettingsPage />);

    expect(await screen.findByText("settings@example.com")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign out/i })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/Email OTP on/i)).toBeInTheDocument();
    });
  });

  it("shows Fora Plus shelf copy", async () => {
    render(<SettingsPage />);

    fireEvent.click(screen.getByText("Fora Plus", { selector: ".settings-section-rail__label" }));
    expect(await screen.findByText(/\$5\/mo/i)).toBeInTheDocument();
    expect(screen.getByText(/in-app tools \/ apps \/ works shelf/i)).toBeInTheDocument();
  });

  it("shows Google + email OTP when signed out", async () => {
    useAuthMock.mockReturnValue({
      user: null as never,
      isAuthenticated: false,
      isLoading: false,
      loading: false,
      signIn: vi.fn(async () => ({})),
      signInWithGoogle: vi.fn(async () => {}),
      signOut: vi.fn(async () => {}),
    });

    render(<SettingsPage />);

    expect(await screen.findByRole("button", { name: /Continue with Google/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Continue with email OTP/i })).toBeInTheDocument();
  });
});
