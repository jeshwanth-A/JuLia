"use client";

import type { SuggestionOption, Trigger } from "./queryBarTypes";
import { QuerySuggestions } from "./QuerySuggestions";

interface FileReferenceMenuProps {
  trigger: Exclude<Trigger, "/">;
  suggestions: SuggestionOption[];
  selectedIndex: number;
  activeKey?: string;
  onSelect: (option: SuggestionOption) => void;
  onHover: (index: number) => void;
}

export function FileReferenceMenu({
  trigger,
  ...props
}: FileReferenceMenuProps) {
  const hint = trigger === "#" ? "Up / Down to move, Tab or Enter to accept, Esc to dismiss" : undefined;
  return (
    <div className="query-commands-frame">
      <QuerySuggestions {...props} />
      <div className="query-commands-frame__arrows" aria-hidden="true" title={hint}>
        <span>↑</span>
        <span>↓</span>
      </div>
    </div>
  );
}
