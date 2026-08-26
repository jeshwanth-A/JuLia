import { describe, expect, it } from "vitest";

import { forgeIconMetadata, metadata } from "./appMetadata";

describe("app metadata", () => {
  it("advertises the static Forge SVG icon for browser boot", () => {
    expect(forgeIconMetadata).toEqual({
      icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
      shortcut: [{ url: "/icon.svg", type: "image/svg+xml" }],
    });
    expect(metadata.icons).toBe(forgeIconMetadata);
  });
});
