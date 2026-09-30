"use client";

import {
  useId,
  useState,
  type CSSProperties,
  type FocusEvent,
  type HTMLAttributes,
  type MouseEvent,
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
  borderRadius: 4,
  display: "inline-flex",
};

const bubbleStyle: CSSProperties = {
  background: "var(--app-surface)",
  border: "1px solid var(--app-border)",
  borderRadius: "var(--radius-md, 6px)",
  boxShadow: "var(--shadow-float)",
  color: "var(--app-text)",
  fontSize: "0.76rem",
  lineHeight: 1.4,
  maxWidth: 260,
  padding: "0.45rem 0.6rem",
  pointerEvents: "none",
  position: "absolute",
  whiteSpace: "normal",
  width: "max-content",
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
  ...props
}: TooltipProps) {
  const tooltipId = useId();
  const [open, setOpen] = useState(false);

  const handleMouseEnter = (event: MouseEvent<HTMLSpanElement>) => {
    onMouseEnter?.(event);
    setOpen(true);
  };

  const handleMouseLeave = (event: MouseEvent<HTMLSpanElement>) => {
    onMouseLeave?.(event);
    setOpen(false);
  };

  const handleFocus = (event: FocusEvent<HTMLSpanElement>) => {
    onFocus?.(event);
    setOpen(true);
  };

  const handleBlur = (event: FocusEvent<HTMLSpanElement>) => {
    onBlur?.(event);
    setOpen(false);
  };

  return (
    <span
      {...props}
      className={classNames("ui-tooltip", className)}
      style={{ ...wrapperStyle, ...style }}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onFocus={handleFocus}
      onBlur={handleBlur}
    >
      <span
        aria-describedby={open ? tooltipId : undefined}
        className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
        style={triggerStyle}
        tabIndex={0}
      >
        {children}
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
