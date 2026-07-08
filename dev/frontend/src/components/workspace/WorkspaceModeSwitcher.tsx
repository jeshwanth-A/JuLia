"use client";

import { SlidersHorizontal } from "lucide-react";

import {
  FORGE_RUNTIME_MODE_OPTIONS,
  getForgeRuntimeModeLabel,
  isRuntimeModeSwitcherEnabled,
  setActiveForgeRuntimeMode,
  type ForgeRuntimeMode,
} from "@/lib/forgeRuntimeMode";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";

export function WorkspaceModeSwitcher() {
  const mode = useForgeRuntimeMode();

  if (!isRuntimeModeSwitcherEnabled()) {
    return null;
  }

  const handleSelect = (nextMode: ForgeRuntimeMode) => {
    setActiveForgeRuntimeMode(nextMode);
  };

  return (
    <section className="workspace-mode-switcher" aria-label="Runtime view">
      <div className="workspace-mode-switcher__heading">
        <SlidersHorizontal aria-hidden="true" size={14} strokeWidth={1.9} />
        <span>Runtime view</span>
      </div>
      <div className="workspace-mode-switcher__options" role="group" aria-label="Runtime view">
        {FORGE_RUNTIME_MODE_OPTIONS.map((option) => {
          const active = mode === option.value;
          return (
            <button
              key={option.value}
              aria-pressed={active}
              className={`workspace-mode-switcher__button${active ? " workspace-mode-switcher__button--active" : ""}`}
              onClick={() => handleSelect(option.value)}
              title={getForgeRuntimeModeLabel(option.value)}
              type="button"
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </section>
  );
}
