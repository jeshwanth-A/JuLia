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
  trigger: _trigger,
  ...props
}: FileReferenceMenuProps) {
  void _trigger;
  return <QuerySuggestions {...props} />;
}
