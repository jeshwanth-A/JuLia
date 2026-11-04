"use client";

import type { CSSProperties } from "react";

export type WorkspaceSigilKind = "file" | "tool" | "agent";

interface WorkspaceSigilProps {
  kind: WorkspaceSigilKind;
  className?: string;
  label?: string;
  size?: number;
  tone?: "default" | "muted" | "accent";
}

function innerShape(kind: WorkspaceSigilKind) {
  switch (kind) {
    case "tool":
      return <path d="M12 8.35 15.8 14.75H8.2z" />;
    case "agent":
      return <path d="M12 7.25 16.75 12 12 16.75 7.25 12z" />;
    case "file":
    default:
      return <rect x="8.1" y="8.1" width="7.8" height="7.8" rx="1.6" />;
  }
}

export function WorkspaceSigil({
  kind,
  className,
  label,
  size = 18,
  tone = "default",
}: WorkspaceSigilProps) {
  const style = { "--workspace-sigil-size": `${size}px` } as CSSProperties;

  return (
    <span
      aria-hidden={label ? undefined : true}
      aria-label={label}
      className={`workspace-sigil workspace-sigil--${tone}${className ? ` ${className}` : ""}`}
      role={label ? "img" : undefined}
      style={style}
    >
      <svg
        aria-hidden="true"
        fill="none"
        focusable="false"
        viewBox="0 0 24 24"
        width={size}
        height={size}
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <circle cx="12" cy="12" r="9.2" />
        {innerShape(kind)}
      </svg>
    </span>
  );
}
