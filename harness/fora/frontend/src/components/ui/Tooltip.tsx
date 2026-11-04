"use client";

import {
  cloneElement,
  isValidElement,
  useId,
  useState,
  type CSSProperties,
  type FocusEvent,
  type HTMLAttributes,
  type KeyboardEvent,
  type MouseEvent,
  type ReactElement,
  type ReactNode,
} from "react";

import { classNames } from "./classNames";

type TooltipSide = "top" | "bottom";
type TooltipAlign = "start" | "center" | "end";

export interface TooltipProps extends Omit<HTMLAttributes<HTMLSpanElement>, "children" | "content"> {
  content: ReactNode;
  children: ReactNode;
  side?: TooltipSide;
  align?: TooltipAlign;
  contentClassName?: string;
}

const wrapperStyle: CSSProperties = {
  display: "inline-flex",
  position: "relative",
};

const triggerStyle: CSSProperties = {
  display: "inline-flex",
  outline: "none",
};

const bubbleStyle: CSSProperties = {
  background: "var(--app-surface)",
  border: "none",
  borderRadius: "var(--radius-md, 6px)",
  boxShadow: "var(--shadow-float)",
  color: "var(--app-text)",
  fontSize: "0.76rem",
  maxWidth: 260,
  padding: "0.45rem 0.6rem",
  pointerEvents: "none",
  position: "absolute",
  whiteSpace: "nowrap",
  zIndex: 80,
};

function horizontalPosition(align: TooltipAlign): CSSProperties {
  if (align === "start") {
    return { left: 0 };
  }
  if (align === "end") {
    return { right: 0 };
  }
  return { left: "50%", transform: "translateX(-50%)" };
}

function verticalPosition(side: TooltipSide): CSSProperties {
  if (side === "bottom") {
    return { top: "calc(100% + 8px)" };
  }
  return { bottom: "calc(100% + 8px)" };
}

function isFocusableChild(node: ReactNode): node is ReactElement<Record<string, unknown>> {
  if (!isValidElement<Record<string, unknown>>(node) || typeof node.type !== "string") return false;
  const { disabled, href, tabIndex } = node.props;
  if (disabled) return false;
  return (
    ["button", "input", "select", "textarea"].includes(node.type)
    || (node.type === "a" && typeof href === "string")
    || (typeof tabIndex === "number" && tabIndex >= 0)
  );
}

export function Tooltip({
  className,
  contentClassName,
  content,
  children,
  side = "top",
  align = "center",
  style,
  onMouseEnter,
  onMouseLeave,
  onFocus,
  onBlur,
  onKeyDown,
  ...props
}: TooltipProps) {
  const tooltipId = useId();
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const open = !dismissed && (hovered || focused);

  const handleMouseEnter = (event: MouseEvent<HTMLSpanElement>) => {
    onMouseEnter?.(event);
    setHovered(true);
    setDismissed(false);
  };

  const handleMouseLeave = (event: MouseEvent<HTMLSpanElement>) => {
    onMouseLeave?.(event);
    setHovered(false);
  };

  const handleFocus = (event: FocusEvent<HTMLSpanElement>) => {
    onFocus?.(event);
    setFocused(true);
    setDismissed(false);
  };

  const handleBlur = (event: FocusEvent<HTMLSpanElement>) => {
    onBlur?.(event);
    setFocused(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLSpanElement>) => {
    onKeyDown?.(event);
    if (event.key === "Escape") {
      setDismissed(true);
    }
  };

  const focusableChild = isFocusableChild(children);
  const triggerChildren = focusableChild
    ? cloneElement(children, {
        "aria-describedby": [children.props["aria-describedby"], open ? tooltipId : undefined].filter(Boolean).join(" ") || undefined,
      })
    : children;

  return (
    <span
      {...props}
      className={classNames("ui-tooltip", className)}
      style={{ ...wrapperStyle, ...style }}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onFocus={handleFocus}
      onBlur={handleBlur}
      onKeyDown={handleKeyDown}
    >
      <span aria-describedby={!focusableChild && open ? tooltipId : undefined} style={triggerStyle} tabIndex={focusableChild ? undefined : 0}>
        {triggerChildren}
      </span>
      {open ? (
        <span
          id={tooltipId}
          role="tooltip"
          className={classNames("ui-tooltip__content", contentClassName)}
          style={{ ...bubbleStyle, ...verticalPosition(side), ...horizontalPosition(align) }}
        >
          {content}
        </span>
      ) : null}
    </span>
  );
}
