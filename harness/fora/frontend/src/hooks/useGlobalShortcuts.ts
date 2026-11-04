"use client";

import { useEffect } from "react";

interface UseGlobalShortcutsOptions {
  queryInputId?: string;
  onToggleChat?: () => void;
  onSave?: () => void;
  onUndo?: () => void;
  onRedo?: () => void;
  onOpenCommandPalette?: () => void;
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  return target.isContentEditable || tagName === "input" || tagName === "textarea" || tagName === "select";
}

export function useGlobalShortcuts({
  queryInputId = "workspace-query-input",
  onToggleChat,
  onSave,
  onUndo,
  onRedo,
  onOpenCommandPalette,
}: UseGlobalShortcutsOptions = {}) {
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;

      const key = event.key.toLowerCase();
      const inEditable = isEditableTarget(event.target);

      // Ctrl+I → Back / Escape (universal)
      if (key === "i" && !inEditable) {
        event.preventDefault();
        // In the new layout, Ctrl+I can close overlays or go back
        if (window.history.length > 1) {
          window.history.back();
        }
        return;
      }

      // Only take a chord from the browser when something handles it (a no-op handler used to eat Ctrl+K).
      if (key === "k" && !inEditable && onOpenCommandPalette) {
        event.preventDefault();
        onOpenCommandPalette();
        return;
      }

      if (key === "s" && !inEditable) {
        event.preventDefault();
        onSave?.();
        return;
      }

      if (key === "z" && !inEditable && (onUndo || onRedo)) {
        event.preventDefault();
        if (event.shiftKey) {
          onRedo?.();
        } else {
          onUndo?.();
        }
        return;
      }

      // Ctrl+/ → Toggle chat or focus prompt
      if (key === "/") {
        event.preventDefault();
        if (onToggleChat && !inEditable) {
          onToggleChat();
          return;
        }
        const queryInput = document.getElementById(queryInputId);
        if (queryInput instanceof HTMLInputElement || queryInput instanceof HTMLTextAreaElement) {
          queryInput.focus();
          queryInput.select();
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onOpenCommandPalette, onRedo, onSave, onToggleChat, onUndo, queryInputId]);
}
