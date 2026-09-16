import { describe, expect, it } from "vitest";

import path from "node:path";

import {
  baseNextConfig,
  DEV_WATCH_IGNORES,
  OPENCODE_SDK_CLIENT,
  applyDevWatchIgnores,
  applyOpencodeSdkAlias,
} from "../../next.config";

describe("next dev watch ignores", () => {
  it("ignores browser smoke artifacts during frontend dev", () => {
    const existingIgnore = "**/node_modules/**";
    const config = applyDevWatchIgnores({ watchOptions: { ignored: ["", /node_modules/, existingIgnore] } }, true);

    expect(config.watchOptions?.ignored).toEqual([
      existingIgnore,
      ...DEV_WATCH_IGNORES,
    ]);
  });

  it("leaves production webpack watch options unchanged", () => {
    const config = { watchOptions: { ignored: /node_modules/ } };

    expect(applyDevWatchIgnores(config, false)).toBe(config);
    expect(config.watchOptions.ignored).toEqual(/node_modules/);
  });

  it("wires the dev ignore helper into Next's webpack config", () => {
    const webpackConfig = baseNextConfig.webpack;
    expect(typeof webpackConfig).toBe("function");

    const result = webpackConfig?.({} as never, { dev: true } as never);

    expect(result?.watchOptions?.ignored).toEqual([...DEV_WATCH_IGNORES]);
  });
});

describe("OpenCode SDK webpack alias", () => {
  it("points @opencode/sdk/client at the engine HTTP client", () => {
    expect(OPENCODE_SDK_CLIENT).toBe(
      path.resolve(process.cwd(), "../../../engine/opencode/sdk/client.ts"),
    );

    const config = applyOpencodeSdkAlias({ resolve: { alias: { "@": "./src" } } });

    expect(config.resolve?.alias).toEqual({
      "@": "./src",
      "@opencode/sdk/client": OPENCODE_SDK_CLIENT,
      "@opencode/sdk": OPENCODE_SDK_CLIENT,
    });
  });

  it("traces files from the JuLia repo root so the engine SDK is in range", () => {
    expect(baseNextConfig.outputFileTracingRoot).toBe(path.resolve(process.cwd(), "../../.."));
  });
});
