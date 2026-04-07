"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import type { AuthUser } from "@/lib/api";

interface SettingsSidebarProps {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isSigningOut?: boolean;
  onSignOut?: () => void;
}

interface SettingsNavItem {
  href: string;
  label: string;
  note: string;
}

interface SettingsNavSection {
  title: string;
  items: SettingsNavItem[];
}

function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function getAccessLabel(user: AuthUser | null): string {
  if (!user) {
    return "Guest";
  }
  if (user.is_admin) {
    return "Admin";
  }
  if (user.is_seller) {
    return "Seller";
  }
  return "User";
}

function buildRoleSection(user: AuthUser | null, isAuthenticated: boolean): SettingsNavSection | null {
  const items: SettingsNavItem[] = [];

  if (isAuthenticated) {
    items.push({
      href: "/workspace",
      label: "Open Workspace",
      note: "Return to sessions, files, and active runs.",
    });
  }

  if (user?.is_admin) {
    items.push(
      { href: "/admin", label: "Dashboard", note: "Marketplace health and operations." },
      { href: "/admin/submissions", label: "Submissions", note: "Review new seller releases." },
      { href: "/admin/sellers", label: "Sellers", note: "Manage creator accounts and trust." },
    );
  } else if (user?.is_seller) {
    items.push(
      { href: "/seller", label: "Seller Console", note: "Sales, payouts, and alerts." },
      { href: "/seller/listings", label: "Listings", note: "Create and manage packages." },
      { href: "/seller/settings", label: "Seller Settings", note: "Public seller profile and compliance." },
      { href: "/seller/onboarding", label: "Payouts & Tax", note: "Stripe onboarding and tax readiness." },
    );
  } else if (isAuthenticated) {
    items.push({
      href: "/seller/onboarding",
      label: "Become Seller",
      note: "Start payouts, tax, and marketplace onboarding.",
    });
  }

  if (!items.length) {
    return null;
  }

  return {
    title: "Role Routes",
    items,
  };
}

export function SettingsSidebar({ user, isAuthenticated, isSigningOut = false, onSignOut }: SettingsSidebarProps) {
  const pathname = usePathname() ?? "";
  const roleChips = user?.roles?.length ? user.roles : [isAuthenticated ? "user" : "guest"];
  const roleSection = buildRoleSection(user, isAuthenticated);
  const sections: SettingsNavSection[] = [
    {
      title: "Settings",
      items: [
        { href: "/settings", label: "Overview", note: "Account, workspace, and access controls." },
        { href: "/settings/personalization", label: "Personalization", note: "Behavior, tone, and learning preferences." },
        { href: "/projects", label: "Projects", note: "Open the full projects page for search, sorting, and bulk actions." },
      ],
    },
    ...(roleSection ? [roleSection] : []),
  ];

  return (
    <aside className="settings-sidebar">
      <section className="settings-sidebar__card app-border app-bg">
        <div className="settings-sidebar__eyebrow">Settings</div>
        <h2 className="settings-sidebar__title">{user?.name || (isAuthenticated ? "Your account" : "Guest access")}</h2>
        <p className="settings-sidebar__copy">
          {isAuthenticated
            ? "Everything important is surfaced here: account controls, workspace defaults, and role-aware routes."
            : "Sign in to unlock account, seller, and admin settings."}
        </p>
        <div className="route-inline" style={{ gap: 8 }}>
          <span className="route-chip">{getAccessLabel(user)}</span>
          {roleChips.map((role) => (
            <span className="route-chip" key={role}>{role}</span>
          ))}
        </div>
      </section>

      {sections.map((section) => (
        <section className="settings-sidebar__card app-border app-bg" key={section.title}>
          <div className="settings-sidebar__section-title">{section.title}</div>
          <div className="settings-sidebar__nav-list">
            {section.items.map((item) => {
              const active = isActivePath(pathname, item.href);
              return (
                <Link
                  className={`settings-sidebar__nav-link${active ? " settings-sidebar__nav-link--active" : ""}`}
                  href={item.href}
                  key={item.href}
                >
                  <span className="settings-sidebar__nav-label">{item.label}</span>
                  <span className="settings-sidebar__nav-note">{item.note}</span>
                </Link>
              );
            })}
          </div>
        </section>
      ))}

      <section className="settings-sidebar__card app-border app-bg">
        <div className="settings-sidebar__section-title">Session</div>
        <div className="settings-sidebar__actions">
          {isAuthenticated ? (
            <>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/login">
                Switch account
              </Link>
              {onSignOut ? (
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  disabled={isSigningOut}
                  onClick={onSignOut}
                  type="button"
                >
                  {isSigningOut ? "Logging out..." : "Log out"}
                </button>
              ) : null}
            </>
          ) : (
            <>
              <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/settings">
                Log in
              </Link>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
                Create account
              </Link>
            </>
          )}
        </div>
      </section>
    </aside>
  );
}
