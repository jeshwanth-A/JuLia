"use client";

import { useEffect } from "react";

import {
  THEME_PREFERENCE_CHANGED_EVENT,
  THEME_PREFERENCE_STORAGE_KEY,
  applyThemePreference,
  getStoredThemePreference,
  getThemeMediaQuery,
} from "@/lib/themePreference";

export function ThemePreferenceController() {
  useEffect(() => {
    const media = getThemeMediaQuery();

    const applyStoredPreference = () => {
      applyThemePreference(getStoredThemePreference(), media);
    };

    const handleStorage = (event: StorageEvent) => {
      if (event.key && event.key !== THEME_PREFERENCE_STORAGE_KEY) {
        return;
      }
      applyStoredPreference();
    };

    applyStoredPreference();
    window.addEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyStoredPreference);
    window.addEventListener("storage", handleStorage);

    if (media) {
      const handleMediaChange = () => applyStoredPreference();
      if (typeof media.addEventListener === "function") {
        media.addEventListener("change", handleMediaChange);
        return () => {
          window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyStoredPreference);
          window.removeEventListener("storage", handleStorage);
          media.removeEventListener("change", handleMediaChange);
        };
      }
      media.addListener(handleMediaChange);
      return () => {
        window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyStoredPreference);
        window.removeEventListener("storage", handleStorage);
        media.removeListener(handleMediaChange);
      };
    }

    return () => {
      window.removeEventListener(THEME_PREFERENCE_CHANGED_EVENT, applyStoredPreference);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  return null;
}
