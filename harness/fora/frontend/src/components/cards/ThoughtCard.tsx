"use client";

import { useState } from "react";

interface ThoughtCardProps {
  thought: string;
  stepIndex: number;
}

export function ThoughtCard({ thought, stepIndex }: ThoughtCardProps) {
  const [expanded, setExpanded] = useState(false);
  const text = thought.trim() || "(No reasoning text provided)";

  return (
    <article className="ui-block-card">
      <header className="flex items-center justify-between gap-2 px-3 py-2">
        <div className="text-xs font-semibold uppercase tracking-wide app-muted">Thought {stepIndex}</div>
        <button
          className="route-btn route-btn--small route-btn--secondary"
          onClick={() => setExpanded((current) => !current)}
          type="button"
        >
          {expanded ? "Collapse" : "Expand"}
        </button>
      </header>
      {expanded && <p className="border-t app-border px-3 py-2 text-sm">{text}</p>}
    </article>
  );
}
