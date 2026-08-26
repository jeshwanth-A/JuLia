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
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    vi.unstubAllGlobals();
  });

  it("fails closed on protected routes when token validation is unavailable", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new Error("auth unavailable"));

    const response = await middleware(
      buildRequest("/workspace", "julia_access_token=access-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/login?next=%2Fworkspace");
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("fails closed when token validation returns a backend error for protected routes", async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: false,
      status: 500,
    } as Response);

    const response = await middleware(
      buildRequest("/workspace", "julia_access_token=access-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/login?next=%2Fworkspace");
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("fails closed on role-gated routes when live validation is unavailable", async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new Error("auth unavailable"));

    const validatedAt = Math.floor(Date.now() / 1000);
    const response = await middleware(
      buildRequest(
        "/admin/monitor",
        `julia_access_token=access-token;julia_refresh_token=refresh-token;julia_token_validated_at=access-token:${validatedAt}`,
      ),
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/login?next=%2Fadmin%2Fmonitor");
    expect(response.cookies.get("julia_access_token")).toBeUndefined();
    expect(response.cookies.get("julia_refresh_token")).toBeUndefined();
    expect(response.cookies.get("julia_token_validated_at")?.value).toBe("");
  });

  it("fails closed on role-gated routes when auth validation returns a 5xx response", async () => {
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
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/login?next=%2Fadmin%2Fmonitor");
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

  it("seeds local dev bypass on protected localhost routes before workspace boot", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";

    const response = await middleware(buildRequest("/workspace"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("julia_dev_bypass")?.value).toBe("developer");
  });

  it("allows the public Fora product page without auth", async () => {
    const response = await middleware(buildRequest("/fora"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("middleware desktop mode", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    vi.unstubAllGlobals();
  });

  it("passes through protected routes without auth validation", async () => {
    const response = await middleware(buildRequest("/workspace"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("redirects root path to /workspace", async () => {
    const response = await middleware(buildRequest("/"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/workspace");
  });

  it("redirects /login to /workspace", async () => {
    const response = await middleware(buildRequest("/login"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/workspace");
  });

  it("redirects /signup to /workspace", async () => {
    const response = await middleware(buildRequest("/signup"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/workspace");
  });

  it("does not set dev-bypass cookies", async () => {
    const response = await middleware(buildRequest("/workspace"));

    expect(response.cookies.get("julia_dev_bypass")).toBeUndefined();
  });

  it("does not validate tokens", async () => {
    const response = await middleware(
      buildRequest("/workspace", "julia_access_token=some-token;julia_refresh_token=refresh-token"),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("passes through /settings without auth", async () => {
    const response = await middleware(buildRequest("/settings"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("passes through /projects without auth", async () => {
    const response = await middleware(buildRequest("/projects"));

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("middleware publish view", () => {
  beforeEach(() => {
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    vi.unstubAllGlobals();
  });

  it("treats the publish runtime cookie like literal publish mode", async () => {
    const response = await middleware(buildRequest("/login", "forge_runtime_mode=publish"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/workspace");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("normalizes the legacy desktop runtime cookie to publish behavior", async () => {
    const response = await middleware(buildRequest("/", "forge_runtime_mode=desktop"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/workspace");
    expect(fetch).not.toHaveBeenCalled();
  });
});
