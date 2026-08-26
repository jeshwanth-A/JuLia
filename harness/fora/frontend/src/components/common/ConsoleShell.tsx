"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { getCurrentUser, type AuthUser } from "@/lib/api";

interface ConsoleNavLink {
  href: string;
  label: string;
  note: string;
}

interface ConsoleShellProps {
  eyebrow: string;
  title: string;
  description: string;
  navLinks: ConsoleNavLink[];
  footerLink: {
    href: string;
    label: string;
  };
  utilityLinks?: Array<{
    href: string;
    label: string;
  }>;
  children: React.ReactNode;
}

function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function getAccessLabel(user: AuthUser | null): string {
  if (!user) return "Console";
  if (user.is_admin && user.is_seller) return "Developer";
  if (user.is_admin) return "Admin";
  if (user.is_seller) return "Seller";
  return "User";
}

export function ConsoleShell({
  eyebrow,
  title,
  description,
  navLinks,
  footerLink,
  utilityLinks = [],
  children,
}: ConsoleShellProps) {
  const pathname = usePathname() ?? "";
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    let mounted = true;
    void getCurrentUser()
      .then((response) => {
        if (mounted) {
          setUser(response.user);
        }
      })
      .catch(() => {
        if (mounted) {
          setUser(null);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const activeLabel = useMemo(
    () => navLinks.find((link) => isActivePath(pathname, link.href))?.label ?? title,
    [navLinks, pathname, title],
  );

  return (
    <div className="console-shell app-bg">
      <aside className="console-sidebar app-border">
        <div className="console-brand">
          <span className="console-eyebrow">{eyebrow}</span>
          <h1 className="console-brand__title">{title}</h1>
          <p className="console-brand__copy">{description}</p>
        </div>

        <nav aria-label={`${title} navigation`} className="console-nav">
          {navLinks.map((link) => {
            const active = isActivePath(pathname, link.href);
            return (
              <Link
                className={`console-nav__link${active ? " console-nav__link--active" : ""}`}
                href={link.href}
                key={link.href}
              >
                <span className="console-nav__label">{link.label}</span>
                <span className="console-nav__note">{link.note}</span>
              </Link>
            );
          })}
        </nav>

        <div className="console-sidebar__footer app-border">
          <div className="console-sidebar__identity">
            <div className="route-inline" style={{ gap: 8 }}>
              <span className="route-chip">{getAccessLabel(user)}</span>
            </div>
            <strong className="console-sidebar__name">{user?.name || title}</strong>
            <span className="console-sidebar__email">{user?.email || "Operational workspace"}</span>
          </div>

          <div className="console-sidebar__links">
            {utilityLinks.map((link) => (
              <Link className="console-sidebar__utility" href={link.href} key={link.href}>
                {link.label}
              </Link>
            ))}
            <Link className="route-btn route-btn--secondary route-btn--small" href={footerLink.href}>
              {footerLink.label}
            </Link>
          </div>
        </div>
      </aside>

      <div className="console-main">
        <header className="console-topbar app-border">
          <div className="console-topbar__copy">
            <span className="console-topbar__label">{eyebrow}</span>
            <strong className="console-topbar__title">{activeLabel}</strong>
          </div>

          <div className="console-topbar__actions">
            {utilityLinks.map((link) => (
              <Link className="route-link console-topbar__link" href={link.href} key={link.href}>
                {link.label}
              </Link>
            ))}
            <Link className="route-btn route-btn--secondary route-btn--small" href={footerLink.href}>
              {footerLink.label}
            </Link>
          </div>
        </header>

        <div className="console-content">{children}</div>
      </div>
    </div>
  );
}
