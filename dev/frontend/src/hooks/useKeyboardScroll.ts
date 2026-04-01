"use client";

import { useEffect } from "react";

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  if (target.isContentEditable) {
    return true;
  }
  const tag = target.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select";
}

function resolveScrollContainer(): HTMLElement | null {
  if (typeof document === "undefined") {
    return null;
  }
  const active = document.activeElement;
  if (active instanceof HTMLElement) {
    const nearest = active.closest<HTMLElement>("[data-keyboard-scroll='true']");
    if (nearest) {
      return nearest;
    }
  }
  return document.querySelector<HTMLElement>("[data-keyboard-scroll='true']");
}

export function useKeyboardScroll() {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isEditableTarget(event.target)) {
        return;
      }
      const container = resolveScrollContainer();
      if (!container) {
        return;
      }

      const lineStep = 56;
      const pageStep = Math.max(220, Math.floor(container.clientHeight * 0.9));
      if (event.key === "ArrowDown") {
        event.preventDefault();
        container.scrollBy({ top: lineStep, behavior: "smooth" });
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        container.scrollBy({ top: -lineStep, behavior: "smooth" });
      } else if (event.key === "PageDown") {
        event.preventDefault();
        container.scrollBy({ top: pageStep, behavior: "smooth" });
      } else if (event.key === "PageUp") {
        event.preventDefault();
        container.scrollBy({ top: -pageStep, behavior: "smooth" });
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);
}
