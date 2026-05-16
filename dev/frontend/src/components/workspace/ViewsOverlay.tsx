"use client";

import { useCallback, useEffect } from "react";

import { useWorkspaceState } from "./WorkspaceStateContext";
import { ViewsTab } from "./ViewsTab";

export function ViewsOverlay() {
  const {
    state: { viewsOverlayOpen },
    setViewsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setViewsOverlayOpen(false), [setViewsOverlayOpen]);

  useEffect(() => {
    if (!viewsOverlayOpen) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [viewsOverlayOpen, close]);

  if (!viewsOverlayOpen) {
    return null;
  }

  return (
    <div className="overlay-backdrop" onClick={close}>
      <aside
        aria-label="Views"
        aria-modal="true"
        className="overlay-panel"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        style={{
          width: "min(1080px, 96vw)",
          height: "min(860px, 92vh)",
        }}
      >
        <header
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
            gap: 16,
            padding: "18px 24px 16px",
            borderBottom: "1px solid var(--app-border-subtle)",
          }}
        >
          <div style={{ display: "grid", gap: 4 }}>
            <span className="route-label" style={{ margin: 0 }}>Workspace</span>
            <h2 className="route-card-title" style={{ margin: 0 }}>Views</h2>
            <p className="route-copy" style={{ margin: 0 }}>
              Chat display and appearance controls in a centered editor.
            </p>
          </div>
          <button
            aria-label="Close views"
            className="route-btn route-btn--secondary route-btn--small"
            onClick={close}
            type="button"
          >
            Close
          </button>
        </header>

        <div style={{ flex: 1, overflowY: "auto", padding: "20px 24px 24px" }}>
          <ViewsTab />
        </div>
      </aside>
    </div>
  );
}
