"use client";

import { Brain, ChevronRight } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { useId } from "react";

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

interface ThinkingDisplayProps {
  expanded: boolean;
  collapsible: boolean;
  text: string;
  onToggle?: () => void;
}

export function ThinkingDisplay({
  expanded,
  collapsible,
  text,
  onToggle,
}: ThinkingDisplayProps) {
  const panelId = useId();
  if (!collapsible) {
    return (
      <div className="thinking-display">
        <div className="thinking-display__head">
          <div className="thinking-display__dot" aria-hidden="true" />
          <Brain className="thinking-display__icon" aria-hidden="true" />
          <span className="thinking-display__label">Thinking Process</span>
        </div>
        <div className="thinking-display__body">
          {text}
        </div>
      </div>
    );
  }
  return (
    <div className="thinking-display thinking-display--collapsible">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={panelId}
        disabled={!onToggle}
        className={cn(
          "thinking-display__toggle",
          expanded ? "thinking-display__toggle--open" : "",
        )}
        onClick={onToggle}
      >
        <ChevronRight className="thinking-display__chevron" aria-hidden="true" />
        <Brain className="thinking-display__icon" aria-hidden="true" />
        <span className="thinking-display__label">Thinking Process</span>
      </button>

      <div
        id={panelId}
        className={cn(
          "thinking-display__panel",
          expanded ? "thinking-display__panel--open" : "",
        )}
      >
        <div className="thinking-display__panel-inner" aria-hidden={!expanded} inert={!expanded}>
          <div className="thinking-display__body">
            {text}
          </div>
        </div>
      </div>
    </div>
  );
}
