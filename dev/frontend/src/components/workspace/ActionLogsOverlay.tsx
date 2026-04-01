"use client";

import { useCallback, useEffect } from "react";
import { useWorkspaceState } from "./WorkspaceStateContext";
import { ActionLogsTab } from "./ActionLogsTab";

export function ActionLogsOverlay() {
  const {
    state: { actionLogsOverlayOpen },
    setActionLogsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setActionLogsOverlayOpen(false), [setActionLogsOverlayOpen]);

  useEffect(() => {
    if (!actionLogsOverlayOpen) return;
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [actionLogsOverlayOpen, close]);

  if (!actionLogsOverlayOpen) return null;

  return (
    <div className="overlay-backdrop" onClick={close}>
      <aside
        className="overlay-drawer overlay-drawer--bottom"
        style={{ width: "90%", maxWidth: "1200px", height: "85%", borderRadius: 0, margin: "0 auto", bottom: 0, top: "auto" }}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Action Logs"
        aria-modal="true"
      >
        <header className="overlay-drawer__header">
          <h2 className="overlay-drawer__title flex items-center gap-2">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-5 h-5">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
            Action Log Inspector
          </h2>
          <button
            aria-label="Close action logs"
            className="overlay-drawer__close"
            onClick={close}
            type="button"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </header>
        <div className="overlay-drawer__body" style={{ overflow: "hidden" }}>
          <ActionLogsTab />
        </div>
      </aside>
    </div>
  );
}
