"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  disableDevBypassMode,
  getCurrentUser,
  getSubscriptionStatus,
  logoutAuth,
  type AuthUser,
  type SubscriptionStatus,
} from "@/lib/api";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
import { getForgeRuntimeModeLabel, shouldShowCloudSurfaces } from "@/lib/forgeRuntimeMode";

interface AppHeaderProps {
  title: string;
  subtitle?: string;
  backLink?: {
    href: string;
    label: string;
  };
  children?: React.ReactNode;
}

function isLinkActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function getAccessLabel(user: AuthUser | null): string {
  if (!user) {
    return "Account";
  }
  if (user.is_admin && user.is_seller) {
    return "Developer";
  }
  if (user.is_admin) {
    return "Admin";
  }
  if (user.is_seller) {
    return "Seller";
  }
  return "Buyer";
}

export function AppHeader({ title, subtitle, backLink, children }: AppHeaderProps) {
  const pathname = usePathname() ?? "";
  const menuRef = useRef<HTMLDivElement | null>(null);
  const runtimeMode = useForgeRuntimeMode();
  const showCloudSurfaces = shouldShowCloudSurfaces(runtimeMode);

  const [user, setUser] = useState<AuthUser | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const [userResp, subResp] = await Promise.all([getCurrentUser(), getSubscriptionStatus()]);
        if (mounted) {
          setUser(userResp.user);
          setSubscription(subResp);
        }
      } catch {
        // Ignore header bootstrap failures and keep navigation minimal.
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) {
      return;
    }
    const handlePointerDown = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    window.addEventListener("mousedown", handlePointerDown);
    return () => window.removeEventListener("mousedown", handlePointerDown);
  }, [menuOpen]);

  const handleLogout = async () => {
    try {
      await logoutAuth();
    } catch {
      // Local dev bypass can intentionally skip the auth cookie path.
    } finally {
      disableDevBypassMode();
      window.location.href = "/login";
    }
  };

  const navLinks = useMemo(() => {
    const links = [
      { href: "/workspace", label: "Workspace" },
      { href: "/projects", label: "Projects" },
    ];
    // Store nav link is cloud-only (packages router not mounted in desktop).
    if (showCloudSurfaces) {
      links.push({ href: "/plugins", label: "Store" });
    }
    return links;
  }, [showCloudSurfaces]);

  const planName = subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE";
  const accessLabel = getAccessLabel(user);
  const runtimeModeLabel = getForgeRuntimeModeLabel(runtimeMode);
  const userInitial = user?.name
    ? user.name.charAt(0).toUpperCase()
    : user?.email
      ? user.email.charAt(0).toUpperCase()
      : "?";
  const roleChips = user?.roles?.length ? user.roles : ["buyer"];

  return (
    <header className="route-header app-border">
      <div className="app-header-copy">
        {backLink ? (
          <Link className="route-link route-link--back" href={backLink.href}>
            &larr; {backLink.label}
          </Link>
        ) : null}
        <h1 className="route-title">{title}</h1>
        {subtitle ? <p className="route-subtitle">{subtitle}</p> : null}
      </div>

      <div className="route-actions app-header-actions">
        {children}

        <Link className="route-btn route-btn--primary route-btn--small" href="/workspace?panel=projects&new=1">
          New Project
        </Link>

        <Link
          className="route-link app-header-nav-link"
          href="/settings"
          title="Settings"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ display: "inline-block", verticalAlign: "middle" }}>
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
        </Link>

        {navLinks.map((link) => {
          const active = isLinkActive(pathname, link.href);
          return (
            <Link
              key={link.href}
              className={`route-link app-header-nav-link${active ? " app-header-nav-link--active" : ""}`}
              href={link.href}
            >
              {link.label}
            </Link>
          );
        })}

        <div className="route-inline app-header-meta">
          {/* Plan/subscription chip is cloud-only */}
          {showCloudSurfaces ? (
            <span className="route-chip" title="Current plan">
              {planName}
            </span>
          ) : null}
          <span className="route-chip">{runtimeModeLabel}</span>
          {showCloudSurfaces ? <span className="route-chip">{accessLabel}</span> : null}

          <div className="app-header-menu" ref={menuRef}>
            <button
              type="button"
              className="app-header-avatar"
              onClick={() => setMenuOpen((current) => !current)}
              aria-label="Account menu"
              aria-expanded={menuOpen}
            >
              {userInitial}
            </button>

            {menuOpen ? (
              <div className="app-header-menu-card app-bg app-border">
                <div className="app-header-menu-card__identity">
                  <div className="app-header-menu-card__name">{user?.name || "Account"}</div>
                  <div className="app-header-menu-card__email">{user?.email || "Not signed in"}</div>
                  <div className="route-inline app-header-role-list">
                    {roleChips.map((role) => (
                      <span className="route-chip" key={role}>
                        {role}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="app-header-menu-card__links">
                  <Link className="app-header-menu-link" href="/settings">
                    Settings
                  </Link>
                  {/* Seller, Admin, and Log Out are cloud-only */}
                  {showCloudSurfaces && user?.is_seller ? (
                    <Link className="app-header-menu-link" href="/seller">
                      Seller Console
                    </Link>
                  ) : null}
                  {showCloudSurfaces && user?.is_admin ? (
                    <Link className="app-header-menu-link" href="/admin">
                      Admin Backoffice
                    </Link>
                  ) : null}
                  {showCloudSurfaces ? (
                    <button type="button" className="app-header-menu-link app-header-menu-link--button" onClick={handleLogout}>
                      Log Out
                    </button>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </header>
  );
}
