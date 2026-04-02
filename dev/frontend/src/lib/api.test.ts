import { beforeEach, describe, expect, it, vi } from "vitest";

function setWindowLocation(pathname: string, search = "", hash = "") {
  const assign = vi.fn();
  Object.defineProperty(window, "location", {
    configurable: true,
    value: {
      ...window.location,
      pathname,
      search,
      hash,
      assign,
    },
  });
  return assign;
}

describe("api auth redirect guardrails", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.unstubAllGlobals();
  });

  it("does not hard-redirect when an authenticated request fails on the login route", async () => {
    const assign = setWindowLocation("/login", "?next=%2Fworkspace");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response("unauthorized", { status: 401 }))
      .mockResolvedValueOnce(new Response("unauthorized", { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);

    const { request } = await import("./api");

    await expect(request("/api/settings")).rejects.toThrow();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(assign).not.toHaveBeenCalled();
  });

  it("redirects protected routes back to login when refresh fails", async () => {
    const assign = setWindowLocation("/workspace");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response("unauthorized", { status: 401 }))
      .mockResolvedValueOnce(new Response("unauthorized", { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);

    const { request } = await import("./api");

    await expect(request("/api/settings")).rejects.toThrow();
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fworkspace");
  });
});
