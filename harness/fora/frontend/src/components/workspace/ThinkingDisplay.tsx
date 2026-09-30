"use client";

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
  if (!collapsible) {
    return (
      <div className="my-3 rounded-r-xl border-l-[3px] border-app-accent bg-gradient-to-r from-app-surface-muted/60 to-transparent w-full min-w-0 max-w-full">
        <div className="flex items-center gap-2.5 w-full text-left p-3">
          <div className="w-1.5 h-1.5 rounded-full bg-app-accent ml-1" aria-hidden="true" />
          <Brain className="w-5 h-5 text-app-accent opacity-90" aria-hidden="true" />
          <span className="font-semibold text-app-accent text-[13.5px] tracking-wide">Thinking Process</span>
        </div>
        <div className="px-4 sm:px-6 pb-2 text-[13.5px] text-app-text-muted whitespace-pre-wrap break-words leading-[1.65] min-w-0 max-w-full">
          {text}
        </div>
      </div>
    );
  }
  return (
    <div className="my-3 rounded-r-xl border-l-[3px] border-app-accent bg-gradient-to-r from-app-surface-muted/60 to-transparent transition-all duration-300 w-full min-w-0 max-w-full">
      <button
        aria-expanded={expanded}
        className={cn(
          "flex items-center gap-2.5 w-full text-left p-3 outline-none transition-colors",
          "cursor-pointer hover:bg-app-surface-muted/40",
          expanded ? "pb-2" : "",
        )}
        onClick={onToggle}
      >
        <ChevronRight className={cn("w-4 h-4 text-app-accent transition-transform duration-300", expanded ? "rotate-90" : "")} aria-hidden="true" />
        <Brain className="w-5 h-5 text-app-accent opacity-90" aria-hidden="true" />
        <span className="font-semibold text-app-accent text-[13.5px] tracking-wide">Thinking Process</span>
      </button>

      <div
        className={cn(
          "grid transition-all duration-300 ease-in-out w-full min-w-0 max-w-full",
          expanded ? "grid-rows-[1fr] opacity-100 mb-3" : "grid-rows-[0fr] opacity-0",
        )}
      >
        <div className="overflow-hidden min-w-0 max-w-full" aria-hidden={!expanded} inert={!expanded}>
          <div className="px-4 sm:px-6 pb-2 text-[13.5px] text-app-text-muted whitespace-pre-wrap break-words leading-[1.65] min-w-0 max-w-full">
            {text}
          </div>
        </div>
      </div>
    </div>
  );
}
