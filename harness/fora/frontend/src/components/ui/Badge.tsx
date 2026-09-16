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
  minHeight: 24,
  padding: "0.2rem 0.6rem",
};

const toneStyles: Record<BadgeTone, CSSProperties> = {
  neutral: {},
  info: {
    background: "rgba(99, 102, 241, 0.16)",
    color: "#4338ca",
  },
  success: {
    background: "rgba(16, 185, 129, 0.16)",
    color: "#047857",
  },
  warning: {
    background: "rgba(245, 158, 11, 0.18)",
    color: "#b45309",
  },
  danger: {
    background: "rgba(239, 68, 68, 0.16)",
    color: "#b91c1c",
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
