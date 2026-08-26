import { describe, expect, it } from "vitest";

import { createOpencodeClient } from "@opencode/sdk/client";

describe("@opencode/sdk/client", () => {
  it("resolves the OpenCode HTTP client used by the workspace runtime", () => {
    expect(typeof createOpencodeClient).toBe("function");

    const client = createOpencodeClient({ baseUrl: "http://127.0.0.1:4096" });

    expect(client.session).toEqual(
      expect.objectContaining({
        list: expect.any(Function),
        create: expect.any(Function),
        promptAsync: expect.any(Function),
      }),
    );
  });
});
