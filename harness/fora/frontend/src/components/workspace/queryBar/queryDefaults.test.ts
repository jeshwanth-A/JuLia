import { afterEach, describe, expect, it } from "vitest";

import {
  QUERY_DEFAULT_THINKING_STORAGE_KEY,
  QUERY_FAVORITE_MODELS_STORAGE_KEY,
  QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY,
  nextFavoriteModel,
  orderModelsWithFavorites,
  readFavoriteModels,
  readQueryDefaultThinkingForModel,
  thinkingDefaultForModel,
  toggleFavoriteModel,
  writeQueryDefaultThinkingForModel,
} from "./queryDefaults";

describe("queryDefaults favorites and per-model thinking", () => {
  afterEach(() => {
    window.localStorage.removeItem(QUERY_DEFAULT_THINKING_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_FAVORITE_MODELS_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY);
  });

  it("stores thinking defaults per model and falls back to the global default only when none are set", () => {
    window.localStorage.setItem(QUERY_DEFAULT_THINKING_STORAGE_KEY, "medium");
    expect(readQueryDefaultThinkingForModel("openai/gpt-5")).toBe("medium");

    writeQueryDefaultThinkingForModel("openai/gpt-5", "high");
    expect(readQueryDefaultThinkingForModel("openai/gpt-5")).toBe("high");
    expect(readQueryDefaultThinkingForModel("openai/gpt-5-mini")).toBeNull();
    expect(thinkingDefaultForModel("openai/gpt-5-mini", { "openai/gpt-5": "high" }, "medium")).toBeNull();
  });

  it("keeps favorites unique, pinned to the top, and cycles through available ones", () => {
    expect(toggleFavoriteModel("openai/gpt-5-mini")).toEqual(["openai/gpt-5-mini"]);
    expect(toggleFavoriteModel("openai/gpt-5")).toEqual(["openai/gpt-5-mini", "openai/gpt-5"]);
    expect(readFavoriteModels()).toEqual(["openai/gpt-5-mini", "openai/gpt-5"]);

    expect(orderModelsWithFavorites(
      ["openai/gpt-5", "openai/gpt-5-mini", "openai/gpt-5.5"],
      ["openai/gpt-5-mini", "missing", "openai/gpt-5"],
    )).toEqual(["openai/gpt-5-mini", "openai/gpt-5", "openai/gpt-5.5"]);

    expect(nextFavoriteModel("openai/gpt-5", ["openai/gpt-5-mini", "openai/gpt-5"], ["openai/gpt-5", "openai/gpt-5-mini"])).toBe("openai/gpt-5-mini");
    expect(nextFavoriteModel("openai/gpt-5.5", ["openai/gpt-5-mini", "openai/gpt-5"], ["openai/gpt-5", "openai/gpt-5-mini"])).toBe("openai/gpt-5-mini");
    expect(nextFavoriteModel("openai/gpt-5-mini", ["openai/gpt-5-mini"], ["openai/gpt-5", "openai/gpt-5-mini"])).toBeNull();
  });
});
