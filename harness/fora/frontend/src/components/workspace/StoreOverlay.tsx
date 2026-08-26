"use client";

import { useCallback } from "react";

import { CenteredOverlay } from "./CenteredOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";
import { StoreTab } from "./StoreTab";

export function StoreOverlay() {
  const {
    state: { storeOverlayOpen },
    setStoreOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setStoreOverlayOpen(false), [setStoreOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="Store"
      closeLabel="Close store"
      onClose={close}
      open={storeOverlayOpen}
      scrollBody
      size="standard"
      title="Store"
    >
      <div style={{ padding: "4px 8px 12px" }}>
        <StoreTab />
      </div>
    </CenteredOverlay>
  );
}
