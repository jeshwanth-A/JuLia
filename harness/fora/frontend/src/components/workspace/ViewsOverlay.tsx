"use client";

import { useCallback } from "react";

import { CenteredOverlay } from "./CenteredOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";
import { ViewsTab } from "./ViewsTab";

export function ViewsOverlay() {
  const {
    state: { viewsOverlayOpen },
    setViewsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setViewsOverlayOpen(false), [setViewsOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="Views"
      closeLabel="Close views"
      onClose={close}
      open={viewsOverlayOpen}
      scrollBody
      size="standard"
      subtitle="Chat display and appearance"
      title="Views"
    >
      <div style={{ padding: "4px 8px 12px" }}>
        <ViewsTab />
      </div>
    </CenteredOverlay>
  );
}
