import { isDesktopMode } from "./desktopMode";

export type ForgeRuntimeMode = "dev" | "publish";

export const FORGE_RUNTIME_MODE_STORAGE_KEY = "forge.runtimeMode";
export const FORGE_RUNTIME_MODE_COOKIE_NAME = "forge_runtime_mode";
export const FORGE_RUNTIME_MODE_CHANGED_EVENT = "forge:runtime-mode-changed";
export const FORGEFORA_SELF_DEV_STORAGE_KEY = "forgefora.selfDev";
export const FORGEFORA_SELF_DEV_COOKIE_NAME = "forgefora_self_dev";
export const FORGEFORA_SELF_DEV_CHANGED_EVENT = "forgefora:self-dev-changed";
export const RUNTIME_MODE_HEADER_NAME = "X-Forge-Runtime-Mode";
export const FORGEFORA_SELF_DEV_HEADER_NAME = "X-Forgefora-Self-Dev";

export const FORGE_RUNTIME_MODE_OPTIONS: Array<{
  value: ForgeRuntimeMode;
  label: string;
}> = [
  { value: "dev", label: "Dev" },
  { value: "publish", label: "Fora" },
];

const VALID_RUNTIME_MODES = new Set<ForgeRuntimeMode>(
  FORGE_RUNTIME_MODE_OPTIONS.map((option) => option.value),
);

export function normalizeRuntimeMode(value: unknown): ForgeRuntimeMode | null {
  const token = String(value ?? "").trim().toLowerCase();
  if (VALID_RUNTIME_MODES.has(token as ForgeRuntimeMode)) {
    return token as ForgeRuntimeMode;
  }
  if (token === "desktop" || token === "production" || token === "production-preview" || token === "prod") {
    return "publish";
  }
  if (token === "forge") {
    return "dev";
  }
  return null;
}

function isTruthyFlag(value: unknown): boolean {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "1" || token === "true" || token === "yes" || token === "on";
}

function isFalseyFlag(value: unknown): boolean {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "0" || token === "false" || token === "no" || token === "off";
}

function isBrowserRuntime(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function cookieValue(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const prefix = `${name}=`;
  for (const chunk of document.cookie.split(";")) {
    const item = chunk.trim();
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length));
    }
  }
  return null;
}

function persistCookie(name: string, value: string): void {
  if (typeof document === "undefined") {
    return;
  }
  document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=2592000; SameSite=Lax`;
}

function clearCookie(name: string): void {
  if (typeof document === "undefined") {
    return;
  }
  document.cookie = `${name}=; Path=/; Max-Age=0; SameSite=Lax`;
}

export function getStaticForgeRuntimeMode(): ForgeRuntimeMode {
  const explicit = normalizeRuntimeMode(process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE);
  if (explicit) {
    return explicit;
  }
  if (isDesktopMode()) {
    return "publish";
  }
  if (isTruthyFlag(process.env.NEXT_PUBLIC_JULIA_DEV_MODE)) {
    return "dev";
  }
  return "dev";
}

export function isRuntimeModeSwitcherEnabled(): boolean {
  const explicit = process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
  if (isFalseyFlag(explicit)) {
    return false;
  }
  if (isTruthyFlag(explicit)) {
    return true;
  }
  const staticMode = getStaticForgeRuntimeMode();
  return staticMode === "dev";
}

export function getActiveForgeRuntimeMode(): ForgeRuntimeMode {
  const staticMode = getStaticForgeRuntimeMode();
  if (!isBrowserRuntime() || !isRuntimeModeSwitcherEnabled()) {
    return staticMode;
  }
  try {
    return (
      normalizeRuntimeMode(window.localStorage.getItem(FORGE_RUNTIME_MODE_STORAGE_KEY)) ??
      normalizeRuntimeMode(cookieValue(FORGE_RUNTIME_MODE_COOKIE_NAME)) ??
      staticMode
    );
  } catch {
    return staticMode;
  }
}

export function setActiveForgeRuntimeMode(mode: ForgeRuntimeMode): ForgeRuntimeMode {
  const normalized = normalizeRuntimeMode(mode) ?? getStaticForgeRuntimeMode();
  if (!isBrowserRuntime()) {
    return normalized;
  }
  try {
    window.localStorage.setItem(FORGE_RUNTIME_MODE_STORAGE_KEY, normalized);
  } catch {
    // Keep the in-memory UI state useful even if storage is blocked.
  }
  persistCookie(FORGE_RUNTIME_MODE_COOKIE_NAME, normalized);
  window.dispatchEvent(
    new CustomEvent(FORGE_RUNTIME_MODE_CHANGED_EVENT, {
      detail: { mode: normalized },
    }),
  );
  return normalized;
}

export function isForgeforaSelfDevEnabled(): boolean {
  if (isTruthyFlag(process.env.NEXT_PUBLIC_FORGEFORA_SELF_DEV)) {
    return true;
  }
  if (!isBrowserRuntime()) {
    return false;
  }
  try {
    const stored = window.localStorage.getItem(FORGEFORA_SELF_DEV_STORAGE_KEY);
    if (stored !== null) {
      return isTruthyFlag(stored);
    }
  } catch {
    // Fall back to cookie state.
  }
  return isTruthyFlag(cookieValue(FORGEFORA_SELF_DEV_COOKIE_NAME));
}

export function setForgeforaSelfDevEnabled(enabled: boolean): boolean {
  if (!isBrowserRuntime()) {
    return enabled;
  }
  try {
    if (enabled) {
      window.localStorage.setItem(FORGEFORA_SELF_DEV_STORAGE_KEY, "true");
    } else {
      window.localStorage.removeItem(FORGEFORA_SELF_DEV_STORAGE_KEY);
    }
  } catch {
    // Cookie state still keeps middleware/API behavior aligned.
  }
  if (enabled) {
    persistCookie(FORGEFORA_SELF_DEV_COOKIE_NAME, "1");
  } else {
    clearCookie(FORGEFORA_SELF_DEV_COOKIE_NAME);
  }
  window.dispatchEvent(
    new CustomEvent(FORGEFORA_SELF_DEV_CHANGED_EVENT, {
      detail: { enabled },
    }),
  );
  return enabled;
}

export function getForgeRuntimeModeLabel(mode: ForgeRuntimeMode): string {
  return FORGE_RUNTIME_MODE_OPTIONS.find((option) => option.value === mode)?.label ?? "Dev";
}

/**
 * Cloud / optional product surfaces in Publish are controlled by the
 * Difference checklist (`publishSurfaces.ts`). Dev always shows them.
 *
 * Prefer `isSurfaceVisible(id)` from publishSurfaces for a specific surface.
 * This coarse helper stays for legacy call sites (header cloud chrome, etc.).
 */
export function shouldShowCloudSurfaces(mode: ForgeRuntimeMode = getActiveForgeRuntimeMode()): boolean {
  if (mode === "dev") {
    return true;
  }
  // Publish: only when at least one optional surface is enabled in Difference.
  // Implemented inline to avoid circular imports with publishSurfaces.
  if (typeof window === "undefined") {
    return false;
  }
  try {
    const raw = window.localStorage.getItem("fora.publishSurfaces.v1");
    if (!raw) {
      return false;
    }
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    return Object.values(parsed).some((value) => value === true);
  } catch {
    return false;
  }
}

export function getRuntimeModeRequestHeaders(): Record<string, string> {
  const mode = getActiveForgeRuntimeMode();
  const headers: Record<string, string> = {
    [RUNTIME_MODE_HEADER_NAME]: mode,
  };
  if (mode === "dev" && isForgeforaSelfDevEnabled()) {
    headers[FORGEFORA_SELF_DEV_HEADER_NAME] = "1";
  }
  return headers;
}

/**
 * Scope browser storage by runtime mode so Dev and Publish never share
 * active project, session bindings, or other workspace selection state.
 */
export function getRuntimeScopedStorageKey(
  baseKey: string,
  mode: ForgeRuntimeMode = getActiveForgeRuntimeMode(),
): string {
  const base = String(baseKey ?? "").trim();
  if (!base) {
    return `forge.runtime:${mode}`;
  }
  return `${base}:${mode}`;
}
