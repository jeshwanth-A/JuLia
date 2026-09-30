import { forwardRef, type CSSProperties, type InputHTMLAttributes } from "react";

import { classNames } from "./classNames";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
}

const inputStyle: CSSProperties = {
  appearance: "none",
  background: "var(--app-surface-muted)",
  border: "none",
  borderRadius: "var(--app-input-radius, 6px)",
  boxShadow: "inset 0 0 0 1px var(--app-border)",
  color: "var(--app-text)",
  fontSize: "0.875rem",
  lineHeight: 1.4,
  minHeight: 32,
  padding: "0.4rem 0.7rem",
  width: "100%",
};

const disabledStyle: CSSProperties = {
  cursor: "not-allowed",
  opacity: 0.5,
};

const invalidStyle: CSSProperties = {
  boxShadow: "inset 0 0 0 1px var(--danger, rgb(239, 68, 68))",
};

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { className, style, disabled, invalid = false, type = "text", ...props },
  ref,
) {
  const ariaDisabled = props["aria-disabled"] ?? (disabled ? true : undefined);
  const ariaInvalid = props["aria-invalid"] ?? (invalid ? true : undefined);

  return (
    <input
      {...props}
      ref={ref}
      type={type}
      disabled={disabled}
      aria-disabled={ariaDisabled}
      aria-invalid={ariaInvalid}
      className={classNames(
        "ui-input",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed",
        className,
      )}
      style={{ ...inputStyle, ...(invalid ? invalidStyle : {}), ...(disabled ? disabledStyle : {}), ...style }}
    />
  );
});

Input.displayName = "Input";
