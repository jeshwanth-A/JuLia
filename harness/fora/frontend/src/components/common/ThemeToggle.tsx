"use client";

import { useId } from "react";

import { useTheme } from "@/hooks/useTheme";

export function ThemeToggle() {
  const { resolvedTheme } = useTheme();
  const selectId = useId();

  return (
    <div className="theme-select-wrapper">
      <label className="theme-select-label" htmlFor={selectId}>
        Theme
      </label>
      <select
        className="theme-select"
        disabled
        id={selectId}
        title={`Current theme: ${resolvedTheme}`}
        value="dark"
      >
        <option value="dark">Dark</option>
      </select>
    </div>
  );
}
