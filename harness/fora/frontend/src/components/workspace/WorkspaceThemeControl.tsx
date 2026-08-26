"use client";

import { useTheme } from "@/hooks/useTheme";

export function WorkspaceThemeControl() {
  const { resolvedTheme } = useTheme();

  return (
    <div className="workspace-theme-control" title={`Current theme: ${resolvedTheme}`}>
      <span className="workspace-theme-control__label">Theme</span>
      <div className="workspace-theme-control__group" role="group" aria-label="Workspace theme">
        <button aria-pressed className="workspace-theme-control__button workspace-theme-control__button--active" disabled type="button">
          Dark
        </button>
      </div>
    </div>
  );
}
