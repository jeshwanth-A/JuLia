import { describe, expect, test } from "bun:test"
import { variantOptions } from "./chat-variant"

const variants = { low: { reasoningEffort: "low" }, high: { reasoningEffort: "high" } }

describe("variantOptions", () => {
  test("known variant maps to its options", () => {
    expect(variantOptions(variants, "high")).toEqual({ reasoningEffort: "high" })
  })
  test("missing, empty and default are no-ops", () => {
    expect(variantOptions(variants, undefined)).toEqual({})
    expect(variantOptions(variants, "")).toEqual({})
    expect(variantOptions(variants, "default")).toEqual({})
  })
  test("unknown variant or model without variants is ignored", () => {
    expect(variantOptions(variants, "ultra")).toEqual({})
    expect(variantOptions(variants, "toString")).toEqual({})
    expect(variantOptions(undefined, "high")).toEqual({})
  })
})
