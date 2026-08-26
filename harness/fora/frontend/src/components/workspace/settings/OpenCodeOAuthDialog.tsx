"use client";

import type { OpenCodeOAuthDialogState } from "./settingsTypes";
import {
  openProviderAuthorizationInCurrentTab,
  openProviderAuthorizationUrl,
} from "./providerAuthorizationWindow";

interface OpenCodeOAuthDialogProps {
  dialog: OpenCodeOAuthDialogState | null;
  displayCode: string;
  code: string;
  error: string | null;
  isCompleting: boolean;
  onClose: () => void;
  onCodeChange: (value: string) => void;
  onSubmit: (dialog: OpenCodeOAuthDialogState, code: string) => void;
}

export function OpenCodeOAuthDialog({
  dialog,
  displayCode,
  code,
  error,
  isCompleting,
  onClose,
  onCodeChange,
  onSubmit,
}: OpenCodeOAuthDialogProps) {
  if (!dialog) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/60 px-4">
      <div className="w-[min(560px,95vw)] rounded-xl border border-[var(--app-border)] bg-[var(--app-surface)] shadow-[0_18px_52px_rgba(0,0,0,0.35)]">
        <div className="flex items-start justify-between gap-4 border-b border-[var(--app-border)] px-5 py-4">
          <div>
            <h3 className="m-0 text-[1.05rem] font-semibold">Connect {dialog.providerName}</h3>
            <p className="m-0 mt-1 text-sm text-[var(--app-text-muted)]">
              {dialog.methodLabel}
            </p>
          </div>
          <button className="route-chip" onClick={onClose} type="button">
            Close
          </button>
        </div>
        <div className="flex flex-col gap-4 px-5 py-4">
          <p className="m-0 text-sm text-[var(--app-text-muted)]">
            {dialog.instructions || "Complete the provider sign-in in your browser to finish connecting this model provider."}
          </p>
          {dialog.mode === "auto" && displayCode && (
            <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-bg-subtle)] px-3 py-2">
              <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--app-text-muted)]">
                Confirmation code
              </div>
              <div className="mt-1 font-mono text-sm text-[var(--app-text)]">{displayCode}</div>
            </div>
          )}
          {dialog.url && (
            <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
              <button
                className="route-btn route-btn--secondary route-btn--small"
                onClick={() => openProviderAuthorizationInCurrentTab(dialog.url)}
                type="button"
              >
                Open in this browser
              </button>
              <button
                className="route-chip"
                onClick={() => openProviderAuthorizationUrl(dialog.url)}
                type="button"
              >
                Open new tab
              </button>
            </div>
          )}
          {dialog.mode === "code" ? (
            <label className="route-field">
              <span className="route-label">Authorization code</span>
              <input
                autoFocus
                className="route-input"
                onChange={(event) => onCodeChange(event.target.value)}
                placeholder="Paste code here"
                type="text"
                value={code}
              />
            </label>
          ) : (
            <div className="flex items-center gap-2 text-sm text-[var(--app-text-muted)]">
              <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--app-accent)]" />
              Waiting for the provider to finish authorization...
            </div>
          )}
          {error ? <p className="m-0 text-sm text-[var(--app-error)]">{error}</p> : null}
        </div>
        <div className="flex justify-end gap-2 border-t border-[var(--app-border)] px-5 py-4">
          <button
            className="route-btn route-btn--secondary route-btn--small"
            onClick={onClose}
            type="button"
          >
            Later
          </button>
          {dialog.mode === "code" && (
            <button
              className="route-btn route-btn--secondary route-btn--small"
              disabled={!code.trim() || isCompleting}
              onClick={() => onSubmit(dialog, code.trim())}
              type="button"
            >
              {isCompleting ? "Connecting..." : "Connect"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
