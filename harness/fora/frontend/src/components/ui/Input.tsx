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
  boxShadow: "var(--shadow-soft)",
  minHeight: 40,
  padding: "0.6rem 0.85rem",
  width: "100%",
};

const disabledStyle: CSSProperties = {
  cursor: "not-allowed",
  opacity: 0.7,
};

const invalidStyle: CSSProperties = {
  boxShadow: "0 0 0 2px rgba(239, 68, 68, 0.2), var(--shadow-soft)",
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
      className={classNames("ui-input", className)}
      style={{ ...inputStyle, ...(invalid ? invalidStyle : {}), ...(disabled ? disabledStyle : {}), ...style }}
    />
  );
});

Input.displayName = "Input";
