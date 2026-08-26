/**
 * Publish/desktop mode detection utility.
 *
 * Single source of truth for checking whether the frontend is running in
 * Forgefora Publish mode (Electron desktop or publish browser-preview).
 *
 * Desktop mode is controlled by the `NEXT_PUBLIC_JULIA_DESKTOP_MODE`
 * environment variable. When `true`, the frontend skips all authentication,
 * hides cloud-only UI (billing, seller, admin, marketplace), and uses
 * synthetic local-owner identity for API calls.
 *
 * This module is intentionally tiny and import-free so it can be used from
 * middleware (Edge Runtime), server components, and client components.
 */

/**
 * Returns `true` when the frontend is running in Forge desktop mode.
 *
 * Desktop mode requires `NEXT_PUBLIC_JULIA_DESKTOP_MODE=true` to be set
 * at build time or in the runtime environment.
 */
export function isDesktopMode(): boolean {
  const staticDesktop = String(process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE ?? "")
    .trim()
    .toLowerCase() === "true";
  if (staticDesktop) return true;

  if (typeof window !== "undefined" && typeof window.localStorage !== "undefined") {
    try {
      const runtimeMode = String(window.localStorage.getItem("forge.runtimeMode") ?? "")
        .trim()
        .toLowerCase();
      return ["publish", "desktop", "production", "production-preview", "prod"].includes(runtimeMode);
    } catch {
      return false;
    }
  }
  return false;
}

export const isPublishMode = isDesktopMode;
