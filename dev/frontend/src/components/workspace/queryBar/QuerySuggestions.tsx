"use client";

import { useEffect, useRef } from "react";

import type { SuggestionOption } from "./queryBarTypes";

interface QuerySuggestionsProps {
  suggestions: SuggestionOption[];
  selectedIndex: number;
  activeKey?: string;
  className?: string;
  onSelect: (option: SuggestionOption) => void;
  onHover: (index: number) => void;
}

export function QuerySuggestions({
  suggestions,
  selectedIndex,
  activeKey,
  className,
  onSelect,
  onHover,
}: QuerySuggestionsProps) {
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    itemRefs.current[selectedIndex]?.scrollIntoView?.({ block: "nearest" });
  }, [selectedIndex]);

  if (suggestions.length === 0) {
    return null;
  }

  return (
    <div className={`query-commands${className ? ` ${className}` : ""}`}>
      {suggestions.map((option, index) => {
        const selected = option.key === activeKey && index === selectedIndex;
        return (
          <button
            className={`query-cmd-chip${selected ? " query-cmd-chip--active" : ""}`}
            key={option.key}
            onClick={() => onSelect(option)}
            onMouseEnter={() => onHover(index)}
            ref={(node) => {
              itemRefs.current[index] = node;
            }}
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
