import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Set desktop mode BEFORE importing api module (env vars are read at module load).
process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";

import {
  getAgentWebSocketUrl,
  getAccountProfile,
  getCurrentUser,
  getSubscriptionStatus,
  logoutAuth,
} from "./api";

describe("api module in desktop mode", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("getCurrentUser returns synthetic local owner", async () => {
    const result = await getCurrentUser();

    expect(result.user).toBeDefined();
    expect(result.user.id).toBe("local-owner");
    expect(result.user.email).toBe("owner@forge.local");
    expect(result.user.name).toBe("Forge User");
    expect(result.user.roles).toEqual(["admin", "buyer"]);
    expect(result.user.is_admin).toBe(true);
    expect(result.user.is_seller).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("getAccountProfile returns synthetic desktop profile", async () => {
    const result = await getAccountProfile();

    expect(result.user_id).toBe("local-owner");
    expect(result.email).toBe("owner@forge.local");
    expect(result.forge_name).toBe("Forge User");
    expect(result.username).toBe("forge-user");
    expect(result.plan_tier).toBe("desktop");
    expect(result.needs_forge_name).toBe(false);
    expect(result.is_admin).toBe(true);
    expect(result.is_seller).toBe(false);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("getSubscriptionStatus returns synthetic desktop subscription", async () => {
    const result = await getSubscriptionStatus();

    expect(result.user_id).toBe("local-owner");
    expect(result.plan_id).toBe("desktop");
    expect(result.status).toBe("active");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("logoutAuth is a no-op", async () => {
    const result = await logoutAuth();

    expect(result.logged_out).toBe(true);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("getAgentWebSocketUrl does not include dev_bypass param", async () => {
    const url = await getAgentWebSocketUrl();

    expect(url).not.toContain("dev_bypass");
    expect(url).toContain("forge_runtime_mode=publish");
    expect(url).toContain("/ws/agent");
    expect(fetch).not.toHaveBeenCalled();
  });
});
