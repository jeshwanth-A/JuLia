"use client";

import { useCallback, useEffect, useRef } from "react";

import { useWorkspaceState } from "./WorkspaceStateContext";
import { StoreTab } from "./StoreTab";

export function StoreOverlay() {
  const {
    state: { storeOverlayOpen },
    setStoreOverlayOpen,
  } = useWorkspaceState();

  const panelRef = useRef<HTMLDivElement>(null);

  const close = useCallback(() => setStoreOverlayOpen(false), [setStoreOverlayOpen]);

  useEffect(() => {
    if (!storeOverlayOpen) return;
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [storeOverlayOpen, close]);

  if (!storeOverlayOpen) return null;

  return (
    <div className="overlay-backdrop" onClick={close}>
      <aside
        ref={panelRef}
        className="overlay-panel"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Store"
        aria-modal="true"
        style={{
          width: "min(1000px, 90vw)",
          height: "85vh",
        }}
      >
        <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "16px 24px", borderBottom: "1px solid var(--border-subtle)", flexShrink: 0 }}>
          <h2 className="route-card-title" style={{ margin: 0 }}>Store</h2>
          <button
            aria-label="Close store"
            className="route-btn route-btn--secondary route-btn--small"
            onClick={close}
            type="button"
          >
            Close
          </button>
        </header>
        <div style={{ flex: 1, overflowY: "auto", padding: "16px 24px" }}>
          <StoreTab />
        </div>
      </aside>
    </div>
  );
}
