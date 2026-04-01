"use client";

import { useId } from "react";

import { type ThemePreference, useTheme } from "@/hooks/useTheme";

const OPTIONS: Array<{ value: ThemePreference; label: string }> = [
  { value: "system", label: "System" },
  { value: "dark", label: "Dark" },
  { value: "light", label: "Light" },
];

export function ThemeToggle() {
  const { preference, resolvedTheme, setPreference } = useTheme();
  const selectId = useId();
  const handleChange = (value: string) => {
    if (value === "dark" || value === "light" || value === "system") {
      setPreference(value);
    }
  };

  return (
    <div className="theme-select-wrapper">
      <label className="theme-select-label" htmlFor={selectId}>
        Theme
      </label>
      <select
        className="theme-select"
        id={selectId}
        onChange={(event) => handleChange(event.target.value)}
        title={`Current theme: ${resolvedTheme}`}
        value={preference}
      >
        {OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
