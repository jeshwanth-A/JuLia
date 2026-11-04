import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

interface WindowLocationOverrides {
  hostname?: string;
  port?: string;
  protocol?: string;
}

function setWindowLocation(pathname: string, search = "", hash = "", overrides: WindowLocationOverrides = {}) {
  const assign = vi.fn();
  const protocol = overrides.protocol ?? "http:";
  const hostname = overrides.hostname ?? "localhost";
  const port = overrides.port ?? "3000";
  const host = port ? `${hostname}:${port}` : hostname;
  Object.defineProperty(window, "location", {
    configurable: true,
    value: {
      ...window.location,
      href: `${protocol}//${host}${pathname}${search}${hash}`,
      origin: `${protocol}//${host}`,
      protocol,
      host,
      hostname,
      port,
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
    vi.unstubAllEnvs();
    vi.useRealTimers();
    window.localStorage.clear();
    document.cookie = "julia_dev_bypass=; Path=/; Max-Age=0; SameSite=Lax";
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("normalizes localhost API and websocket bases to IPv4 loopback on local browser routes", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://localhost:8000");
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "ws://localhost:8000");
    setWindowLocation("/workspace");

    const { getAgentWebSocketUrl, getApiBaseUrl } = await import("./api");

    expect(getApiBaseUrl()).toBe("http://127.0.0.1:8000");
    const socketUrl = new URL(await getAgentWebSocketUrl());
    expect(socketUrl.origin).toBe("ws://127.0.0.1:8000");
    expect(socketUrl.pathname).toBe("/ws/agent");
  });

  it("falls back from the E2E mock API origin during normal local workspace boot", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:4100");
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "ws://127.0.0.1:4100");
    setWindowLocation("/workspace", "", "", { hostname: "127.0.0.1", port: "3000" });

    const { getAgentWebSocketUrl, getApiBaseUrl } = await import("./api");

    expect(getApiBaseUrl()).toBe("http://127.0.0.1:8000");
    const socketUrl = new URL(await getAgentWebSocketUrl());
    expect(socketUrl.origin).toBe("ws://127.0.0.1:8000");
    expect(socketUrl.pathname).toBe("/ws/agent");
  });

  it("keeps the E2E mock API origin when the app is running on the E2E port", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "http://127.0.0.1:4100");
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "ws://127.0.0.1:4100");
    setWindowLocation("/workspace", "", "", { hostname: "127.0.0.1", port: "3100" });

    const { getAgentWebSocketUrl, getApiBaseUrl } = await import("./api");

    expect(getApiBaseUrl()).toBe("http://127.0.0.1:4100");
    const socketUrl = new URL(await getAgentWebSocketUrl());
    expect(socketUrl.origin).toBe("ws://127.0.0.1:4100");
    expect(socketUrl.pathname).toBe("/ws/agent");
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
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "false";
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

  it("adds local dev bypass headers on protected localhost routes without auth refresh noise", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    setWindowLocation("/workspace");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const { request } = await import("./api");

    await expect(request("/api/settings")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("X-Julia-Dev-Bypass")).toBe("developer");
    expect(window.localStorage.getItem("julia_dev_bypass")).toBe("developer");
  });

  it("reports a voice failure once with its reason instead of re-sending the recording", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    setWindowLocation("/workspace");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(new Response(JSON.stringify({ detail: "Groq is not reachable." }), { status: 503 }));
    vi.stubGlobal("fetch", fetchMock);

    const { transcribeVoiceAudio } = await import("./api");

    await expect(transcribeVoiceAudio({ audio: "AAAA", mime: "audio/webm" })).rejects.toThrow("Groq is not reachable.");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not retry aborted requests", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    setWindowLocation("/workspace");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValue(new DOMException("The operation was aborted.", "AbortError"));
    vi.stubGlobal("fetch", fetchMock);

    const { request } = await import("./api");

    await expect(request("/api/settings")).rejects.toThrow("aborted");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("times out stalled shared settings requests and clears the in-flight cache", async () => {
    vi.useFakeTimers();
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    setWindowLocation("/workspace");
    const fetchMock = vi.fn<typeof fetch>().mockImplementation((_input, init) => (
      new Promise<Response>((_resolve, reject) => {
        const signal = init?.signal;
        signal?.addEventListener("abort", () => {
          reject(new DOMException("The operation was aborted.", "AbortError"));
        });
      })
    ));
    vi.stubGlobal("fetch", fetchMock);

    const { getSettings } = await import("./api");

    const first = getSettings();
    const firstExpectation = expect(first).rejects.toThrow("reopen this panel to retry");
    await vi.advanceTimersByTimeAsync(8000);
    await firstExpectation;

    const second = getSettings();
    const secondExpectation = expect(second).rejects.toThrow("reopen this panel to retry");
    await vi.advanceTimersByTimeAsync(8000);
    await secondExpectation;
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("filters tools by backend authority metadata before falling back to legacy heuristics", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    setWindowLocation("/workspace");
    const tools = [
      {
        id: "generate_image",
        name: "generate_image",
        description: "Generate a vision asset.",
        category: "vision",
        tool_type: "vision",
        interaction_type: "configure",
        enabled: true,
        requires_model: false,
        parameters: {},
        schema: { type: "object", properties: {} },
        authority_class: "forge_domain",
        ui_visibility: "visible",
        prompt_visibility: "visible",
        risk_level: "routine",
        replacement_target: null,
        deprecation_target: null,
        source_owner: "forge",
      },
      {
        id: "list_files",
        name: "list_files",
        description: "Legacy file list.",
        category: "agent",
        tool_type: "system",
        interaction_type: "toggle",
        enabled: true,
        requires_model: false,
        parameters: {},
        schema: { type: "object", properties: {} },
        authority_class: "compatibility_hidden",
        ui_visibility: "hidden",
        prompt_visibility: "hidden",
        risk_level: "compatibility",
        replacement_target: "list_files_v2",
        deprecation_target: null,
        source_owner: "forge",
      },
    ];
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockImplementation(async () => new Response(JSON.stringify({ tools }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const { listTools } = await import("./api");

    await expect(listTools()).resolves.toMatchObject({
      tools: [{ id: "generate_image", authority_class: "forge_domain" }],
    });
    await expect(listTools({ includeHidden: true })).resolves.toMatchObject({
      tools: [
        { id: "generate_image" },
        { id: "list_files", authority_class: "compatibility_hidden" },
      ],
    });
  });
});
