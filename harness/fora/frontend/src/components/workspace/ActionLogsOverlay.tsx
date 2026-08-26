"use client";

import { useCallback } from "react";

import { ActionLogsTab } from "./ActionLogsTab";
import { CenteredOverlay } from "./CenteredOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";

export function ActionLogsOverlay() {
  const {
    state: { actionLogsOverlayOpen },
    setActionLogsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setActionLogsOverlayOpen(false), [setActionLogsOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="Action Logs"
      closeLabel="Close action logs"
      onClose={close}
      open={actionLogsOverlayOpen}
      size="wide"
      title="Action logs"
    >
      <div style={{ flex: 1, minHeight: 0, overflow: "hidden" }}>
        <ActionLogsTab />
      </div>
    </CenteredOverlay>
  );
}
