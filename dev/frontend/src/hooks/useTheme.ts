"use client";

import { useEffect, useState, useCallback } from "react";

import {
  THEME_PREFERENCE_CHANGED_EVENT,
  THEME_PREFERENCE_STORAGE_KEY,
  applyThemePreference,
  broadcastThemePreferenceChange,
  getStoredThemePreference,
  getThemeMediaQuery,
  normalizeThemePreference,
  persistThemePreference,
  type ResolvedTheme,
  type ThemePreference,
} from "@/lib/themePreference";

export type { ThemePreference, ResolvedTheme };

export function useTheme() {
  const [preference, setPreferenceState] = useState<ThemePreference>("system");
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>("light");

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    const media = getThemeMediaQuery();

    const sync = () => {
      const nextPreference = getStoredThemePreference();
      const nextResolved = applyThemePreference(nextPreference, media);
      setPreferenceState(nextPreference);
      setResolvedTheme(nextResolved);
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

    if (media) {
      const handleMediaChange = () => sync();
      if (typeof media.addEventListener === "function") {
        media.addEventListener("change", handleMediaChange);
        return () => {
          window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, sync);
          window.removeEventListener("storage", handleStorage);
          media.removeEventListener("change", handleMediaChange);
        };
      }
      media.addListener(handleMediaChange);
      return () => {
        window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, sync);
        window.removeEventListener("storage", handleStorage);
        media.removeListener(handleMediaChange);
      };
    }

    return () => {
      window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, sync);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  const setPreference = useCallback((next: ThemePreference) => {
    const normalized = normalizeThemePreference(next);
    const nextResolved = applyThemePreference(normalized);
    setPreferenceState(normalized);
    setResolvedTheme(nextResolved);
    persistThemePreference(normalized);
    broadcastThemePreferenceChange();
  }, []);

  return {
    preference,
    resolvedTheme,
    setPreference,
  };
}
