import { describe, expect, test } from "bun:test"

import { shouldExposeOpenAIOAuthModel } from "./codex"

describe("CodexAuthPlugin OpenAI OAuth model filtering", () => {
  test("keeps current OpenAI text-generation models from models.dev", () => {
    expect(
      shouldExposeOpenAIOAuthModel("gpt-5.5", {
        id: "gpt-5.5",
        api: { id: "gpt-5.5" },
        capabilities: { output: { text: true } },
      }),
    ).toBe(true)
    expect(
      shouldExposeOpenAIOAuthModel("gpt-5.4-pro", {
        id: "gpt-5.4-pro",
        api: { id: "gpt-5.4-pro" },
        capabilities: { output: { text: true } },
      }),
    ).toBe(true)
    expect(
      shouldExposeOpenAIOAuthModel("gpt-5.3-codex-spark", {
        id: "gpt-5.3-codex-spark",
        api: { id: "gpt-5.3-codex-spark" },
        capabilities: { output: { text: true } },
      }),
    ).toBe(true)
    expect(
      shouldExposeOpenAIOAuthModel("o3", {
        id: "o3",
        api: { id: "o3" },
        capabilities: { output: { text: true } },
      }),
    ).toBe(true)
  })

  test("hides non-chat OpenAI assets from the OAuth chat selector", () => {
    expect(
      shouldExposeOpenAIOAuthModel("gpt-image-1.5", {
        id: "gpt-image-1.5",
        api: { id: "gpt-image-1.5" },
        capabilities: { output: { text: false } },
      }),
    ).toBe(false)
    expect(
      shouldExposeOpenAIOAuthModel("text-embedding-3-large", {
        id: "text-embedding-3-large",
        api: { id: "text-embedding-3-large" },
        capabilities: { output: { text: false } },
      }),
    ).toBe(false)
  })
})
