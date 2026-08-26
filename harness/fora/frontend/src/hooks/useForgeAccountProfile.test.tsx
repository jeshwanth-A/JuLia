import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AccountProfile } from "@/lib/api";

import { useForgeAccountProfile } from "./useForgeAccountProfile";

const routerMock = vi.hoisted(() => ({
  replace: vi.fn(),
}));

const navigationState = vi.hoisted(() => ({
  pathname: "/workspace",
  searchParams: new URLSearchParams(),
}));

const getAccountProfileMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
  usePathname: () => navigationState.pathname,
  useSearchParams: () => navigationState.searchParams,
}));

vi.mock("@/lib/api", () => ({
  getAccountProfile: (...args: unknown[]) => getAccountProfileMock(...args),
}));

vi.mock("@/lib/utils", () => ({
  getErrorMessage: (cause: unknown, fallback: string) =>
    cause instanceof Error && cause.message ? cause.message : fallback,
}));

function buildProfile(overrides: Partial<AccountProfile> = {}): AccountProfile {
  return {
    user_id: "user-1",
    email: "user@example.com",
    username: "forge-user",
    forge_name: "forge-user",
    display_name: "Forge User",
    avatar_url: "",
    bio: "",
    member_number: 17,
    member_label: "User 17",
    card_title: "Builder",
    plan_tier: "free",
    storage_used_bytes: 0,
    storage_cap_bytes: 0,
    roles: ["buyer"],
    is_admin: false,
    is_seller: false,
    auth_provider_hints: [],
    forge_name_set_at: "2026-04-01T00:00:00Z",
    needs_forge_name: false,
    username_last_changed_at: null,
    username_can_change_at: null,
    username_change_cooldown_days: 30,
    created_at: "2026-04-01T00:00:00Z",
    updated_at: "2026-04-01T00:00:00Z",
    ...overrides,
  };
}

function Probe({ redirectIfMissing = false }: { redirectIfMissing?: boolean }) {
  const { error, loading, profile, redirecting } = useForgeAccountProfile({ redirectIfMissing });

  return (
    <div>
      <span data-testid="loading">{String(loading)}</span>
      <span data-testid="redirecting">{String(redirecting)}</span>
      <span data-testid="forge-name">{profile?.forge_name ?? ""}</span>
      <span data-testid="error">{error ?? ""}</span>
    </div>
  );
}

describe("useForgeAccountProfile", () => {
  beforeEach(() => {
    routerMock.replace.mockReset();
    getAccountProfileMock.mockReset();
    navigationState.pathname = "/workspace";
    navigationState.searchParams = new URLSearchParams();
  });

  it("redirects protected routes back to login when the profile request is unauthorized", async () => {
    navigationState.searchParams = new URLSearchParams("panel=project-hub");
    getAccountProfileMock.mockRejectedValueOnce(new Error("401 unauthorized"));

    render(<Probe redirectIfMissing />);

    await waitFor(() => {
      expect(routerMock.replace).toHaveBeenCalledWith("/login?next=%2Fworkspace%3Fpanel%3Dproject-hub");
    });

    expect(screen.getByTestId("redirecting")).toHaveTextContent("true");
    expect(screen.getByTestId("error")).toHaveTextContent("");
  });

  it("redirects missing-forge-name users into setup with their original destination", async () => {
    navigationState.searchParams = new URLSearchParams("section=account");
    getAccountProfileMock.mockResolvedValueOnce(buildProfile({ forge_name: "" }));

    render(<Probe redirectIfMissing />);

    await waitFor(() => {
      expect(routerMock.replace).toHaveBeenCalledWith("/forge/setup?next=%2Fworkspace%3Fsection%3Daccount");
    });

    expect(screen.getByTestId("redirecting")).toHaveTextContent("true");
    expect(screen.getByTestId("forge-name")).toHaveTextContent("");
  });
});
