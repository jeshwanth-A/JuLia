"use client";

import { useCallback } from "react";

import { CenteredOverlay } from "./CenteredOverlay";
import { MemoryManager } from "./MemoryManager";
import { useWorkspaceState } from "./WorkspaceStateContext";

export function MemoryOverlay() {
  const {
    state: { memoryOverlayOpen },
    setMemoryOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setMemoryOverlayOpen(false), [setMemoryOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="Memory Manager"
      closeLabel="Close memory manager"
      onClose={close}
      open={memoryOverlayOpen}
      scrollBody
      size="wide"
      subtitle="Workspace"
      title="Memory"
    >
      <MemoryManager onClose={close} />
    </CenteredOverlay>
  );
}
