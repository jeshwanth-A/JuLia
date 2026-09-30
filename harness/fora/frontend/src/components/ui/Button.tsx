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
  boxShadow: "none",
  cursor: "pointer",
  fontSize: "0.85rem",
  fontWeight: 600,
  lineHeight: 1.2,
  minHeight: 32,
  padding: "0.45rem 0.9rem",
  transition: "background-color 140ms ease, color 140ms ease, opacity 140ms ease, filter 140ms ease",
};

const toneStyles: Record<ButtonTone, CSSProperties> = {
  primary: {
    background: "var(--primary)",
    color: "var(--text-on-primary)",
  },
  secondary: {
    background: "var(--app-surface)",
    color: "var(--app-text)",
    boxShadow: "inset 0 0 0 1px var(--app-border)",
  },
  ghost: {
    background: "transparent",
    color: "var(--app-text)",
  },
  danger: {
    background: "var(--danger)",
    color: "var(--text-on-primary)",
  },
};

const disabledStyle: CSSProperties = {
  cursor: "not-allowed",
  opacity: 0.5,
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
      className={classNames(
        "ui-button",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
        "disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none",
        className,
      )}
      style={{ ...baseStyle, ...toneStyles[tone], ...(disabled ? disabledStyle : {}), ...style }}
    />
  );
});

Button.displayName = "Button";
