import { describe, expect, it } from "vitest";

import {
  enrichModelReasoningVariants,
  pickPreferredVariant,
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

  it("does not overwrite existing variants", () => {
    const model = {
      ...baseModel("grok-4.5"),
      variants: { low: { reasoningEffort: "low" } },
    } as Model;
    expect(enrichModelReasoningVariants(model).variants).toEqual({
      low: { reasoningEffort: "low" },
    });
  });

  it("prefers high when selecting a default variant", () => {
    expect(pickPreferredVariant(["low", "medium", "high"], "")).toBe("high");
  });
});
