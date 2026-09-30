"use client";

import { useRef, useState } from "react";

import { nextChipGesture, type SessionIrbChip } from "./sessionChrome";

type Props = {
  chips: SessionIrbChip[];
  onScrollTo: (chip: SessionIrbChip) => void;
  onOpenOverview: (chip: SessionIrbChip) => void;
};

export function IrbChipStrip({ chips, onScrollTo, onOpenOverview }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);

  const nudge = (direction: -1 | 1) => {
    const node = scrollerRef.current;
    if (!node) return;
    node.scrollBy({ left: direction * Math.max(160, node.clientWidth * 0.6), behavior: "smooth" });
  };

  return (
    <div className="irb-chip-strip">
      <button
        aria-label="Previous IRBs"
        className="irb-chip-strip__arrow"
        title="Previous IRBs"
        onClick={() => nudge(-1)}
        type="button"
      >
        ←
      </button>
      <div className="irb-chip-strip__scroller" ref={scrollerRef}>
        {chips.map((chip) => (
          <button
            aria-pressed={selectedId === chip.irbId}
            className={
              selectedId === chip.irbId
                ? "irb-chip-strip__chip irb-chip-strip__chip--selected"
                : "irb-chip-strip__chip"
            }
            key={chip.key}
            onClick={() => {
              const gesture = nextChipGesture(selectedId, chip.irbId);
              if (gesture === "overview") {
                onOpenOverview(chip);
                return;
              }
              setSelectedId(chip.irbId);
              onScrollTo(chip);
            }}
            type="button"
          >
            {chip.label}
          </button>
        ))}
      </div>
      <button
        aria-label="Next IRBs"
        className="irb-chip-strip__arrow"
        title="Next IRBs"
        onClick={() => nudge(1)}
        type="button"
      >
        →
      </button>
    </div>
  );
}
