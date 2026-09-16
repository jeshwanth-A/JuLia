import { forwardRef, type CSSProperties, type HTMLAttributes } from "react";

import { classNames } from "./classNames";

export interface PanelProps extends HTMLAttributes<HTMLElement> {
  label?: string;
}

const panelStyle: CSSProperties = {
  background: "var(--app-surface-muted)",
  border: "none",
  borderRadius: "var(--app-panel-radius, 8px)",
  boxShadow: "var(--shadow-soft)",
  padding: "1.15rem",
};

export const Panel = forwardRef<HTMLElement, PanelProps>(function Panel(
  { className, style, label, ...props },
  ref,
) {
  const ariaLabel = props["aria-label"] ?? label;

  return (
    <section
      {...props}
      ref={ref}
      role={props.role ?? "region"}
      aria-label={ariaLabel}
      className={classNames("ui-panel", className)}
      style={{ ...panelStyle, ...style }}
    />
  );
});

Panel.displayName = "Panel";
