"use client";

import { useId } from "react";
import { Brain, ChevronRight } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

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
  const bodyId = useId();
  if (!collapsible) {
    return (
      <div className="my-3 rounded-r-lg border-l-2 border-app-border w-full min-w-0 max-w-full">
        <div className="flex items-center gap-2 w-full text-left px-3 py-2">
          <Brain className="w-4 h-4 text-app-text-muted" aria-hidden="true" />
          <span className="font-medium text-app-text-muted text-[13px]">Thinking process</span>
        </div>
        <div className="px-4 sm:px-6 pb-2 text-[13px] text-app-text-muted whitespace-pre-wrap break-words leading-[1.65] min-w-0 max-w-full">
          {text}
        </div>
      </div>
    );
  }
  return (
    <div className="my-3 rounded-r-lg border-l-2 border-app-border w-full min-w-0 max-w-full">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={bodyId}
        className={cn(
          "flex items-center gap-2 w-full text-left px-3 py-2 rounded-md motion-safe:transition-colors",
          "cursor-pointer hover:bg-app-surface-muted/40",
          "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
        )}
        onClick={onToggle}
      >
        <ChevronRight className={cn("w-4 h-4 text-app-text-muted motion-safe:transition-transform motion-safe:duration-200", expanded ? "rotate-90" : "")} aria-hidden="true" />
        <Brain className="w-4 h-4 text-app-text-muted" aria-hidden="true" />
        <span className="font-medium text-app-text-muted text-[13px]">Thinking process</span>
      </button>

      <div
        className={cn(
          "grid motion-safe:transition-all motion-safe:duration-200 ease-in-out w-full min-w-0 max-w-full",
          expanded ? "grid-rows-[1fr] opacity-100 mb-3" : "grid-rows-[0fr] opacity-0",
        )}
      >
        <div id={bodyId} className="overflow-hidden min-w-0 max-w-full" aria-hidden={!expanded} inert={!expanded}>
          <div className="px-4 sm:px-6 pb-2 text-[13px] text-app-text-muted whitespace-pre-wrap break-words leading-[1.65] min-w-0 max-w-full">
            {text}
          </div>
        </div>
      </div>
    </div>
  );
}
