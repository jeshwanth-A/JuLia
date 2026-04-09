import { describe, expect, it } from "vitest";

import { sanitizeVisibleText } from "./publicText";

describe("sanitizeVisibleText", () => {
  it("strips plan and internal-note prefixes from visible text", () => {
    const input = [
      "PLAN MODE: queue internal planning",
      "[SYSTEM NOTE] This must stay hidden",
      "[INTERNAL] keep private",
      "Visible result line.",
    ].join("\n");

    expect(sanitizeVisibleText(input)).toBe("Visible result line.");
  });

  it("removes raw reminder tags that survive block stripping", () => {
    const input = "<system-reminder> Keep hidden </system-reminder> Final output";
    expect(sanitizeVisibleText(input)).toBe("Final output");
  });
});
