import Image from "next/image";
import { forwardRef, type CSSProperties, type HTMLAttributes, type ReactNode } from "react";

import { classNames } from "./classNames";

export interface AvatarProps extends Omit<HTMLAttributes<HTMLDivElement>, "children"> {
  src?: string;
  alt?: string;
  name?: string;
  size?: number;
  children?: ReactNode;
}

function initialsFromName(name?: string): string {
  if (!name) return "?";
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((token) => token[0]?.toUpperCase() ?? "");
  return parts.join("") || "?";
}

export const Avatar = forwardRef<HTMLDivElement, AvatarProps>(function Avatar(
  { className, style, src, alt, name, size = 40, children, ...props },
  ref,
) {
  const fallback = children ?? initialsFromName(name);
  const ariaLabel = props["aria-label"] ?? alt ?? name ?? "Avatar";

  const avatarStyle: CSSProperties = {
    alignItems: "center",
    background: "linear-gradient(135deg, rgba(99, 102, 241, 0.22), rgba(70, 67, 239, 0.28))",
    border: "none",
    borderRadius: "var(--radius-md, 6px)",
    boxShadow: "var(--shadow-soft)",
    color: "var(--app-text)",
    display: "inline-flex",
    fontSize: Math.max(12, Math.floor(size * 0.36)),
    fontWeight: 700,
    height: size,
    justifyContent: "center",
    lineHeight: 1,
    overflow: "hidden",
    position: "relative",
    width: size,
  };

  return (
    <div
      {...props}
      ref={ref}
      role={props.role ?? "img"}
      aria-label={ariaLabel}
      className={classNames("ui-avatar", className)}
      style={{ ...avatarStyle, ...style }}
    >
      {src ? (
        <Image
          alt=""
          aria-hidden="true"
          src={src}
          width={size}
          height={size}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      ) : (
        <span aria-hidden="true">{fallback}</span>
      )}
    </div>
  );
});

Avatar.displayName = "Avatar";
