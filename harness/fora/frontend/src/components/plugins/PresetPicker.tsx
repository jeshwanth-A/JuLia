"use client";

import type { PluginRecord } from "@/lib/api";

interface PresetPickerProps {
  presets: PluginRecord[];
  activePreset: string | null;
  applyingPreset: string | null;
  disabled?: boolean;
  onApply: (presetId: string) => void;
}

export function PresetPicker({ presets, activePreset, applyingPreset, disabled, onApply }: PresetPickerProps) {
  if (!presets.length) {
    return <p className="route-empty">No preset packages available.</p>;
  }

  return (
    <div className="route-grid-3">
      {presets.map((preset) => {
        const isActive = preset.id === activePreset;
        const isApplying = applyingPreset === preset.id;
        return (
          <button
            className={`route-card route-stack ${
              isActive ? "app-surface-muted" : ""
            }`}
            disabled={Boolean(disabled || isApplying || applyingPreset)}
            key={preset.id}
            onClick={() => onApply(preset.id)}
            style={{ width: "100%", textAlign: "left" }}
            type="button"
          >
            <div className="route-inline" style={{ justifyContent: "space-between" }}>
              <div className="ui-block-title">{preset.name}</div>
              {isActive && <span className="route-chip">Active</span>}
            </div>
            <div className="route-card-description" style={{ marginBottom: 0 }}>
              {isApplying ? "Applying..." : preset.description}
            </div>
          </button>
        );
      })}
    </div>
  );
}
