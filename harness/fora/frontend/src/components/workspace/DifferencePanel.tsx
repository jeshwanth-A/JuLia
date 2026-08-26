"use client";

import { useMemo } from "react";

import { usePublishSurfaces } from "@/hooks/usePublishSurfaces";
import {
  defaultPublishSurfaceSelection,
  PUBLISH_SURFACE_CATALOG,
} from "@/lib/publishSurfaces";

/**
 * Difference = what Publish includes vs the full Dev builder shell.
 * Maintain the checklist here instead of hand-wiring each surface hide.
 */
export function DifferencePanel() {
  const { selection, setEnabled, replaceSelection } = usePublishSurfaces();

  const enabledCount = useMemo(
    () => PUBLISH_SURFACE_CATALOG.filter((surface) => selection[surface.id]).length,
    [selection],
  );

  return (
    <div className="difference-panel">
      <header className="difference-panel__header">
        <div className="difference-panel__heading">
          <h2 className="difference-panel__title">Difference</h2>
          <p className="difference-panel__copy">
            Pick what shows up in <strong>Publish</strong>. Dev always keeps the full shell.
            This list is how we keep Dev/Publish maintainable — not manual one-off forks.
          </p>
        </div>
        <div className="difference-panel__meta">
          <span className="route-chip">{enabledCount} / {PUBLISH_SURFACE_CATALOG.length} in Publish</span>
          <button
            className="route-btn route-btn--secondary route-btn--small"
            onClick={() => replaceSelection(defaultPublishSurfaceSelection())}
            type="button"
          >
            Reset defaults
          </button>
        </div>
      </header>

      <ul className="difference-panel__list">
        {PUBLISH_SURFACE_CATALOG.map((surface) => {
          const checked = selection[surface.id] === true;
          return (
            <li className="difference-panel__item" key={surface.id}>
              <label className="difference-panel__label">
                <input
                  checked={checked}
                  className="difference-panel__checkbox"
                  onChange={(event) => setEnabled(surface.id, event.target.checked)}
                  type="checkbox"
                />
                <span className="difference-panel__text">
                  <span className="difference-panel__name">{surface.label}</span>
                  <span className="difference-panel__desc">{surface.description}</span>
                </span>
              </label>
              <span className={`difference-panel__badge${checked ? " difference-panel__badge--on" : ""}`}>
                {checked ? "in Publish" : "Dev only"}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
