"use client";

import { useCallback, useEffect } from "react";

import { MemoryManager } from "./MemoryManager";
import { useWorkspaceState } from "./WorkspaceStateContext";

export function MemoryOverlay() {
  const {
    state: { memoryOverlayOpen },
    setMemoryOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setMemoryOverlayOpen(false), [setMemoryOverlayOpen]);

  useEffect(() => {
    if (!memoryOverlayOpen) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [memoryOverlayOpen, close]);

  if (!memoryOverlayOpen) {
    return null;
  }

  return (
    <div className="overlay-backdrop" onClick={close}>
      <aside
        aria-label="Memory Manager"
        aria-modal="true"
        className="overlay-panel"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        style={{
          width: "min(1180px, 96vw)",
          height: "min(860px, 92vh)",
        }}
      >
        <header className="memory-overlay__header">
          <div>
            <span className="route-label">Workspace</span>
            <h2 className="route-card-title">Memory</h2>
          </div>
          <button
            aria-label="Close memory manager"
            className="route-btn route-btn--secondary route-btn--small"
            onClick={close}
            type="button"
          >
            Close
          </button>
        </header>
        <div className="memory-overlay__body">
          <MemoryManager onClose={close} />
        </div>
      </aside>
    </div>
  );
}
