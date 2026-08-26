"use client";

import { useCallback, useEffect } from "react";

import {
  THEME_PREFERENCE_CHANGED_EVENT,
  THEME_PREFERENCE_STORAGE_KEY,
  applyThemePreference,
  broadcastThemePreferenceChange,
  persistThemePreference,
  type ResolvedTheme,
  type ThemePreference,
} from "@/lib/themePreference";

export type { ThemePreference, ResolvedTheme };

export function useTheme() {
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    const sync = () => {
      applyThemePreference("dark");
      persistThemePreference("dark");
    };

    const handleStorage = (event: StorageEvent) => {
      if (event.key && event.key !== THEME_PREFERENCE_STORAGE_KEY) {
        return;
      }
      sync();
    };

    sync();
    window.addEventListener(THEME_PREFERENCE_CHANGED_EVENT, sync);
    window.addEventListener("storage", handleStorage);

    return () => {
      window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, sync);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  const setPreference = useCallback((_next?: unknown) => {
    const nextResolved = applyThemePreference("dark");
    persistThemePreference("dark");
    broadcastThemePreferenceChange();
    return nextResolved;
  }, []);

  return {
    preference: "dark" as ThemePreference,
    resolvedTheme: "dark" as ResolvedTheme,
    setPreference,
  };
}
