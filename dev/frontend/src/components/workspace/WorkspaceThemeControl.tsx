"use client";

import { useTheme, type ThemePreference } from "@/hooks/useTheme";

const OPTIONS: Array<{ value: ThemePreference; label: string }> = [
  { value: "system", label: "System" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

export function WorkspaceThemeControl() {
  const { preference, resolvedTheme, setPreference } = useTheme();

  return (
    <div className="workspace-theme-control" title={`Current theme: ${resolvedTheme}`}>
      <span className="workspace-theme-control__label">Theme</span>
      <div className="workspace-theme-control__group" role="group" aria-label="Workspace theme">
        {OPTIONS.map((option) => {
          const active = preference === option.value;
          return (
            <button
              key={option.value}
              aria-pressed={active}
              className={`workspace-theme-control__button${active ? " workspace-theme-control__button--active" : ""}`}
              onClick={() => setPreference(option.value)}
              type="button"
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
