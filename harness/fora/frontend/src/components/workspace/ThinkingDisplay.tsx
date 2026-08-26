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
  return (
    <div className="my-3 rounded-r-xl border-l-[3px] border-app-accent bg-gradient-to-r from-app-surface-muted/60 to-transparent transition-all duration-300">
      <button
        className={cn(
          "flex items-center gap-2.5 w-full text-left p-3 outline-none transition-colors",
          collapsible ? "cursor-pointer hover:bg-app-surface-muted/40" : "cursor-default",
          expanded ? "pb-2" : "",
        )}
        onClick={collapsible ? onToggle : undefined}
      >
        {collapsible ? (
          <ChevronRight className={cn("w-4 h-4 text-app-accent transition-transform duration-300", expanded ? "rotate-90" : "")} />
        ) : (
          <div className="w-1.5 h-1.5 rounded-full bg-app-accent ml-1" />
        )}
        <Brain className="w-5 h-5 text-app-accent opacity-90" />
        <span className="font-semibold text-app-accent text-[13.5px] tracking-wide">Thinking Process</span>
      </button>

      <div
        className={cn(
          "grid transition-all duration-300 ease-in-out",
          expanded ? "grid-rows-[1fr] opacity-100 mb-3" : "grid-rows-[0fr] opacity-0",
        )}
      >
        <div className="overflow-hidden">
          <div className="px-10 pb-2 text-[13.5px] text-app-text-muted whitespace-pre-wrap leading-[1.65]">
            {text}
          </div>
        </div>
      </div>
    </div>
  );
}
