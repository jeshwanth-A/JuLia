import { describe, expect, test } from "bun:test"
// Importing provider.ts cold trips an import cycle through the server routes; enter from the routes side.
import "../server/routes/provider"
import { Provider } from "./provider"

const model = (id: string, modalities?: { input: string[]; output: string[] }) =>
  ({
    id,
    name: id,
    release_date: "2026-01-01",
    attachment: false,
    reasoning: false,
    temperature: true,
    tool_call: true,
    limit: { context: 1000, output: 1000 },
    options: {},
    ...(modalities ? { modalities } : {}),
  }) as any

describe("fromModelsDevProvider audio default", () => {
  // A models.dev entry with no `modalities` used to throw ReferenceError: providerID is not defined.
  test("model without modalities does not throw and defaults by id", () => {
    const info = Provider.fromModelsDevProvider({
      id: "acme",
      name: "Acme",
      env: [],
      models: { plain: model("plain"), "gemini-x": model("gemini-x") },
    } as any)
    expect(info.models.plain.capabilities.input.audio).toBe(false)
    expect(info.models["gemini-x"].capabilities.input.audio).toBe(true)
  })
  test("cp provider defaults to audio on", () => {
    const info = Provider.fromModelsDevProvider({ id: "cp", name: "cp", env: [], models: { m: model("m") } } as any)
    expect(info.models.m.capabilities.input.audio).toBe(true)
  })
  test("explicit modalities win", () => {
    const info = Provider.fromModelsDevProvider({
      id: "cp",
      name: "cp",
      env: [],
      models: { m: model("m", { input: ["text"], output: ["text"] }) },
    } as any)
    expect(info.models.m.capabilities.input.audio).toBe(false)
  })
})
