import path from "node:path";

import { defineConfig } from "vitest/config";

export default defineConfig({
  esbuild: {
    jsx: "automatic",
    jsxImportSource: "react",
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
      "@opencode/sdk/client": path.resolve(__dirname, "../../../engine/opencode/sdk/client.ts"),
      "@opencode/sdk": path.resolve(__dirname, "../../../engine/opencode/sdk/client.ts"),
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    setupFiles: "./src/test/setup.ts",
    testTimeout: 10000,
    coverage: {
      provider: "v8",
      reporter: ["text", "html"],
      include: ["src/**/*.{ts,tsx}", "middleware.ts"],
      exclude: [
        "src/**/*.test.{ts,tsx}",
        "src/test/**",
        "src/lib/generated/**",
        "src/types/**",
      ],
      thresholds: {
        branches: 64,
        functions: 50,
        lines: 40,
        statements: 40,
      },
    },
  },
});
