"use client";

import { ForgeIrb } from "./ForgeIrb";
import type { ForgeIrbActionHandler, ForgeIrbCanvas } from "@/types/forgeIrb";

interface ForgeIrbInlineProps {
  canvas: ForgeIrbCanvas;
  defaultExpanded?: boolean;
  onAction?: ForgeIrbActionHandler;
}

export function ForgeIrbInline({ canvas, defaultExpanded, onAction }: ForgeIrbInlineProps) {
  const expanded =
    defaultExpanded
    ?? ["waiting", "open", "filled", "blocked", "auto_submitted"].includes(
      String(canvas.status || "").toLowerCase(),
    );

  return (
    <div className="irb-inline" data-irb-id={canvas.irb_id}>
      <ForgeIrb
        canvas={canvas}
        defaultExpanded={expanded}
        onAction={onAction}
        variant="inline"
      />
    </div>
  );
}
