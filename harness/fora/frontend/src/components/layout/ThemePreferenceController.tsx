"use client";

import { useEffect } from "react";

import {
  THEME_PREFERENCE_CHANGED_EVENT,
  THEME_PREFERENCE_STORAGE_KEY,
  applyThemePreference,
  persistThemePreference,
} from "@/lib/themePreference";

export function ThemePreferenceController() {
  useEffect(() => {
    const applyDarkPreference = () => {
      applyThemePreference("dark");
      persistThemePreference("dark");
    };

    const handleStorage = (event: StorageEvent) => {
      if (event.key && event.key !== THEME_PREFERENCE_STORAGE_KEY) {
        return;
      }
      applyDarkPreference();
    };

    applyDarkPreference();
    window.addEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyDarkPreference);
    window.addEventListener("storage", handleStorage);

    return () => {
      window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyDarkPreference);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  return null;
}
