"use client";

import { ForgeIrb } from "./ForgeIrb";
import type { ForgeIrbActionHandler, ForgeIrbCanvas } from "@/types/forgeIrb";

interface ForgeIrbInlineProps {
  canvas: ForgeIrbCanvas;
  defaultExpanded?: boolean;
  onAction?: ForgeIrbActionHandler;
}

export function ForgeIrbInline({ canvas, defaultExpanded, onAction }: ForgeIrbInlineProps) {
  return (
    <div className="irb-inline">
      <ForgeIrb
        canvas={canvas}
        defaultExpanded={defaultExpanded}
        onAction={onAction}
        variant="inline"
      />
    </div>
  );
}
