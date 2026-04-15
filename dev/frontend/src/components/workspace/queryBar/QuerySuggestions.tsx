"use client";

import type { SuggestionOption } from "./queryBarTypes";

interface QuerySuggestionsProps {
  suggestions: SuggestionOption[];
  selectedIndex: number;
  activeKey?: string;
  onSelect: (option: SuggestionOption) => void;
  onHover: (index: number) => void;
}

export function QuerySuggestions({
  suggestions,
  selectedIndex,
  activeKey,
  onSelect,
  onHover,
}: QuerySuggestionsProps) {
  if (suggestions.length === 0) {
    return null;
  }

  return (
    <div className="query-commands">
      {suggestions.map((option, index) => {
        const selected = option.key === activeKey && index === selectedIndex;
        return (
          <button
            className={`query-cmd-chip${selected ? " query-cmd-chip--active" : ""}`}
            key={option.key}
            onClick={() => onSelect(option)}
            onMouseEnter={() => onHover(index)}
            type="button"
          >
            <span className="query-cmd-chip__badge">{option.badge}</span>
            <span>{option.label}</span>
            {option.detail && <span className="query-cmd-chip__meta">{option.detail}</span>}
          </button>
        );
      })}
    </div>
  );
}
