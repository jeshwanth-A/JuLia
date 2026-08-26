"use client";

import { useCallback } from "react";

import { UnifiedSettingsSurface } from "@/components/settings/UnifiedSettingsSurface";

import { CenteredOverlay } from "./CenteredOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";

export function SettingsOverlay() {
  const {
    state: { settingsOverlayOpen },
    setSettingsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setSettingsOverlayOpen(false), [setSettingsOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="Settings"
      hideHeader
      onClose={close}
      open={settingsOverlayOpen}
      panelClassName="overlay-panel--padded"
      size="wide"
      title="Settings"
    >
      <UnifiedSettingsSurface mode="overlay" onClose={close} signOutNextPath="/workspace" />
    </CenteredOverlay>
  );
}
