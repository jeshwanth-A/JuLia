"use client";

import { ForgeIrb } from "./ForgeIrb";
import type { ForgeIrbActionHandler, ForgeIrbCanvas } from "@/types/forgeIrb";

interface ForgeIrbDockProps {
  activeIrb: ForgeIrbCanvas;
  expanded: boolean;
  onAction?: ForgeIrbActionHandler;
  onToggleExpanded: () => void;
}

export function ForgeIrbDock({
  activeIrb,
  expanded,
  onAction,
  onToggleExpanded,
}: ForgeIrbDockProps) {
  return (
    <div className="irb-dock">
      <ForgeIrb
        canvas={activeIrb}
        defaultExpanded={expanded}
        onAction={onAction}
        onToggleExpanded={onToggleExpanded}
        variant={expanded ? "inline" : "dock"}
      />
    </div>
  );
}
