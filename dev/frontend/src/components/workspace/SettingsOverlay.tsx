"use client";

import { useCallback, useEffect } from "react";

import { UnifiedSettingsSurface } from "@/components/settings/UnifiedSettingsSurface";

import { useWorkspaceState } from "./WorkspaceStateContext";

export function SettingsOverlay() {
  const {
    state: { settingsOverlayOpen },
    setSettingsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setSettingsOverlayOpen(false), [setSettingsOverlayOpen]);

  useEffect(() => {
    if (!settingsOverlayOpen) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [settingsOverlayOpen, close]);

  if (!settingsOverlayOpen) {
    return null;
  }

  return (
    <div className="overlay-backdrop" onClick={close}>
      <aside
        aria-label="Settings"
        aria-modal="true"
        className="overlay-panel"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        style={{
          width: "min(1180px, 96vw)",
          height: "min(880px, 92vh)",
          padding: "1.2rem",
          overflowY: "auto",
        }}
      >
        <UnifiedSettingsSurface mode="overlay" onClose={close} signOutNextPath="/workspace" />
      </aside>
    </div>
  );
}
