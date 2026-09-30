"use client";

import { useEffect } from "react";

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
  const isOpen = Boolean(dialog);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!dialog) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/60 px-4">
      <div
        aria-describedby="opencode-oauth-dialog-description"
        aria-labelledby="opencode-oauth-dialog-title"
        aria-modal="true"
        className="w-[min(560px,95vw)] rounded-[10px] border border-[var(--app-border)] bg-[var(--app-surface)] shadow-[0_18px_52px_rgba(0,0,0,0.35)]"
        role="dialog"
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--app-border)] px-5 py-4">
          <div className="min-w-0">
            <h3 className="m-0 text-base font-semibold leading-6" id="opencode-oauth-dialog-title">
              Connect {dialog.providerName}
            </h3>
            <p className="m-0 mt-1 text-sm text-[var(--app-text-muted)]">
              {dialog.methodLabel}
            </p>
          </div>
          <button
            aria-label="Close dialog"
            className="route-chip focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            onClick={onClose}
            title="Close dialog"
            type="button"
          >
            Close
          </button>
        </div>
        <div className="flex flex-col gap-4 px-5 py-4">
          <p className="m-0 text-sm text-[var(--app-text-muted)]" id="opencode-oauth-dialog-description">
            {dialog.instructions || "Complete the provider sign-in in your browser to finish connecting this model provider."}
          </p>
          {dialog.mode === "auto" && displayCode && (
            <div className="rounded-[8px] border border-[var(--app-border)] bg-[var(--app-bg-subtle)] px-3 py-2">
              <div className="text-xs font-semibold text-[var(--app-text-muted)]">
                Confirmation code
              </div>
              <div className="mt-1 select-all font-mono text-sm text-[var(--app-text)]">{displayCode}</div>
            </div>
          )}
          {dialog.url && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                onClick={() => openProviderAuthorizationInCurrentTab(dialog.url)}
                type="button"
              >
                Open in this browser
              </button>
              <button
                className="route-chip focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                onClick={() => openProviderAuthorizationUrl(dialog.url)}
                type="button"
              >
                Open new tab
              </button>
            </div>
          )}
          {dialog.mode === "code" ? (
            <label className="route-field" htmlFor="opencode-oauth-code">
              <span className="route-label">Authorization code</span>
              <input
                autoComplete="off"
                autoFocus
                className="route-input"
                id="opencode-oauth-code"
                spellCheck={false}
                onChange={(event) => onCodeChange(event.target.value)}
                placeholder="Paste code here"
                type="text"
                value={code}
              />
            </label>
          ) : (
            <div aria-live="polite" className="flex items-center gap-2 text-sm text-[var(--app-text-muted)]" role="status">
              <span aria-hidden="true" className="inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--primary)]" />
              Waiting for the provider to finish authorization...
            </div>
          )}
          {error ? (
            <p className="m-0 text-sm text-[var(--app-error)]" role="alert">
              {error}
            </p>
          ) : null}
        </div>
        <div className="flex justify-end gap-2 border-t border-[var(--app-border)] px-5 py-4">
          <button
            className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            onClick={onClose}
            type="button"
          >
            Later
          </button>
          {dialog.mode === "code" && (
            <button
              aria-busy={isCompleting || undefined}
              className="route-btn route-btn--primary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
