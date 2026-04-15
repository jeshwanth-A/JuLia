import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { middleware } from "../middleware";

function buildRequest(pathname: string, cookie = ""): NextRequest {
  return new NextRequest(`http://localhost${pathname}`, {
    headers: cookie ? { cookie } : undefined,
  });
}

describe("middleware auth validation", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("preserves the session when token validation is unavailable", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new Error("auth unavailable"));

    const response = await middleware(
      buildRequest("/workspace", "julia_access_token=access-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("fails open when token validation returns a backend error for protected routes", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 500,
    } as Response);

    const response = await middleware(
      buildRequest("/workspace", "julia_access_token=access-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("keeps role-gated routes attached to the current session when live validation is unavailable", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new Error("auth unavailable"));

    const validatedAt = Math.floor(Date.now() / 1000);
    const response = await middleware(
      buildRequest(
        "/admin/monitor",
        `julia_access_token=access-token;julia_refresh_token=refresh-token;julia_token_validated_at=access-token:${validatedAt}`,
      ),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("fails open on role-gated routes when auth validation returns a 5xx response", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 503,
    } as Response);

    const validatedAt = Math.floor(Date.now() / 1000);
    const response = await middleware(
      buildRequest(
        "/admin/monitor",
        `julia_access_token=access-token;julia_refresh_token=refresh-token;julia_token_validated_at=access-token:${validatedAt}`,
      ),
    );

    expect(fetch).toHaveBeenCalledTimes(1);
    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("allows authenticated buyers onto seller onboarding before they gain seller role", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        user: {
          roles: ["buyer"],
          is_admin: false,
          is_seller: false,
        },
      }),
    } as Response);

    const response = await middleware(
      buildRequest("/seller/onboarding", "julia_access_token=access-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });
});
