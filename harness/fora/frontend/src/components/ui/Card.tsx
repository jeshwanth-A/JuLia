import { forwardRef, type CSSProperties, type HTMLAttributes } from "react";

import { classNames } from "./classNames";

export type CardProps = HTMLAttributes<HTMLDivElement>;

const cardStyle: CSSProperties = {
  background: "var(--app-surface)",
  border: "1px solid var(--app-border)",
  borderRadius: "var(--app-card-radius, 8px)",
  boxShadow: "none",
  padding: "1rem",
};

export const Card = forwardRef<HTMLDivElement, CardProps>(function Card({ className, style, ...props }, ref) {
  return (
    <div
      {...props}
      ref={ref}
      role={props.role ?? "group"}
      className={classNames("ui-card", className)}
      style={{ ...cardStyle, ...style }}
    />
  );
});

Card.displayName = "Card";
