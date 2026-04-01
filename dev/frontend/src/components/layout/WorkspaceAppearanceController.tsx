"use client";

import { useEffect } from "react";

import { SETTINGS_CHANGED_EVENT, type SettingsChangedDetail } from "@/components/workspace/WorkspaceEventContexts";
import { getSettings } from "@/lib/api";
import {
  applyWorkspaceAppearance,
  cacheWorkspaceAppearance,
  loadCachedWorkspaceAppearance,
} from "@/lib/workspaceAppearance";

export function WorkspaceAppearanceController() {
  useEffect(() => {
    const cached = loadCachedWorkspaceAppearance<Record<string, unknown>>();
    if (cached) {
      applyWorkspaceAppearance(cached);
    }

    const controller = new AbortController();
    void getSettings(controller.signal)
      .then((settings) => {
        applyWorkspaceAppearance(settings);
        cacheWorkspaceAppearance(settings);
      })
      .catch(() => {
        // Ignore appearance bootstrap failures and keep cached values.
      });

    const handleSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (!detail?.settings) {
        return;
      }
      applyWorkspaceAppearance(detail.settings);
      cacheWorkspaceAppearance(detail.settings);
    };

    window.addEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    return () => {
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    };
  }, []);

  return null;
}
