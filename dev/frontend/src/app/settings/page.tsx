"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { RequireForgeName } from "@/components/account/RequireForgeName";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { AppHeader } from "@/components/layout/AppHeader";
import { SettingsSidebar } from "@/components/settings/SettingsSidebar";
import { useAuth } from "@/hooks/useAuth";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import {
  CORE_THEME_OPTIONS,
  FONT_SIZE_MAX,
  FONT_SIZE_MIN,
  WORKSPACE_APPEARANCE_CACHE_KEY,
  WORKSPACE_APPEARANCE_DEFAULTS as DEFAULTS,
  applyWorkspaceAppearance,
  cacheWorkspaceAppearance,
  normalizeAccentColor,
  normalizeCoreTheme,
  normalizeFontFamily,
  normalizeFontSize,
} from "@/lib/workspaceAppearance";
import {
  disableDevBypassMode,
  getSettings,
  getSubscriptionStatus,
  updateSettings,
  type SettingsPayload,
  type SubscriptionStatus,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { buildPathPatch, getErrorMessage, loadCachedSettings } from "@/lib/utils";

type SaveState = "idle" | "saving" | "saved" | "error";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function mergePatch(base: unknown, patch: Record<string, unknown>): SettingsPayload {
  const source = isRecord(base) ? base : {};
  const merged: Record<string, unknown> = { ...source };
  for (const [key, value] of Object.entries(patch)) {
    if (isRecord(value) && isRecord(merged[key])) {
      merged[key] = mergePatch(merged[key], value);
    } else if (isRecord(value)) {
      merged[key] = mergePatch({}, value);
    } else {
      merged[key] = value;
    }
  }
  return merged;
}

function getPathValue(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function getAccessLabel(user: { is_admin: boolean; is_seller: boolean } | null): string {
  if (!user) return "Guest";
  if (user.is_admin && user.is_seller) return "Developer";
  if (user.is_admin) return "Admin";
  if (user.is_seller) return "Seller";
  return "User";
}

function getPlanLabel(subscription: SubscriptionStatus | null): string {
  return subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE";
}

function getUserInitial(user: { name: string; email: string } | null): string {
  const source = user?.name || user?.email || "?";
  return source.charAt(0).toUpperCase();
}

export default function SettingsPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const router = useRouter();
  const { user, isAuthenticated, loading: authLoading, signOut } = useAuth();
  const cachedSettings = loadCachedSettings<SettingsPayload>(WORKSPACE_APPEARANCE_CACHE_KEY);
  const [settings, setSettings] = useState<SettingsPayload | null>(cachedSettings);
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [isLoading, setIsLoading] = useState(cachedSettings === null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [isResetting, setIsResetting] = useState(false);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [confirmSignOutOpen, setConfirmSignOutOpen] = useState(false);
  const [fontFamilyDraft, setFontFamilyDraft] = useState<string>(DEFAULTS.fontFamily);
  const [fontSizeDraft, setFontSizeDraft] = useState<string>(String(DEFAULTS.fontSize));

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    void getSettings(controller.signal)
      .then((payload) => {
        if (!mounted || controller.signal.aborted) return;
        setSettings(payload);
        setFontFamilyDraft(normalizeFontFamily(getPathValue(payload, "core.font_family")));
        setFontSizeDraft(String(normalizeFontSize(getPathValue(payload, "core.font_size"))));
        applyWorkspaceAppearance(payload);
        cacheWorkspaceAppearance(payload);
      })
      .catch((cause) => {
        if (!mounted || controller.signal.aborted) return;
        const message = getErrorMessage(cause, "Failed to load settings.");
        setError(message);
        toast.error(message);
      })
      .finally(() => {
        if (mounted && !controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  useEffect(() => {
    if (authLoading) {
      return;
    }
    if (!isAuthenticated) {
      setSubscription(null);
      return;
    }
    const controller = new AbortController();
    let mounted = true;
    void getSubscriptionStatus(controller.signal)
      .then((response) => {
        if (mounted && !controller.signal.aborted) {
          setSubscription(response);
        }
      })
      .catch(() => {
        if (mounted && !controller.signal.aborted) {
          setSubscription(null);
        }
      });

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [authLoading, isAuthenticated]);

  useEffect(() => {
    if (saveState !== "saved") {
      return;
    }
    const timer = window.setTimeout(() => setSaveState("idle"), 1500);
    return () => window.clearTimeout(timer);
  }, [saveState]);

  useEffect(() => {
    setFontFamilyDraft(normalizeFontFamily(getPathValue(settings, "core.font_family")));
    setFontSizeDraft(String(normalizeFontSize(getPathValue(settings, "core.font_size"))));
  }, [settings]);

  useEffect(() => {
    if (!settings) {
      return;
    }
    applyWorkspaceAppearance(settings);
    cacheWorkspaceAppearance(settings);
  }, [settings]);

  const persistPatch = useCallback(
    async (patch: Record<string, unknown>) => {
      setSaveState("saving");
      setError(null);
      const optimistic = mergePatch(settings, patch);
      setSettings(optimistic);
      applyWorkspaceAppearance(optimistic);
      cacheWorkspaceAppearance(optimistic);
      try {
        const updated = await updateSettings(patch);
        setSettings(updated);
        applyWorkspaceAppearance(updated);
        cacheWorkspaceAppearance(updated);
        setSaveState("saved");
      } catch (cause) {
        const message = getErrorMessage(cause, "Failed to update settings.");
        setError(message);
        setSaveState("error");
        toast.error(message);
      }
    },
    [settings],
  );

  const handleReset = useCallback(async () => {
    setIsResetting(true);
    setConfirmResetOpen(false);
    try {
      await persistPatch({
        core: {
          theme: DEFAULTS.theme,
          font_family: DEFAULTS.fontFamily,
          font_size: DEFAULTS.fontSize,
          accent_color: DEFAULTS.accentColor,
        },
      });
      setFontFamilyDraft(DEFAULTS.fontFamily);
      setFontSizeDraft(String(DEFAULTS.fontSize));
      toast.success("Preferences reset to defaults.");
    } finally {
      setIsResetting(false);
    }
  }, [persistPatch]);

  const handleSignOut = useCallback(async () => {
    setIsSigningOut(true);
    setConfirmSignOutOpen(false);
    try {
      await signOut();
      disableDevBypassMode();
      toast.success("Signed out.");
      router.push("/login?next=/settings");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to sign out."));
    } finally {
      setIsSigningOut(false);
    }
  }, [router, signOut]);

  const theme = normalizeCoreTheme(getPathValue(settings, "core.theme"));
  const fontFamily = normalizeFontFamily(getPathValue(settings, "core.font_family"));
  const fontSize = normalizeFontSize(getPathValue(settings, "core.font_size"));
  const accentColor = normalizeAccentColor(getPathValue(settings, "core.accent_color"));
  const emailOtpOnLogin = Boolean(getPathValue(settings, "security.email_otp_on_login"));
  const navigationItems = [
    { href: "/workspace", label: "Launch Workspace", note: "Return to sessions, files, and active work." },
    { href: "/projects", label: "Projects", note: "Open the full projects page for search, sorting, and bulk actions." },
    { href: "/settings/personalization", label: "Personalization", note: "Behavior, tone, and learning preferences." },
    ...(user?.is_admin
      ? [{ href: "/admin", label: "Admin Backoffice", note: "Operations, moderation, and marketplace health." }]
      : user?.is_seller
        ? [{ href: "/seller", label: "Seller Console", note: "Sales, payouts, listings, and alerts." }]
        : isAuthenticated
          ? [{ href: "/seller/onboarding", label: "Become Seller", note: "Start payouts, tax, and marketplace onboarding." }]
          : []),
  ];

  if (authLoading || isLoading) {
    return (
      <main className="route-shell app-bg">
        <AppHeader title="Settings" subtitle="Loading your control surfaces." backLink={{ href: "/workspace", label: "Back" }} />
        <section className="route-content">
          <div className="route-card">Loading settings...</div>
        </section>
      </main>
    );
  }

  return (
    <RequireForgeName>
      <main className="route-shell app-bg">
      <AppHeader
        title="Settings"
        subtitle="Account controls, workspace defaults, and role-aware routes in one place."
        backLink={{ href: "/workspace", label: "Back" }}
      />
      <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
        {error ? <p className="route-error">{error}</p> : null}
        <ErrorBoundary fallbackDescription="Settings panel crashed while rendering.">
          <div className="settings-shell">
            <SettingsSidebar
              isAuthenticated={isAuthenticated}
              isSigningOut={isSigningOut}
              onSignOut={() => setConfirmSignOutOpen(true)}
              user={user}
            />

            <div className="settings-main">
              <section className="route-card">
                <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                  <div className="route-inline" style={{ alignItems: "center", gap: 16 }}>
                    <div className="app-border" style={{ width: 64, height: 64, borderRadius: 0, display: "flex", alignItems: "center", justifyContent: "center", background: "var(--app-bg-inset)", fontSize: "1.35rem", fontWeight: 700 }}>
                      {getUserInitial(user)}
                    </div>
                    <div className="route-stack" style={{ gap: 6 }}>
                      <div className="ui-block-title" style={{ fontSize: "1.2rem" }}>Profile & access</div>
                      <p className="route-empty" style={{ margin: 0 }}>
                        {user?.name || (isAuthenticated ? "Signed-in account" : "Guest access")}
                        {user?.email ? ` • ${user.email}` : ""}
                      </p>
                      <p className="route-copy" style={{ margin: 0 }}>
                        {isAuthenticated ? "Manage your browser session, role-aware routes, and workspace defaults here." : "Sign in to sync preferences, billing, and role-based controls."}
                      </p>
                      <div className="route-inline" style={{ gap: 8 }}>
                        <span className="route-chip">{getAccessLabel(user)}</span>
                        <span className="route-chip">Plan: {getPlanLabel(subscription)}</span>
                      </div>
                    </div>
                  </div>
                  <div className="route-inline" style={{ gap: 8 }}>
                    <Link className="route-btn route-btn--secondary route-btn--small" href="/projects">Open projects</Link>
                    {isAuthenticated ? (
                      <button className="route-btn route-btn--secondary route-btn--small" disabled={isSigningOut} onClick={() => setConfirmSignOutOpen(true)} type="button">
                        {isSigningOut ? "Signing out..." : "Log out"}
                      </button>
                    ) : (
                      <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/settings">Log in</Link>
                    )}
                  </div>
                </div>
              </section>

              <section className="settings-panel">
                <header className="settings-panel__header">
                  <div className="settings-panel__header-content">
                    <h2 className="settings-panel__title">Role & Navigation</h2>
                    <p className="settings-panel__meta">Fast paths into the exact surfaces this account can use right now.</p>
                  </div>
                </header>
                <div className="settings-panel__content settings-panel__content--expanded">
                  <div className="settings-quick-link-grid">
                    {navigationItems.map((item) => (
                      <Link className="settings-quick-link" href={item.href} key={item.href}>
                        <span className="settings-quick-link__label">{item.label}</span>
                        <span className="settings-quick-link__note">{item.note}</span>
                      </Link>
                    ))}
                  </div>
                </div>
              </section>

              <section className="settings-panel">
                <header className="settings-panel__header">
                  <div className="settings-panel__header-content">
                    <h2 className="settings-panel__title">Workspace Preferences</h2>
                    <p className="settings-panel__meta">These settings control the web workspace presentation for this browser and account.</p>
                  </div>
                  <span className={`settings-save-indicator settings-save-indicator--${saveState}`}>{saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : saveState === "error" ? "Save failed" : "Auto-save on"}</span>
                </header>
                <div className="settings-panel__content settings-panel__content--expanded">
                  <div className="settings-preferences-grid">
                    <div className="route-stack">
                      <div className="route-grid-2">
                        <label className="route-field">
                          <span className="route-label">Theme</span>
                          <select className="route-select" disabled={isResetting} onChange={(event) => void persistPatch(buildPathPatch("core.theme", normalizeCoreTheme(event.target.value)))} value={theme}>
                            {CORE_THEME_OPTIONS.map((option) => (
                              <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                          </select>
                        </label>
                        <label className="route-field">
                          <span className="route-label">Font size</span>
                          <input className="route-input" disabled={isResetting} max={FONT_SIZE_MAX} min={FONT_SIZE_MIN} onBlur={() => void persistPatch(buildPathPatch("core.font_size", normalizeFontSize(fontSizeDraft)))} onChange={(event) => setFontSizeDraft(event.target.value)} type="number" value={fontSizeDraft} />
                        </label>
                        <label className="route-field">
                          <span className="route-label">Font family</span>
                          <input className="route-input" disabled={isResetting} onBlur={() => void persistPatch(buildPathPatch("core.font_family", normalizeFontFamily(fontFamilyDraft)))} onChange={(event) => setFontFamilyDraft(event.target.value)} type="text" value={fontFamilyDraft} />
                        </label>
                        <label className="route-field">
                          <div className="route-inline" style={{ justifyContent: "space-between", gap: 8 }}>
                            <span className="route-label">Accent color</span>
                            <span className="route-chip">{accentColor.toUpperCase()}</span>
                          </div>
                          <input className="route-input" disabled={isResetting} onChange={(event) => void persistPatch(buildPathPatch("core.accent_color", normalizeAccentColor(event.target.value)))} type="color" value={accentColor} />
                        </label>
                      </div>
                      <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
                        <p className="route-copy" style={{ margin: 0 }}>Runtime Agent settings still live in the Workspace panel. This page owns the browser-facing experience only.</p>
                        <button className="route-btn route-btn--secondary route-btn--small" disabled={isResetting} onClick={() => setConfirmResetOpen(true)} type="button">
                          {isResetting ? "Resetting..." : "Reset defaults"}
                        </button>
                      </div>
                    </div>

                    <aside className="settings-preview app-border">
                      <div className="settings-preview__eyebrow">Live preview</div>
                      <div className="settings-preview__canvas" style={{ fontFamily, fontSize: `${fontSize}px`, ["--settings-preview-accent" as string]: accentColor }}>
                        <div className="route-inline" style={{ justifyContent: "space-between", gap: 8 }}>
                          <span className="route-chip">{theme}</span>
                          <span className="route-chip">{fontSize}px</span>
                        </div>
                        <h3 className="settings-preview__title">Forge workspace defaults</h3>
                        <p className="settings-preview__copy">Typography, emphasis, and active states update here before the rest of the workspace catches up.</p>
                        <div className="settings-preview__swatch-row">
                          <span className="settings-preview__swatch" />
                          <span>{accentColor.toUpperCase()}</span>
                        </div>
                      </div>
                    </aside>
                  </div>
                </div>
              </section>

              <section className="settings-panel">
                <header className="settings-panel__header">
                  <div className="settings-panel__header-content">
                    <h2 className="settings-panel__title">Security</h2>
                    <p className="settings-panel__meta">Email signup always verifies with a code. This toggle controls whether every later sign-in also requires one.</p>
                  </div>
                </header>
                <div className="settings-panel__content settings-panel__content--expanded">
                  <label className="route-inline" style={{ alignItems: "flex-start", gap: 12 }}>
                    <input
                      checked={emailOtpOnLogin}
                      className="route-checkbox"
                      onChange={(event) => void persistPatch({ security: { email_otp_on_login: event.target.checked } })}
                      type="checkbox"
                    />
                    <span className="route-stack" style={{ gap: 4 }}>
                      <span className="route-label" style={{ margin: 0 }}>Verify every login with an email code</span>
                      <span className="route-copy" style={{ margin: 0 }}>
                        Off by default. When enabled, Forge emails a one-time code after password or Google sign-in before the session finishes.
                      </span>
                    </span>
                  </label>
                </div>
              </section>
            </div>
          </div>
        </ErrorBoundary>
      </section>

      <ConfirmDialog cancelLabel="Keep preferences" confirmLabel="Reset preferences" description="This resets browser-facing workspace defaults only. Runtime Agent settings stay in the Workspace panel." isPending={isResetting} onCancel={() => setConfirmResetOpen(false)} onConfirm={() => void handleReset()} open={confirmResetOpen} title="Reset preferences?" />
      <ConfirmDialog cancelLabel="Stay signed in" confirmLabel="Log out" description="You will be signed out of the current browser session and returned to the login screen." isPending={isSigningOut} onCancel={() => setConfirmSignOutOpen(false)} onConfirm={() => void handleSignOut()} open={confirmSignOutOpen} tone="danger" title="Log out?" />
      </main>
    </RequireForgeName>
  );
}
