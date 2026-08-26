import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  FORGE_RUNTIME_MODE_CHANGED_EVENT,
  FORGE_RUNTIME_MODE_COOKIE_NAME,
  FORGE_RUNTIME_MODE_OPTIONS,
  FORGE_RUNTIME_MODE_STORAGE_KEY,
  FORGEFORA_SELF_DEV_COOKIE_NAME,
  FORGEFORA_SELF_DEV_STORAGE_KEY,
  getForgeRuntimeModeLabel,
  isForgeforaSelfDevEnabled,
  getActiveForgeRuntimeMode,
  getRuntimeScopedStorageKey,
  getStaticForgeRuntimeMode,
  isRuntimeModeSwitcherEnabled,
  setForgeforaSelfDevEnabled,
  setActiveForgeRuntimeMode,
  shouldShowCloudSurfaces,
} from "./forgeRuntimeMode";

describe("forge runtime mode", () => {
  it("labels the builder view Dev, not Forge", () => {
    expect(FORGE_RUNTIME_MODE_OPTIONS.find((o) => o.value === "dev")?.label).toBe("Dev");
    expect(getForgeRuntimeModeLabel("dev")).toBe("Dev");
  });

  const originalRuntimeMode = process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE;
  const originalModeSwitcher = process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
  const originalDesktopMode = process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
  const originalDevMode = process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
  const originalSelfDev = process.env.NEXT_PUBLIC_FORGEFORA_SELF_DEV;

  beforeEach(() => {
    delete process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE;
    delete process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    delete process.env.NEXT_PUBLIC_FORGEFORA_SELF_DEV;
    window.localStorage.clear();
    document.cookie = `${FORGE_RUNTIME_MODE_COOKIE_NAME}=; Path=/; Max-Age=0`;
    document.cookie = `${FORGEFORA_SELF_DEV_COOKIE_NAME}=; Path=/; Max-Age=0`;
  });

  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    document.cookie = `${FORGE_RUNTIME_MODE_COOKIE_NAME}=; Path=/; Max-Age=0`;
    document.cookie = `${FORGEFORA_SELF_DEV_COOKIE_NAME}=; Path=/; Max-Age=0`;
    if (originalRuntimeMode !== undefined) {
      process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = originalRuntimeMode;
    } else {
      delete process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE;
    }
    if (originalModeSwitcher !== undefined) {
      process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = originalModeSwitcher;
    } else {
      delete process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER;
    }
    if (originalDesktopMode !== undefined) {
      process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = originalDesktopMode;
    } else {
      delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    }
    if (originalDevMode !== undefined) {
      process.env.NEXT_PUBLIC_JULIA_DEV_MODE = originalDevMode;
    } else {
      delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    }
    if (originalSelfDev !== undefined) {
      process.env.NEXT_PUBLIC_FORGEFORA_SELF_DEV = originalSelfDev;
    } else {
      delete process.env.NEXT_PUBLIC_FORGEFORA_SELF_DEV;
    }
  });

  it("defaults to dev mode for local test and development builds", () => {
    expect(getStaticForgeRuntimeMode()).toBe("dev");
    expect(isRuntimeModeSwitcherEnabled()).toBe(true);
  });

  it("uses explicit frontend runtime mode when provided", () => {
    process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = "publish";

    expect(getStaticForgeRuntimeMode()).toBe("publish");
  });

  it("normalizes legacy frontend modes", () => {
    process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = "desktop";
    expect(getStaticForgeRuntimeMode()).toBe("publish");

    process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = "production";
    expect(getStaticForgeRuntimeMode()).toBe("publish");

    process.env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = "forge";
    expect(getStaticForgeRuntimeMode()).toBe("dev");
  });

  it("derives desktop from the desktop frontend flag", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";

    expect(getStaticForgeRuntimeMode()).toBe("publish");
  });

  it("lets dev builds persist a selected runtime view", () => {
    process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "true";
    const listener = vi.fn();
    window.addEventListener(FORGE_RUNTIME_MODE_CHANGED_EVENT, listener);

    setActiveForgeRuntimeMode("publish");

    expect(window.localStorage.getItem(FORGE_RUNTIME_MODE_STORAGE_KEY)).toBe("publish");
    expect(document.cookie).toContain(`${FORGE_RUNTIME_MODE_COOKIE_NAME}=publish`);
    expect(getActiveForgeRuntimeMode()).toBe("publish");
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener(FORGE_RUNTIME_MODE_CHANGED_EVENT, listener);
  });

  it("keeps cloud surfaces hidden only for publish", () => {
    expect(shouldShowCloudSurfaces("dev")).toBe(true);
    expect(shouldShowCloudSurfaces("publish")).toBe(false);
  });

  it("scopes storage keys by runtime mode so Dev and Publish never share selection", () => {
    process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "true";
    setActiveForgeRuntimeMode("dev");
    expect(getRuntimeScopedStorageKey("julia-active-project-id")).toBe(
      "julia-active-project-id:dev",
    );
    setActiveForgeRuntimeMode("publish");
    expect(getRuntimeScopedStorageKey("julia-active-project-id")).toBe(
      "julia-active-project-id:publish",
    );
    expect(getRuntimeScopedStorageKey("julia-active-project-id", "dev")).not.toBe(
      getRuntimeScopedStorageKey("julia-active-project-id", "publish"),
    );
  });

  it("persists the Forgefora self-development toggle", () => {
    expect(isForgeforaSelfDevEnabled()).toBe(false);

    setForgeforaSelfDevEnabled(true);

    expect(window.localStorage.getItem(FORGEFORA_SELF_DEV_STORAGE_KEY)).toBe("true");
    expect(isForgeforaSelfDevEnabled()).toBe(true);

    setForgeforaSelfDevEnabled(false);

    expect(window.localStorage.getItem(FORGEFORA_SELF_DEV_STORAGE_KEY)).toBeNull();
    expect(isForgeforaSelfDevEnabled()).toBe(false);
  });
});
