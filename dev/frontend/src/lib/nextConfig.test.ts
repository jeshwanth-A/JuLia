import { describe, expect, it } from "vitest";

import nextConfig, { DEV_WATCH_IGNORES, applyDevWatchIgnores } from "../../next.config";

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
    const webpackConfig = nextConfig.webpack;
    expect(typeof webpackConfig).toBe("function");

    const result = webpackConfig?.({} as never, { dev: true } as never);

    expect(result?.watchOptions?.ignored).toEqual([...DEV_WATCH_IGNORES]);
  });
});
