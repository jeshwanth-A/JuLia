import type { NextConfig } from "next";
import path from "node:path";

type WatchIgnored = unknown;

type WebpackConfigWithWatchOptions = {
  watchOptions?: {
    ignored?: WatchIgnored;
    [key: string]: unknown;
  };
  [key: string]: unknown;
};

export const DEV_WATCH_IGNORES = ["**/.playwright-cli/**", "**/output/**"] as const;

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
    ignored: mergeWatchIgnores(config.watchOptions?.ignored),
  };
  return config;
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  compress: true,
  devIndicators: false,
  outputFileTracingRoot: path.join(process.cwd(), "../.."),
  experimental: {
    optimizePackageImports: ["@react-three/drei", "@react-three/fiber", "three"],
  },
  webpack: (config, { dev }) => applyDevWatchIgnores(config, dev),
};

export default nextConfig;
