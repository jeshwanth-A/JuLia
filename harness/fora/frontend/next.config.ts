import type { NextConfig } from "next";
import { withSentryConfig } from "@sentry/nextjs/config";
import path from "node:path";

type WatchIgnored = unknown;

type WebpackResolveAlias = Record<string, string | false | string[]>;

type WebpackConfigWithWatchOptions = {
  resolve?: {
    alias?: WebpackResolveAlias | Array<{ name: string; alias: string | false | string[] }>;
    [key: string]: unknown;
  };
  watchOptions?: {
    ignored?: WatchIgnored;
    [key: string]: unknown;
  };
  [key: string]: unknown;
};

export const OPENCODE_SDK_CLIENT = path.resolve(
  __dirname,
  "../../../engine/opencode/sdk/client.ts",
);

// Custom distDir names (server-hub uses .next-hub-*) must be ignored or webpack
// watches its own output and recompiles forever — especially on NTFS/fuseblk
// mounts like dual-boot /mnt/data, where the page appears blank/empty.
export const DEV_WATCH_IGNORES = [
  "**/.playwright-cli/**",
  "**/output/**",
  "**/.next/**",
  "**/.next-*/**",
  "**/logs/**",
  "**/*.log",
] as const;

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function mergeWatchIgnores(existing: WatchIgnored | undefined): string[] {
  const current = Array.isArray(existing) ? existing : existing ? [existing] : [];
  return [...current.filter(isNonEmptyString), ...DEV_WATCH_IGNORES];
}

export function applyDevWatchIgnores(
  config: WebpackConfigWithWatchOptions,
  dev: boolean,
): WebpackConfigWithWatchOptions {
  if (!dev) {
    return config;
  }
  config.watchOptions = {
    ...config.watchOptions,
    // Debounce a bit; shared NTFS mounts can flap mtimes.
    aggregateTimeout: 500,
    ignored: mergeWatchIgnores(config.watchOptions?.ignored),
  };
  return config;
}

export function applyOpencodeSdkAlias(
  config: WebpackConfigWithWatchOptions,
): WebpackConfigWithWatchOptions {
  const resolve = (config.resolve ??= {});
  const existing = resolve.alias;
  if (Array.isArray(existing)) {
    resolve.alias = [
      ...existing.filter(
        ({ name }) => name !== "@opencode/sdk/client" && name !== "@opencode/sdk",
      ),
      // Fora only needs the HTTP client. Do not alias the package root to
      // sdk/index.ts — that file pulls in the Node server helper.
      { name: "@opencode/sdk/client", alias: OPENCODE_SDK_CLIENT },
      { name: "@opencode/sdk", alias: OPENCODE_SDK_CLIENT },
    ];
  } else {
    const existingObject: WebpackResolveAlias = existing ?? {};
    resolve.alias = {
      ...existingObject,
      "@opencode/sdk/client": OPENCODE_SDK_CLIENT,
      "@opencode/sdk": OPENCODE_SDK_CLIENT,
    };
  }
  return config;
}

const nextConfig: NextConfig = {
  // Allow side-by-side stacks (server-hub) without fighting over `.next`.
  distDir: process.env.FORGE_NEXT_DIST?.trim() || ".next",
  reactStrictMode: true,
  poweredByHeader: false,
  compress: true,
  devIndicators: false,
  // Frontend lives at harness/fora/frontend; JuLia root is three levels up.
  outputFileTracingRoot: path.resolve(
    __dirname,
    "../../..",
  ),
  experimental: {
    optimizePackageImports: ["@react-three/drei", "@react-three/fiber", "three"],
  },
  webpack: (config, { dev }) => applyDevWatchIgnores(applyOpencodeSdkAlias(config), dev),
};

const nextConfigWithSentry = withSentryConfig(nextConfig, {
  silent: true,
  org: "fora-k6",
  project: "fora-frontend",
  authToken: process.env.SENTRY_AUTH_TOKEN,
  widenClientFileUpload: true,
  sourcemaps: {
    disable: process.env.NODE_ENV !== "production",
  },
});

export { nextConfig as baseNextConfig };
export default nextConfigWithSentry;
