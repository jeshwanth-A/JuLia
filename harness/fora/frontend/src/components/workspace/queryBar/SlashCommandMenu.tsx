"use client";

import type { SuggestionOption } from "./queryBarTypes";
import { QuerySuggestions } from "./QuerySuggestions";

interface SlashCommandMenuProps {
  suggestions: SuggestionOption[];
  selectedIndex: number;
  activeKey?: string;
  onSelect: (option: SuggestionOption) => void;
  onHover: (index: number) => void;
}

export function SlashCommandMenu(props: SlashCommandMenuProps) {
  return (
    <div className="query-commands-frame">
      <QuerySuggestions {...props} className="query-commands--slash" />
      <div className="query-commands-frame__arrows" aria-hidden="true">
        <span>↑</span>
        <span>↓</span>
      </div>
    </div>
  );
}
