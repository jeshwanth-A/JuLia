"use client";

export const THEME_PREFERENCE_STORAGE_KEY = "julia-theme-preference";
export const THEME_PREFERENCE_CHANGED_EVENT = "julia:theme-preference-changed";

export type ThemePreference = "system" | "light" | "dark";
export type ResolvedTheme = "light" | "dark";

const SYSTEM_THEME_QUERY = "(prefers-color-scheme: dark)";

export function normalizeThemePreference(value: unknown): ThemePreference {
  return value === "light" || value === "dark" || value === "system" ? value : "system";
}

export function getThemeMediaQuery(): MediaQueryList | null {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return null;
  }
  return window.matchMedia(SYSTEM_THEME_QUERY);
}

export function resolveThemePreference(
  preference: ThemePreference,
  prefersDark = Boolean(getThemeMediaQuery()?.matches),
): ResolvedTheme {
  if (preference === "dark") {
    return "dark";
  }
  if (preference === "light") {
    return "light";
  }
  return prefersDark ? "dark" : "light";
}

export function applyResolvedTheme(theme: ResolvedTheme): void {
  if (typeof document === "undefined") {
    return;
  }
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
}

export function applyThemePreference(
  preference: ThemePreference,
  mediaQuery: MediaQueryList | null = getThemeMediaQuery(),
): ResolvedTheme {
  const resolved = resolveThemePreference(preference, Boolean(mediaQuery?.matches));
  applyResolvedTheme(resolved);
  return resolved;
}

export function getStoredThemePreference(): ThemePreference {
  if (typeof window === "undefined") {
    return "system";
  }
  try {
    return normalizeThemePreference(window.localStorage.getItem(THEME_PREFERENCE_STORAGE_KEY));
  } catch {
    return "system";
  }
}

export function persistThemePreference(preference: ThemePreference): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(THEME_PREFERENCE_STORAGE_KEY, preference);
  } catch {
    // Ignore storage write failures and keep the in-memory state.
  }
}

export function broadcastThemePreferenceChange(): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new Event(THEME_PREFERENCE_CHANGED_EVENT));
}
