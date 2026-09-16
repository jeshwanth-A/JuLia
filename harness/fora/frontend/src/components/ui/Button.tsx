import { forwardRef, type ButtonHTMLAttributes, type CSSProperties } from "react";

import { classNames } from "./classNames";

type ButtonTone = "primary" | "secondary" | "ghost" | "danger";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: ButtonTone;
}

const baseStyle: CSSProperties = {
  appearance: "none",
  border: "none",
  borderRadius: "var(--app-btn-radius, 6px)",
  boxShadow: "var(--shadow-soft)",
  cursor: "pointer",
  fontSize: "0.9rem",
  fontWeight: 600,
  lineHeight: 1.2,
  padding: "0.7rem 1.1rem",
  transition: "transform 140ms ease, box-shadow 140ms ease, filter 140ms ease",
};

const toneStyles: Record<ButtonTone, CSSProperties> = {
  primary: {
    background: "var(--primary)",
    color: "var(--text-on-primary)",
    boxShadow: "var(--shadow-glow)",
  },
  secondary: {
    background: "var(--app-surface)",
    color: "var(--app-text)",
  },
  ghost: {
    background: "rgba(99, 102, 241, 0.11)",
    color: "var(--app-text)",
  },
  danger: {
    background: "var(--danger)",
    color: "var(--text-on-primary)",
  },
};

const disabledStyle: CSSProperties = {
  cursor: "not-allowed",
  filter: "grayscale(0.2)",
  opacity: 0.62,
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, tone = "secondary", type = "button", style, disabled, ...props },
  ref,
) {
  const ariaDisabled = props["aria-disabled"] ?? (disabled ? true : undefined);

  return (
    <button
      {...props}
      ref={ref}
      type={type}
      disabled={disabled}
      aria-disabled={ariaDisabled}
      className={classNames("ui-button", className)}
      style={{ ...baseStyle, ...toneStyles[tone], ...(disabled ? disabledStyle : {}), ...style }}
    />
  );
});

Button.displayName = "Button";
