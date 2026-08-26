"use client";

import { Fragment, useEffect, useRef } from "react";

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
        const previous = index > 0 ? suggestions[index - 1] : undefined;
        const showSection = Boolean(option.section) && previous?.section !== option.section;
        return (
          <Fragment key={option.key}>
            {showSection ? (
              <div
                aria-hidden="true"
                className="query-cmd-section"
              >
                {option.section}
              </div>
            ) : null}
            <button
              className={`query-cmd-chip${selected ? " query-cmd-chip--active" : ""}`}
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
          </Fragment>
        );
      })}
    </div>
  );
}
