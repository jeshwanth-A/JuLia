import { describe, expect, it } from "vitest";

import { resolveSpokenText, sanitizeVisibleText, stripForSpeech } from "./publicText";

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

describe("stripForSpeech", () => {
  it("removes code fences, tables, headings, links, and emphasis", () => {
    const input = [
      "## Summary",
      "",
      "Fixed the **auth bug** in `voice.py`.",
      "",
      "```python",
      "print('never spoken')",
      "```",
      "",
      "| File | Change |",
      "| --- | --- |",
      "| a.py | patched |",
      "",
      "See [the docs](https://example.com/docs).",
    ].join("\n");

    const spoken = stripForSpeech(input);

    expect(spoken).not.toContain("```");
    expect(spoken).not.toContain("|");
    expect(spoken).not.toContain("#");
    expect(spoken).not.toContain("never spoken");
    expect(spoken).not.toContain("https://example.com");
    expect(spoken).toContain("auth bug");
    expect(spoken).toContain("voice.py");
    expect(spoken).toContain("the docs");
  });

  it("cleans LaTeX math expressions into readable spoken text", () => {
    const mathInput = [
      "Here is the workflow:",
      "$$\\text{Design with \\textbf{Figma}} \\longrightarrow \\text{Track & Build in \\textbf{Linear}} \\longrightarrow \\text{Monitor Live Health via \\textbf{Sentry}}$$",
      "The formula is \\( v = \\frac{\\Delta x}{\\Delta t} \\).",
    ].join("\n");

    const spoken = stripForSpeech(mathInput);
    expect(spoken).not.toContain("$$");
    expect(spoken).not.toContain("\\text");
    expect(spoken).not.toContain("\\textbf");
    expect(spoken).not.toContain("\\longrightarrow");
    expect(spoken).toContain("Design with Figma -> Track & Build in Linear -> Monitor Live Health via Sentry");
    expect(spoken).toContain("x / t");
  });
});

describe("resolveSpokenText", () => {
  it("prefers the model digest over the full reply", () => {
    expect(resolveSpokenText("Short digest.", "## Full\ntext")).toBe("Short digest.");
  });

  it("falls back to a stripped reply when the digest is missing", () => {
    const spoken = resolveSpokenText("", "Done: **`a.py`** patched.");
    expect(spoken).toBe("Done: a.py patched.");
  });

  it("cuts the fallback at a sentence boundary under the limit", () => {
    const long = `${"Sentence one. ".repeat(50)}`;
    const spoken = resolveSpokenText("", long, 60);
    expect(spoken.length).toBeLessThanOrEqual(60);
    expect(spoken.endsWith(".")).toBe(true);
  });
});
