import { describe, expect, it } from "vitest";

import {
  enrichModelReasoningVariants,
  pickPreferredVariant,
  reasoningEffortsForModelId,
} from "@/hooks/opencode/openCodeProviderUtils";
import type { Model } from "@/types/opencode";

function baseModel(id: string, providerID = "cliproxyapi"): Model {
  return {
    id,
    providerID,
    name: id,
    api: { id, npm: "@ai-sdk/openai-compatible", url: "http://127.0.0.1:8317/v1" },
  } as Model;
}

describe("enrichModelReasoningVariants", () => {
  it("adds low/medium/high for grok-4.5 when engine omits variants", () => {
    const enriched = enrichModelReasoningVariants(baseModel("grok-4.5"));
    expect(Object.keys(enriched.variants ?? {})).toEqual(["low", "medium", "high"]);
    expect(enriched.variants?.high).toEqual({ reasoningEffort: "high" });
  });

  it("adds Claude thinking levels for CLIProxy Claude models", () => {
    const enriched = enrichModelReasoningVariants(baseModel("claude-opus-4-6-thinking"));
    expect(Object.keys(enriched.variants ?? {})).toEqual(["low", "medium", "high", "xhigh"]);
    expect(enriched.variants?.high).toEqual({ reasoningEffort: "high" });
  });

  it("adds Gemini minimal..high for CLIProxy flash models", () => {
    const enriched = enrichModelReasoningVariants(baseModel("gemini-3.6-flash-high"));
    expect(Object.keys(enriched.variants ?? {})).toEqual(["minimal", "low", "medium", "high"]);
  });

  it("adds GPT xhigh menu for CLIProxy GPT models", () => {
    const enriched = enrichModelReasoningVariants(baseModel("gpt-5.5"));
    expect(Object.keys(enriched.variants ?? {})).toEqual(["low", "medium", "high", "xhigh"]);
  });

  it("does not overwrite existing variants", () => {
    const model = {
      ...baseModel("grok-4.5"),
      variants: { low: { reasoningEffort: "low" } },
    } as Model;
    expect(enrichModelReasoningVariants(model).variants).toEqual({
      low: { reasoningEffort: "low" },
    });
  });

  it("skips media models", () => {
    const enriched = enrichModelReasoningVariants(baseModel("grok-imagine-image"));
    expect(enriched.variants).toBeUndefined();
  });

  it("prefers the global default variant (medium) when present", () => {
    // JULIA_DEFAULT_VARIANT is "medium"; then high/xhigh/low.
    expect(pickPreferredVariant(["low", "medium", "high"], "")).toBe("medium");
    expect(pickPreferredVariant(["low", "high"], "")).toBe("high");
  });
});

describe("reasoningEffortsForModelId", () => {
  it("exposes OpenRouter ox-alpha thinking levels for parent/child availability", () => {
    expect(reasoningEffortsForModelId("openrouter/stealth/ox-alpha")).toEqual([
      "low",
      "medium",
      "high",
      "max",
    ]);
  });
});
