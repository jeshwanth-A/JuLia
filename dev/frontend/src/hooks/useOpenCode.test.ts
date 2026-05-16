import { afterEach, describe, expect, it, vi } from "vitest";

const createOpencodeClientMock = vi.hoisted(() => vi.fn((config: unknown) => ({ config })));
const fetchApiMock = vi.hoisted(() => vi.fn());

vi.mock("@opencode/sdk/client", () => ({
  createOpencodeClient: createOpencodeClientMock,
}));

vi.mock("@/lib/api", () => ({
  fetchApi: fetchApiMock,
  getApiBaseUrl: () => "http://api.test",
}));

import { createClient } from "./useOpenCode";

describe("createClient", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    createOpencodeClientMock.mockClear();
  });

  it("uses the authenticated backend proxy instead of a legacy direct engine env URL", () => {
    vi.stubEnv("NEXT_PUBLIC_OPENCODE_URL", "http://127.0.0.1:4100");

    createClient({ directory: "C:\\workspace" });

    expect(createOpencodeClientMock).toHaveBeenCalledWith(
      expect.objectContaining({
        baseUrl: "http://api.test/api/runtime/opencode",
        directory: undefined,
        fetch: fetchApiMock,
      }),
    );
  });

  it("keeps backend proxy env URLs on the configured API origin", () => {
    vi.stubEnv("NEXT_PUBLIC_OPENCODE_URL", "http://localhost:8000/api/runtime/opencode");

    createClient({ directory: "C:\\workspace" });

    expect(createOpencodeClientMock).toHaveBeenCalledWith(
      expect.objectContaining({
        baseUrl: "http://api.test/api/runtime/opencode",
        directory: undefined,
        fetch: fetchApiMock,
      }),
    );
  });

  it("preserves an explicit direct engine URL for isolated callers", () => {
    createClient({ baseUrl: "http://localhost:4096/" });

    expect(createOpencodeClientMock).toHaveBeenCalledWith({
      baseUrl: "http://localhost:4096",
      directory: undefined,
    });
  });
});
