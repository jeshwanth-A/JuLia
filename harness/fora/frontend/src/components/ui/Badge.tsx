import { forwardRef, type CSSProperties, type HTMLAttributes } from "react";

import { classNames } from "./classNames";

type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
}

const baseStyle: CSSProperties = {
  alignItems: "center",
  background: "rgba(107, 114, 128, 0.14)",
  border: "none",
  borderRadius: "var(--app-badge-radius, 6px)",
  color: "var(--app-text)",
  display: "inline-flex",
  fontSize: "0.73rem",
  fontWeight: 600,
  lineHeight: 1,
  minHeight: 20,
  padding: "0.2rem 0.5rem",
};

const toneStyles: Record<BadgeTone, CSSProperties> = {
  neutral: {},
  info: {
    background: "color-mix(in srgb, var(--app-accent, #6366f1) 16%, transparent)",
    color: "var(--app-accent, #4338ca)",
  },
  success: {
    background: "color-mix(in srgb, var(--app-success, #10b981) 16%, transparent)",
    color: "var(--app-success, #047857)",
  },
  warning: {
    background: "color-mix(in srgb, var(--app-warning, #f59e0b) 18%, transparent)",
    color: "var(--app-warning, #b45309)",
  },
  danger: {
    background: "color-mix(in srgb, var(--app-error, #ef4444) 16%, transparent)",
    color: "var(--app-error, #b91c1c)",
  },
};

export const Badge = forwardRef<HTMLSpanElement, BadgeProps>(function Badge(
  { className, style, tone = "neutral", ...props },
  ref,
) {
  return (
    <span
      {...props}
      ref={ref}
      role={props.role ?? "status"}
      aria-live={props["aria-live"] ?? "polite"}
      className={classNames("ui-badge", className)}
      style={{ ...baseStyle, ...toneStyles[tone], ...style }}
    />
  );
});

Badge.displayName = "Badge";
