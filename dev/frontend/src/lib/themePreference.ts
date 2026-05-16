"use client";

export const THEME_PREFERENCE_STORAGE_KEY = "julia-theme-preference";
export const THEME_PREFERENCE_CHANGED_EVENT = "julia:theme-preference-changed";

export type ThemePreference = "dark";
export type ResolvedTheme = "dark";

export function normalizeThemePreference(_value: unknown): ThemePreference {
  return "dark";
}

export function resolveThemePreference(
  _preference: unknown,
  _prefersDark = true,
): ResolvedTheme {
  return "dark";
}

export function applyResolvedTheme(theme: ResolvedTheme): void {
  if (typeof document === "undefined") {
    return;
  }
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
}

export function applyThemePreference(
  preference: unknown,
): ResolvedTheme {
  const resolved = resolveThemePreference(preference);
  applyResolvedTheme(resolved);
  return resolved;
}

export function getStoredThemePreference(): ThemePreference {
  return "dark";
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
