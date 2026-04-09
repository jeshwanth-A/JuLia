"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { useAuth } from "@/hooks/useAuth";
import {
  cancelSubscription,
  disableDevBypassMode,
  getAccountLimits,
  getAccountProfile,
  getAccountSessions,
  getAgentBudget,
  getPlatformHealth,
  getSellerAnalytics,
  getSellerFinanceSummary,
  getSellerOnboarding,
  getSellerProfile,
  getSettings,
  getSubscriptionStatus,
  getTaxReadiness,
  revokeAccountSession,
  startSubscription,
  updateAccountProfile,
  updateSellerProfile,
  updateSettings,
  type AccountLimitsResponse,
  type AccountProfile,
  type AccountSessionRecord,
  type AgentBudget,
  type AuthUser,
  type SellerProfilePatchRequest,
  type SettingsPayload,
  type SubscriptionStatus,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export type SettingsSectionId =
  | "account"
  | "billing-usage"
  | "security-sessions"
  | "seller"
  | "admin";

interface UnifiedSettingsSurfaceProps {
  mode: "page" | "overlay";
  initialSection?: SettingsSectionId;
  onClose?: () => void;
  signOutNextPath: string;
}

interface SettingsSectionMeta {
  id: SettingsSectionId;
  label: string;
  note: string;
}

type SaveState = "idle" | "saving" | "saved" | "error";

const SETTINGS_SECTION_STORAGE_KEY = "julia-unified-settings-section-v1";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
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

function mergePatch(base: unknown, patch: Record<string, unknown>): SettingsPayload {
  const source = isRecord(base) ? base : {};
  const merged: Record<string, unknown> = { ...source };
  for (const [key, value] of Object.entries(patch)) {
    if (isRecord(value) && isRecord(merged[key])) {
      merged[key] = mergePatch(merged[key], value);
      continue;
    }
    if (isRecord(value)) {
      merged[key] = mergePatch({}, value);
      continue;
    }
    merged[key] = value;
  }
  return merged;
}

function formatTimestamp(value: string | null | undefined): string {
  const token = String(value ?? "").trim();
  if (!token) {
    return "Unknown";
  }
  const parsed = new Date(token);
  if (Number.isNaN(parsed.getTime())) {
    return token;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(parsed);
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatBytes(value: number): string {
  const normalized = Number.isFinite(value) ? Math.max(0, value) : 0;
  if (normalized >= 1024 * 1024 * 1024) {
    return `${(normalized / (1024 * 1024 * 1024)).toFixed(1)} GB`;
  }
  return `${(normalized / (1024 * 1024)).toFixed(1)} MB`;
}

function formatProviderLabel(value: string): string {
  const token = value.trim().toLowerCase();
  if (!token) return "Unknown";
  if (token === "password") return "Email + password";
  if (token === "google") return "Google";
  return token.charAt(0).toUpperCase() + token.slice(1);
}

function getAccessLabel(user: AuthUser | null): string {
  if (!user) return "Guest";
  if (user.is_admin && user.is_seller) return "Developer";
  if (user.is_admin) return "Admin";
  if (user.is_seller) return "Seller";
  return "User";
}

function getUserInitial(user: Pick<AuthUser, "name" | "email"> | null): string {
  const source = user?.name || user?.email || "?";
  return source.charAt(0).toUpperCase();
}

function readStoredSection(): SettingsSectionId | null {
  if (typeof window === "undefined") {
    return null;
  }
  const value = window.localStorage.getItem(SETTINGS_SECTION_STORAGE_KEY);
  if (
    value === "account" ||
    value === "billing-usage" ||
    value === "security-sessions" ||
    value === "seller" ||
    value === "admin"
  ) {
    return value;
  }
  return null;
}

function storeSection(section: SettingsSectionId): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(SETTINGS_SECTION_STORAGE_KEY, section);
}

function buildSections(user: AuthUser | null, isAuthenticated: boolean): SettingsSectionMeta[] {
  const sections: SettingsSectionMeta[] = [
    {
      id: "account",
      label: "Account",
      note: "Identity, profile copy, and account basics.",
    },
    {
      id: "billing-usage",
      label: "Billing & Usage",
      note: "Plan state, spend, storage, and usage signals.",
    },
    {
      id: "security-sessions",
      label: "Security & Sessions",
      note: "OTP gates and active browser sessions.",
    },
    {
      id: "seller",
      label: "Seller",
      note:
        isAuthenticated && user?.is_seller
          ? "Seller overview, payouts, listings, and profile."
          : "Coming soon for non-seller accounts.",
    },
  ];

  if (user?.is_admin) {
    sections.push({
      id: "admin",
      label: "Admin",
      note: "Marketplace operations and health overview.",
    });
  }

  return sections;
}

function MetricCard({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <article className="route-card route-stack" style={{ padding: 14, gap: 6 }}>
      <span className="route-label">{label}</span>
      <div className="route-card-title" style={{ marginBottom: 0 }}>{value}</div>
      <p className="route-empty" style={{ margin: 0 }}>{note}</p>
    </article>
  );
}

function SectionIntro({ title, copy, actions }: { title: string; copy: string; actions?: ReactNode }) {
  return (
    <section className="route-card">
      <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
        <div className="route-stack" style={{ gap: 6 }}>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{title}</h2>
          <p className="route-copy" style={{ margin: 0 }}>{copy}</p>
        </div>
        {actions ? <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>{actions}</div> : null}
      </div>
    </section>
  );
}

function GuestState({ title, copy }: { title: string; copy: string }) {
  return (
    <div className="route-stack">
      <SectionIntro title={title} copy={copy} />
      <section className="route-card route-stack">
        <p className="route-copy" style={{ margin: 0 }}>
          Sign in to unlock account settings, project controls, billing, and session security.
        </p>
        <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
          <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/settings">
            Log in
          </Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
            Create account
          </Link>
        </div>
      </section>
    </div>
  );
}

export function UnifiedSettingsSurface({
  mode,
  initialSection,
  onClose,
  signOutNextPath,
}: UnifiedSettingsSurfaceProps) {
  const router = useRouter();
  const { user, isAuthenticated, loading: authLoading, signOut } = useAuth();

  const sections = useMemo(() => buildSections(user, isAuthenticated), [isAuthenticated, user]);
  const [activeSection, setActiveSection] = useState<SettingsSectionId>(
    initialSection ?? (mode === "overlay" ? readStoredSection() : null) ?? "account",
  );

  useEffect(() => {
    if (initialSection && sections.some((section) => section.id === initialSection)) {
      setActiveSection(initialSection);
      return;
    }
    if (!sections.some((section) => section.id === activeSection)) {
      setActiveSection(sections[0]?.id ?? "account");
    }
  }, [activeSection, initialSection, sections]);

  useEffect(() => {
    if (mode === "overlay") {
      storeSection(activeSection);
      return;
    }
    if (typeof window === "undefined") {
      return;
    }
    const url = new URL(window.location.href);
    if (activeSection === "account") {
      url.searchParams.delete("section");
    } else {
      url.searchParams.set("section", activeSection);
    }
    window.history.replaceState(null, "", url.toString());
  }, [activeSection, mode]);

  const handleSignOut = useCallback(async () => {
    try {
      await signOut();
      disableDevBypassMode();
      toast.success("Signed out.");
      onClose?.();
      router.push(`/login?next=${encodeURIComponent(signOutNextPath)}`);
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Unable to sign out."));
    }
  }, [onClose, router, signOut, signOutNextPath]);

  const activeMeta = sections.find((section) => section.id === activeSection) ?? sections[0];

  if (authLoading || !activeMeta) {
    return (
      <div className="settings-shell">
        <aside className="settings-sidebar">
          <section className="settings-sidebar__card app-border app-bg">
            <div className="settings-sidebar__eyebrow">Settings</div>
            <h2 className="settings-sidebar__title">Loading</h2>
            <p className="settings-sidebar__copy">Preparing account, project, billing, and security controls.</p>
          </section>
        </aside>
        <div className="settings-main">
          <section className="route-card">
            <p className="route-empty">Loading settings...</p>
          </section>
        </div>
      </div>
    );
  }

  return (
    <div className="settings-shell">
      <aside className="settings-sidebar">
        <section className="settings-sidebar__card app-border app-bg">
          <div className="settings-sidebar__eyebrow">Settings</div>
          <h2 className="settings-sidebar__title">{user?.name || "Forge settings"}</h2>
          <p className="settings-sidebar__copy">Account, billing, security, seller, and admin controls live here.</p>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <span className="route-chip">{getAccessLabel(user)}</span>
            {(user?.roles?.length ? user.roles : [isAuthenticated ? "user" : "guest"]).map((role) => (
              <span className="route-chip" key={role}>{role}</span>
            ))}
          </div>
        </section>

        <section className="settings-sidebar__card app-border app-bg">
          <div className="settings-sidebar__section-title">Sections</div>
          <div className="settings-sidebar__nav-list">
            {sections.map((section) => {
              const active = section.id === activeMeta.id;
              return (
                <button
                  aria-pressed={active}
                  className={`settings-sidebar__nav-link${active ? " settings-sidebar__nav-link--active" : ""}`}
                  key={section.id}
                  onClick={() => setActiveSection(section.id)}
                  style={{ textAlign: "left", width: "100%", cursor: "pointer" }}
                  type="button"
                >
                  <span className="settings-sidebar__nav-label">{section.label}</span>
                  <span className="settings-sidebar__nav-note">{section.note}</span>
                </button>
              );
            })}
          </div>
        </section>

        {mode === "overlay" && onClose ? (
          <section className="settings-sidebar__card app-border app-bg">
            <div className="settings-sidebar__section-title">Overlay</div>
            <div className="settings-sidebar__actions">
              <button className="route-btn route-btn--secondary route-btn--small" onClick={onClose} type="button">
                Close settings
              </button>
            </div>
          </section>
        ) : null}
      </aside>

      <div className="settings-main">
        {activeMeta.id === "account" ? (
          <AccountSection isAuthenticated={isAuthenticated} onSignOut={handleSignOut} user={user} />
        ) : null}
        {activeMeta.id === "billing-usage" ? (
          <BillingUsageSection isAuthenticated={isAuthenticated} />
        ) : null}
        {activeMeta.id === "security-sessions" ? (
          <SecuritySessionsSection isAuthenticated={isAuthenticated} onSignOut={handleSignOut} user={user} />
        ) : null}
        {activeMeta.id === "seller" ? (
          <SellerSection isAuthenticated={isAuthenticated} user={user} />
        ) : null}
        {activeMeta.id === "admin" ? <AdminSection user={user} /> : null}
      </div>
    </div>
  );
}

function AccountSection({
  user,
  isAuthenticated,
  onSignOut,
}: {
  user: AuthUser | null;
  isAuthenticated: boolean;
  onSignOut: () => void;
}) {
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [formData, setFormData] = useState({
    username: "",
    display_name: "",
    bio: "",
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;
    setLoading(true);
    setError(null);
    getAccountProfile(controller.signal)
      .then((payload) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setProfile(payload);
        setFormData({
          username: payload.username || "",
          display_name: payload.display_name || "",
          bio: payload.bio || "",
        });
      })
      .catch((cause) => {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load account details."));
        }
      })
      .finally(() => {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [isAuthenticated]);

  const handleSave = useCallback(async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = await updateAccountProfile({
        username: formData.username.trim(),
        display_name: formData.display_name.trim(),
        bio: formData.bio,
      });
      setProfile(payload);
      setFormData({
        username: payload.username || "",
        display_name: payload.display_name || "",
        bio: payload.bio || "",
      });
      toast.success("Account saved.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to save account changes.");
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  }, [formData.bio, formData.display_name, formData.username]);

  if (!isAuthenticated) {
    return <GuestState title="Account" copy="Identity, profile copy, and sign-in details live here." />;
  }

  return (
    <div className="route-stack">
      <SectionIntro
        title="Account"
        copy="Identity, profile copy, and account basics live here without sending you to separate settings pages."
        actions={(
          <>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/login">
              Switch account
            </Link>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={onSignOut} type="button">
              Log out
            </button>
          </>
        )}
      />

      {error ? <p className="route-error">{error}</p> : null}

      {loading ? (
        <section className="route-card">
          <p className="route-empty">Loading account...</p>
        </section>
      ) : !profile ? (
        <section className="route-card">
          <p className="route-empty">Account details are unavailable right now.</p>
        </section>
      ) : (
        <>
          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-inline" style={{ alignItems: "center", gap: 16, flexWrap: "wrap" }}>
                <div
                  className="app-border"
                  style={{
                    width: 64,
                    height: 64,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    background: "var(--app-bg-inset)",
                    fontSize: "1.35rem",
                    fontWeight: 700,
                  }}
                >
                  {getUserInitial(user)}
                </div>
                <div className="route-stack" style={{ gap: 4 }}>
                  <div className="ui-block-title">{profile.card_title || profile.display_name || profile.email}</div>
                  <div className="route-empty">{profile.email}</div>
                  <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                    <span className="route-chip">{String(profile.plan_tier || "free").toUpperCase()}</span>
                    {(profile.roles?.length ? profile.roles : ["buyer"]).map((role) => (
                      <span className="route-chip" key={role}>{role}</span>
                    ))}
                    <span className="route-chip">Member {profile.member_number}</span>
                  </div>
                </div>
              </div>
              <div className="route-stack" style={{ gap: 4, minWidth: 220 }}>
                <span className="route-label">Forge name</span>
                <strong>{profile.forge_name || "Not set"}</strong>
                <span className="route-empty">
                  {profile.forge_name
                    ? "Forge name is locked for this account."
                    : "Set your Forge name to finish identity setup."}
                </span>
                {!profile.forge_name ? (
                  <Link className="route-btn route-btn--secondary route-btn--small" href="/forge/setup">
                    Set Forge name
                  </Link>
                ) : null}
              </div>
            </div>
          </section>

          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>Profile Details</h3>
                <p className="route-copy" style={{ margin: 0 }}>Edit the public account identity used across Forge surfaces.</p>
              </div>
            </div>
            <div className="route-stack" style={{ marginTop: 16 }}>
              <form className="route-stack" onSubmit={handleSave}>
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Display name</span>
                    <input
                      className="route-input"
                      onChange={(event) => setFormData((current) => ({ ...current, display_name: event.target.value }))}
                      type="text"
                      value={formData.display_name}
                    />
                  </label>
                  <label className="route-field">
                    <span className="route-label">Username</span>
                    <input
                      className="route-input"
                      onChange={(event) => setFormData((current) => ({ ...current, username: event.target.value }))}
                      type="text"
                      value={formData.username}
                    />
                    <span className="route-empty">
                      {profile.username_can_change_at
                        ? `Username cooldown active until ${formatTimestamp(profile.username_can_change_at)}.`
                        : `Username changes are limited to once every ${profile.username_change_cooldown_days} days.`}
                    </span>
                  </label>
                  <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <span className="route-label">Bio</span>
                    <textarea
                      className="route-input"
                      onChange={(event) => setFormData((current) => ({ ...current, bio: event.target.value }))}
                      rows={5}
                      value={formData.bio}
                    />
                  </label>
                </div>

                <div className="route-inline" style={{ justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                  <span className="route-empty">Updated {formatTimestamp(profile.updated_at)}</span>
                  <button className="route-btn route-btn--primary" disabled={saving} type="submit">
                    {saving ? "Saving..." : "Save account"}
                  </button>
                </div>
              </form>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function BillingUsageSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [limits, setLimits] = useState<AccountLimitsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [subscribingPlan, setSubscribingPlan] = useState<string | null>(null);
  const [cancellingSubscription, setCancellingSubscription] = useState(false);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [subscriptionPayload, budgetPayload, profilePayload, limitsPayload] = await Promise.all([
          getSubscriptionStatus(controller.signal),
          getAgentBudget(controller.signal).catch(() => null),
          getAccountProfile(controller.signal).catch(() => null),
          getAccountLimits(controller.signal).catch(() => null),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setSubscription(subscriptionPayload);
        setBudget(budgetPayload);
        setProfile(profilePayload);
        setLimits(limitsPayload);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load billing and usage."));
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [isAuthenticated]);

  const handleStartSubscription = useCallback(async (planId: string) => {
    setSubscribingPlan(planId);
    setError(null);
    try {
      const response = await startSubscription(planId);
      setSubscription(response);
      toast.success("Subscription checkout started.");
      if (response.checkout_url && typeof window !== "undefined") {
        window.open(response.checkout_url, "_blank", "noopener,noreferrer");
      }
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected billing error.");
      setError(message);
      toast.error(message);
    } finally {
      setSubscribingPlan(null);
    }
  }, []);

  const handleCancelSubscription = useCallback(async () => {
    setCancellingSubscription(true);
    setConfirmCancelOpen(false);
    setError(null);
    try {
      const response = await cancelSubscription();
      setSubscription(response);
      toast.success("Subscription cancelled.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected billing error.");
      setError(message);
      toast.error(message);
    } finally {
      setCancellingSubscription(false);
    }
  }, []);

  if (!isAuthenticated) {
    return <GuestState title="Billing & Usage" copy="Plan state, spend, storage, and usage signals live here." />;
  }

  const activeSubscription = subscription?.status === "active";
  const storageUsed = Number(profile?.storage_used_bytes ?? 0);
  const storageCap = Number(profile?.storage_cap_bytes ?? limits?.quota_policy?.max_storage_bytes ?? 0);
  const storagePercent = storageCap > 0 ? Math.min(100, (storageUsed / storageCap) * 100) : 0;

  return (
    <div className="route-stack">
      <SectionIntro
        title="Billing & Usage"
        copy="Plan state, Forge-managed spend, token usage, and storage sit in one place instead of being scattered across multiple settings cards."
        actions={
          <Link className="route-btn route-btn--secondary route-btn--small" href="/plugins">
            Open marketplace
          </Link>
        }
      />

      {error ? <p className="route-error">{error}</p> : null}

      {loading ? (
        <section className="route-card">
          <p className="route-empty">Loading billing and usage...</p>
        </section>
      ) : (
        <>
          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <div className="ui-block-title">Plan overview</div>
                <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                  <span className="route-chip">Plan: {subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE"}</span>
                  <span className="route-chip">Status: {subscription?.status ?? "inactive"}</span>
                  <span className="route-chip">Renews: {formatTimestamp(subscription?.current_period_end)}</span>
                </div>
                <p className="route-empty" style={{ margin: 0 }}>
                  Forge billed usage and BYOK token estimates stay together here.
                </p>
              </div>
              <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                <button
                  className="route-btn route-btn--primary route-btn--small"
                  disabled={Boolean(subscribingPlan || activeSubscription)}
                  onClick={() => void handleStartSubscription("pro")}
                  type="button"
                >
                  {subscribingPlan ? "Starting..." : activeSubscription ? "Active plan" : "Upgrade to Pro"}
                </button>
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  disabled={Boolean(cancellingSubscription || !subscription || subscription.status === "inactive")}
                  onClick={() => setConfirmCancelOpen(true)}
                  type="button"
                >
                  {cancellingSubscription ? "Cancelling..." : "Cancel subscription"}
                </button>
              </div>
            </div>
          </section>

          <section className="route-grid-2">
            <MetricCard
              label="Forge billed"
              note={budget ? `of ${formatCurrency(budget.budget_total_usd)}` : "Usage data unavailable"}
              value={budget ? formatCurrency(budget.budget_spent_usd) : "$0.00"}
            />
            <MetricCard
              label="Budget remaining"
              note="Available Forge-managed spend this cycle."
              value={budget ? formatCurrency(budget.budget_remaining_usd) : "$0.00"}
            />
            <MetricCard
              label="BYOK estimate"
              note="Tokens used across connected providers."
              value={budget ? budget.tokens_used.toLocaleString() : "0"}
            />
            <MetricCard
              label="GPU minutes"
              note="Tracked compute time this billing cycle."
              value={budget ? String(budget.gpu_minutes) : "0"}
            />
          </section>

          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>Storage Usage</h3>
                <p className="route-copy" style={{ margin: 0 }}>Storage and upload limits remain visible without forcing a separate account page.</p>
              </div>
            </div>
            <div className="route-stack" style={{ marginTop: 16 }}>
              <div className="route-stack">
                <div className="route-inline" style={{ justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                  <strong>{formatBytes(storageUsed)} / {formatBytes(storageCap)}</strong>
                  <span className="route-chip">{storagePercent.toFixed(0)}%</span>
                </div>
                <div style={{ width: "100%", height: 6, background: "var(--app-border-subtle)" }}>
                  <div style={{ width: `${storagePercent}%`, height: "100%", background: "var(--app-accent)" }} />
                </div>
                <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                  <span className="route-chip">Upload max {formatBytes(Number(limits?.upload_policy?.max_file_size_bytes ?? 0))}</span>
                  <span className="route-chip">Daily upload {formatBytes(Number(limits?.quota_policy?.max_upload_bandwidth_day_bytes ?? 0))}</span>
                </div>
              </div>
            </div>
          </section>
        </>
      )}

      <ConfirmDialog
        cancelLabel="Keep subscription"
        confirmLabel="Cancel subscription"
        description="Your subscription remains active until the end of the current billing period."
        isPending={cancellingSubscription}
        onCancel={() => setConfirmCancelOpen(false)}
        onConfirm={() => void handleCancelSubscription()}
        open={confirmCancelOpen}
        title="Cancel subscription?"
      />
    </div>
  );
}

function SecuritySessionsSection({
  user,
  isAuthenticated,
  onSignOut,
}: {
  user: AuthUser | null;
  isAuthenticated: boolean;
  onSignOut: () => void;
}) {
  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [sessions, setSessions] = useState<AccountSessionRecord[]>([]);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [revokingSessionId, setRevokingSessionId] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [settingsPayload, sessionsPayload, profilePayload] = await Promise.all([
          getSettings(controller.signal),
          getAccountSessions(controller.signal),
          getAccountProfile(controller.signal).catch(() => null),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setSettings(settingsPayload);
        setSessions(Array.isArray(sessionsPayload.sessions) ? sessionsPayload.sessions : []);
        setProfile(profilePayload);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load security settings."));
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [isAuthenticated]);

  useEffect(() => {
    if (saveState !== "saved") {
      return;
    }
    const timer = window.setTimeout(() => setSaveState("idle"), 1500);
    return () => window.clearTimeout(timer);
  }, [saveState]);

  const persistPatch = useCallback(async (patch: Record<string, unknown>) => {
    setSaveState("saving");
    setError(null);
    setSettings((current) => mergePatch(current, patch));
    try {
      const payload = await updateSettings(patch);
      setSettings(payload);
      setSaveState("saved");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to update security settings.");
      setError(message);
      setSaveState("error");
      toast.error(message);
    }
  }, []);

  const handleRevokeSession = useCallback(async (sessionId: string) => {
    setRevokingSessionId(sessionId);
    setError(null);
    try {
      await revokeAccountSession(sessionId);
      setSessions((current) => current.filter((session) => session.id !== sessionId));
      toast.success("Session revoked.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to revoke session.");
      setError(message);
      toast.error(message);
    } finally {
      setRevokingSessionId(null);
    }
  }, []);

  if (!isAuthenticated) {
    return <GuestState title="Security & Sessions" copy="OTP gates and active browser sessions live here." />;
  }

  const emailOtpOnLogin = Boolean(getPathValue(settings, "security.email_otp_on_login"));
  const signupEmailOtpRequired = Boolean(getPathValue(settings, "security.signup_email_otp_required"));

  return (
    <div className="route-stack">
      <SectionIntro
        title="Security & Sessions"
        copy="Authentication gates and active browser sessions are managed here instead of being split between account and settings pages."
        actions={(
          <>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/login">
              Switch account
            </Link>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={onSignOut} type="button">
              Log out
            </button>
          </>
        )}
      />

      {error ? <p className="route-error">{error}</p> : null}

      {loading ? (
        <section className="route-card">
          <p className="route-empty">Loading security and sessions...</p>
        </section>
      ) : (
        <>
          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>Email Verification</h3>
                <p className="route-copy" style={{ margin: 0 }}>OTP gates for sign-in and signup live in one place.</p>
              </div>
              <span className={`settings-save-indicator settings-save-indicator--${saveState}`}>
                {saveState === "saving"
                  ? "Saving..."
                  : saveState === "saved"
                    ? "Saved"
                    : saveState === "error"
                      ? "Save failed"
                      : "Ready"}
              </span>
            </div>
            <div className="route-stack" style={{ marginTop: 16 }}>
              {user?.is_admin ? (
                <label className="route-inline" style={{ alignItems: "flex-start", gap: 12, marginBottom: 16 }}>
                  <input
                    aria-label="Require an email code during signup"
                    checked={signupEmailOtpRequired}
                    className="route-checkbox"
                    onChange={(event) => void persistPatch({ security: { signup_email_otp_required: event.target.checked } })}
                    type="checkbox"
                  />
                  <span className="route-stack" style={{ gap: 4 }}>
                    <span className="route-label" style={{ margin: 0 }}>Require an email code during signup</span>
                    <span className="route-copy" style={{ margin: 0 }}>
                      Admin-only gate for new password signups.
                    </span>
                  </span>
                </label>
              ) : null}

              <label className="route-inline" style={{ alignItems: "flex-start", gap: 12 }}>
                <input
                  aria-label="Verify every login with an email code"
                  checked={emailOtpOnLogin}
                  className="route-checkbox"
                  onChange={(event) => void persistPatch({ security: { email_otp_on_login: event.target.checked } })}
                  type="checkbox"
                />
                <span className="route-stack" style={{ gap: 4 }}>
                  <span className="route-label" style={{ margin: 0 }}>Verify every login with an email code</span>
                  <span className="route-copy" style={{ margin: 0 }}>
                    Require a one-time email code after password or Google sign-in completes.
                  </span>
                </span>
              </label>
            </div>
          </section>

          <section className="route-card">
            <h3 className="route-card-title">Active Sessions</h3>
            <p className="route-card-description">
              Revoke stale browser sessions without leaving settings.
            </p>
            <div className="route-stack" style={{ marginTop: 16 }}>
              {sessions.length === 0 ? (
                <p className="route-empty">No active sessions are registered on this account.</p>
              ) : (
                sessions.map((session, index) => (
                  <div className="app-border" key={session.id} style={{ padding: "1rem", background: "var(--app-bg-inset)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
                    <div>
                      <div className="ui-block-title">{index === 0 ? "Most recent session" : "Active session"}</div>
                      <p className="route-empty" style={{ margin: "0.25rem 0 0" }}>
                        Provider: {formatProviderLabel(String(session.provider ?? profile?.auth_provider_hints?.[0] ?? ""))}
                      </p>
                      <p className="route-empty" style={{ margin: "0.25rem 0 0" }}>
                        Last active {formatTimestamp(session.last_active_at)} • Created {formatTimestamp(session.created_at)}
                      </p>
                    </div>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={revokingSessionId === session.id}
                      onClick={() => void handleRevokeSession(session.id)}
                      type="button"
                    >
                      {revokingSessionId === session.id ? "Revoking..." : "Revoke"}
                    </button>
                  </div>
                ))
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function normalizeSellerProfileRecord(value: unknown): Record<string, unknown> {
  if (!isRecord(value)) {
    return {};
  }
  const nested = value.seller_profile;
  if (isRecord(nested)) {
    return nested;
  }
  return value;
}

function SellerSection({
  user,
  isAuthenticated,
}: {
  user: AuthUser | null;
  isAuthenticated: boolean;
}) {
  const [profile, setProfile] = useState<Record<string, unknown> | null>(null);
  const [analytics, setAnalytics] = useState<Record<string, unknown> | null>(null);
  const [finance, setFinance] = useState<Record<string, unknown> | null>(null);
  const [onboarding, setOnboarding] = useState<Record<string, unknown> | null>(null);
  const [tax, setTax] = useState<Record<string, unknown> | null>(null);
  const [formData, setFormData] = useState<SellerProfilePatchRequest>({
    display_name: "",
    bio: "",
    website: "",
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated || !user?.is_seller) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [profilePayload, analyticsPayload, financePayload, onboardingPayload, taxPayload] = await Promise.all([
          getSellerProfile(controller.signal),
          getSellerAnalytics(controller.signal).catch(() => null),
          getSellerFinanceSummary(controller.signal).catch(() => null),
          getSellerOnboarding(controller.signal).catch(() => null),
          getTaxReadiness(controller.signal).catch(() => null),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        const normalizedProfile = normalizeSellerProfileRecord(profilePayload);
        setProfile(normalizedProfile);
        setAnalytics(analyticsPayload);
        setFinance(financePayload);
        setOnboarding(onboardingPayload);
        setTax(taxPayload);
        setFormData({
          display_name: typeof normalizedProfile.display_name === "string" ? normalizedProfile.display_name : "",
          bio: typeof normalizedProfile.bio === "string" ? normalizedProfile.bio : "",
          website: typeof normalizedProfile.website === "string" ? normalizedProfile.website : "",
        });
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load seller overview."));
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [isAuthenticated, user?.is_seller]);

  const handleSave = useCallback(async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = await updateSellerProfile(formData);
      const normalizedProfile = normalizeSellerProfileRecord(payload);
      setProfile(normalizedProfile);
      setFormData({
        display_name: typeof normalizedProfile.display_name === "string" ? normalizedProfile.display_name : "",
        bio: typeof normalizedProfile.bio === "string" ? normalizedProfile.bio : "",
        website: typeof normalizedProfile.website === "string" ? normalizedProfile.website : "",
      });
      toast.success("Seller profile saved.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to update seller profile.");
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  }, [formData]);

  if (!isAuthenticated) {
    return <GuestState title="Seller" copy="Seller onboarding, payouts, listings, and profile controls live here." />;
  }

  if (!user?.is_seller) {
    return (
      <div className="route-stack">
        <SectionIntro
          title="Seller"
          copy="Seller tools stay visible in settings, but non-seller accounts only see the branch placeholder until seller access is enabled."
        />
        <section className="route-card route-stack">
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Coming soon</h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Marketplace onboarding, payouts, listings, and public seller identity will appear here when this account gets seller access.
          </p>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <span className="route-chip">Seller branch reserved</span>
            {user?.is_admin ? <span className="route-chip">Admin can manage sellers below</span> : null}
          </div>
        </section>
      </div>
    );
  }

  const earningsTotal = Number(finance?.total_earnings_cents ?? finance?.net_cents ?? 0);
  const activeListings = Number(analytics?.active_listings_count ?? analytics?.listing_count ?? 0);
  const pendingReviews = Number(analytics?.pending_reviews_count ?? analytics?.pending_submission_count ?? 0);
  const payoutStatus = String(onboarding?.onboarding_status ?? onboarding?.stripe_account_status ?? "pending").trim() || "pending";
  const taxReady = Boolean(tax?.ready);

  return (
    <div className="route-stack">
      <SectionIntro
        title="Seller"
        copy="Seller overview, public marketplace identity, and readiness checks now live in one branch instead of separate seller settings pages."
        actions={(
          <>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/seller">
              Open seller console
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/onboarding">
              Payouts & Tax
            </Link>
          </>
        )}
      />

      {error ? <p className="route-error">{error}</p> : null}

      {loading ? (
        <section className="route-card">
          <p className="route-empty">Loading seller overview...</p>
        </section>
      ) : (
        <>
          <section className="route-grid-2">
            <MetricCard label="Total earnings" note="Net seller earnings across closed sales." value={formatCurrency(earningsTotal / 100)} />
            <MetricCard label="Active listings" note="Packages currently live in the marketplace." value={String(activeListings)} />
            <MetricCard label="Pending reviews" note="Listings still waiting for review." value={String(pendingReviews)} />
            <MetricCard label="Tax readiness" note="Current payout and tax posture." value={taxReady ? "Ready" : "Incomplete"} />
          </section>

          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>Public Seller Profile</h3>
                <p className="route-copy" style={{ margin: 0 }}>Edit the identity buyers see on marketplace listings.</p>
              </div>
            </div>
            <div className="route-stack" style={{ marginTop: 16 }}>
              <form className="route-stack" onSubmit={handleSave}>
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Seller display name</span>
                    <input
                      className="route-input"
                      onChange={(event) => setFormData((current) => ({ ...current, display_name: event.target.value }))}
                      type="text"
                      value={formData.display_name || ""}
                    />
                  </label>
                  <label className="route-field">
                    <span className="route-label">Website</span>
                    <input
                      className="route-input"
                      onChange={(event) => setFormData((current) => ({ ...current, website: event.target.value }))}
                      type="url"
                      value={formData.website || ""}
                    />
                  </label>
                  <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <span className="route-label">Bio</span>
                    <textarea
                      className="route-input"
                      maxLength={4000}
                      onChange={(event) => setFormData((current) => ({ ...current, bio: event.target.value }))}
                      rows={5}
                      value={formData.bio || ""}
                    />
                  </label>
                </div>
                <div className="route-inline" style={{ justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                  <span className="route-empty">
                    Current payout status: {payoutStatus} • Tax: {taxReady ? "ready" : "incomplete"}
                  </span>
                  <button className="route-btn route-btn--primary" disabled={saving} type="submit">
                    {saving ? "Saving..." : "Save seller profile"}
                  </button>
                </div>
              </form>
            </div>
          </section>

          <section className="route-card">
            <h3 className="route-card-title">Seller Actions</h3>
            <div className="route-inline" style={{ gap: 8, flexWrap: "wrap", marginTop: 16 }}>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/listings">
                Listings
              </Link>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/listings/new">
                New listing
              </Link>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/onboarding">
                Stripe & tax
              </Link>
              {profile?.website ? (
                <Link className="route-btn route-btn--secondary route-btn--small" href={String(profile.website)}>
                  Open website
                </Link>
              ) : null}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function AdminSection({ user }: { user: AuthUser | null }) {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user?.is_admin) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;
    setLoading(true);
    getPlatformHealth(controller.signal)
      .then((data) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setHealth(data);
        setError(null);
      })
      .catch((cause) => {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load admin health."));
        }
      })
      .finally(() => {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [user?.is_admin]);

  if (!user?.is_admin) {
    return null;
  }

  return (
    <div className="route-stack">
      <SectionIntro
        title="Admin"
        copy="Backoffice health stays visible here while the full admin branch still owns operations, moderation, finance, and support workflows."
        actions={<Link className="route-btn route-btn--secondary route-btn--small" href="/admin">Open admin backoffice</Link>}
      />

      {error ? <p className="route-error">{error}</p> : null}

      <section className="route-card">
        <h3 className="route-card-title">Operational Snapshot</h3>
        {loading ? (
          <p className="route-empty">Loading admin overview...</p>
        ) : (
          <div className="route-grid-2" style={{ marginTop: 16 }}>
            <MetricCard label="Approval backlog" note="Seller submissions waiting for review." value={String(health?.pending_submissions_count ?? health?.submission_backlog ?? 0)} />
            <MetricCard label="Fraud alerts" note="Trust and abuse issues flagged by the platform." value={String(health?.fraud_alert_count ?? health?.abuse_cases ?? 0)} />
            <MetricCard label="Payout failures" note="Seller payout operations requiring intervention." value={String(health?.payout_failures_count ?? health?.payout_failures ?? 0)} />
            <MetricCard label="Pending refunds" note="Refund requests awaiting processing." value={String(health?.pending_refunds_count ?? health?.pending_refunds ?? 0)} />
            <MetricCard label="Open disputes" note="Customer or seller disputes still unresolved." value={String(health?.open_disputes_count ?? health?.open_disputes ?? 0)} />
            <MetricCard label="Abuse reports" note="Reports requiring moderation follow-up." value={String(health?.review_abuse_reports_count ?? health?.open_review_reports ?? 0)} />
          </div>
        )}
      </section>

      <section className="route-card">
        <h3 className="route-card-title">Backoffice Branches</h3>
        <div className="route-inline" style={{ gap: 8, flexWrap: "wrap", marginTop: 16 }}>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin">Dashboard</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin/submissions">Submissions</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin/sellers">Sellers</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin/finance">Finance</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin/moderation">Moderation</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/admin/support">Support & Accounts</Link>
        </div>
      </section>
    </div>
  );
}
