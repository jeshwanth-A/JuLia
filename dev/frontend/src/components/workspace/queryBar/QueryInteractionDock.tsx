"use client";

import { ResponseInteractionView } from "../ResponseInteractionView";
import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";

import { interactionPhaseLabel } from "./queryBarUtils";
import type { DockPreviewChip } from "./queryBarTypes";

interface QueryInteractionDockProps {
  activeInteraction: ResponseInteractionCanvas;
  dockInteraction: ResponseInteractionCanvas | null;
  interactionExpanded: boolean;
  dockPreviewChips: DockPreviewChip[];
  onToggleExpanded: () => void;
  onPreviewClick: (chip: DockPreviewChip) => void;
  onInteractionSubmit?: (
    canvas: ResponseInteractionCanvas,
    action: InteractionAction,
    state: Record<string, unknown>,
  ) => void;
}

export function QueryInteractionDock({
  activeInteraction,
  dockInteraction,
  interactionExpanded,
  dockPreviewChips,
  onToggleExpanded,
  onPreviewClick,
  onInteractionSubmit,
}: QueryInteractionDockProps) {
  return (
    <div className="query-shell__interaction-dock">
      <div className="query-shell__interaction-phase">
        <div className="query-shell__interaction-phase-status">
          <span className="query-shell__interaction-phase-dot" />
          <span className="query-shell__interaction-phase-label">
            {interactionPhaseLabel(activeInteraction)}
          </span>
        </div>
        <button
          type="button"
          className="query-shell__interaction-toggle"
          onClick={onToggleExpanded}
        >
          {interactionExpanded ? "Hide details" : "Show details"}
        </button>
      </div>
      {interactionExpanded && dockInteraction ? (
        <ResponseInteractionView
          canvas={dockInteraction}
          onSubmit={(action, state) => onInteractionSubmit?.(activeInteraction, action, state)}
        />
      ) : null}
      {dockPreviewChips.length > 0 ? (
        <div className="query-shell__response-bar-chips">
          {dockPreviewChips.map((chip) =>
            chip.tone === "interactive" ? (
              <button
                key={chip.key}
                type="button"
                className="query-shell__preview-chip query-shell__preview-chip--interactive"
                onClick={() => onPreviewClick(chip)}
                title={chip.detail || chip.label}
              >
                <span className="query-shell__preview-chip-label">{chip.label}</span>
                {chip.detail ? <span className="query-shell__preview-chip-detail">{chip.detail}</span> : null}
              </button>
            ) : (
              <span key={chip.key} className="query-shell__preview-chip" title={chip.detail || chip.label}>
                <span className="query-shell__preview-chip-label">{chip.label}</span>
                {chip.detail ? <span className="query-shell__preview-chip-detail">{chip.detail}</span> : null}
              </span>
            ),
          )}
        </div>
      ) : null}
    </div>
  );
}
