"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { toast } from "@/lib/toast";
import {
  cancelSubscription,
  getAgentBudget,
  getPlatformHealth,
  getSellerAnalytics,
  getSellerFinanceSummary,
  getSellerProfile,
  getSubscriptionStatus,
  listSellerNotifications,
  startSubscription,
  updateSellerProfile,
  type AgentBudget,
  type AuthUser,
  type SellerProfilePatchRequest,
  type SubscriptionStatus,
} from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

function formatCurrency(value: number): string {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "Not available";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(parsed);
}

function getUserInitial(user: AuthUser | null): string {
  if (user?.name) {
    return user.name.charAt(0).toUpperCase();
  }
  if (user?.email) {
    return user.email.charAt(0).toUpperCase();
  }
  return "?";
}

function MetricCard({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div
      className="app-border"
      style={{
        padding: "1rem",
        borderRadius: 0,
        background: "var(--app-bg-inset)",
        minWidth: 0,
      }}
    >
      <div style={{ fontSize: "0.8rem", color: "var(--app-text-dim)", marginBottom: "0.35rem" }}>{label}</div>
      <div style={{ fontSize: "1.35rem", fontWeight: 700, color: "var(--app-text)" }}>{value}</div>
      {note ? <div style={{ fontSize: "0.78rem", color: "var(--app-text-dim)", marginTop: "0.35rem" }}>{note}</div> : null}
    </div>
  );
}

function SectionIntro({ title, copy, actions }: { title: string; copy: string; actions?: ReactNode }) {
  return (
    <section className="route-card">
      <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
        <div className="route-stack" style={{ gap: 6 }}>
          <h2 className="route-card-title">{title}</h2>
          <p className="route-empty" style={{ margin: 0 }}>{copy}</p>
        </div>
        {actions ? <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>{actions}</div> : null}
      </div>
    </section>
  );
}

function AccountGuestSection() {
  return (
    <div className="route-stack">
      <SectionIntro
        title="Account"
        copy="Sign in to unlock profile settings, billing, sessions, and seller onboarding."
        actions={(
          <>
            <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/workspace">
              Log in
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
              Create account
            </Link>
          </>
        )}
      />

      <section className="route-card">
        <h3 className="ui-block-title" style={{ marginBottom: 12 }}>What lives here</h3>
        <div className="route-grid-2">
          <MetricCard label="Profile" value="Locked" note="Name, identity, account switching, and session controls." />
          <MetricCard label="Billing" value="Locked" note="Plan, receipts, usage, subscriptions, and owned items." />
          <MetricCard label="Security" value="Locked" note="Current session, account switching, and sign-out controls." />
          <MetricCard label="Seller" value="Locked" note="Seller onboarding, payouts, and marketplace controls appear after setup." />
        </div>
      </section>
    </div>
  );
}

export function AccountPreferencesSection({
  user,
  isAuthenticated,
  currentProjectId,
  onSignOut,
}: {
  user: AuthUser | null;
  isAuthenticated: boolean;
  currentProjectId?: string | null;
  onSignOut: () => void;
}) {
  if (!isAuthenticated || !user) {
    return <AccountGuestSection />;
  }

  return (
    <AuthenticatedAccountPreferencesSection
      currentProjectId={currentProjectId}
      onSignOut={onSignOut}
      user={user}
    />
  );
}

function AuthenticatedAccountPreferencesSection({
  user,
  currentProjectId,
  onSignOut,
}: {
  user: AuthUser;
  currentProjectId?: string | null;
  onSignOut: () => void;
}) {
  void currentProjectId;
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [billingLoading, setBillingLoading] = useState(true);
  const [billingError, setBillingError] = useState<string | null>(null);
  const [subscribingPlan, setSubscribingPlan] = useState<string | null>(null);
  const [cancellingSubscription, setCancellingSubscription] = useState(false);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setBillingLoading(true);
      setBillingError(null);
      try {
        const [subscriptionPayload, budgetPayload] = await Promise.all([
          getSubscriptionStatus(controller.signal),
          getAgentBudget(controller.signal).catch(() => null),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setSubscription(subscriptionPayload);
        setBudget(budgetPayload);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Failed to load account details.");
          setBillingError(message);
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setBillingLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  const handleStartSubscription = useCallback(async (planId: string) => {
    setSubscribingPlan(planId);
    setBillingError(null);
    try {
      const response = await startSubscription(planId);
      setSubscription(response);
      toast.success("Subscription checkout started.");
      if (response.checkout_url && typeof window !== "undefined") {
        window.open(response.checkout_url, "_blank", "noopener,noreferrer");
      }
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected billing error.");
      setBillingError(message);
      toast.error(message);
    } finally {
      setSubscribingPlan(null);
    }
  }, []);

  const handleCancelSubscription = useCallback(async () => {
    setCancellingSubscription(true);
    setConfirmCancelOpen(false);
    setBillingError(null);
    try {
      const response = await cancelSubscription();
      setSubscription(response);
      toast.success("Subscription cancelled.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected billing error.");
      setBillingError(message);
      toast.error(message);
    } finally {
      setCancellingSubscription(false);
    }
  }, []);

  const activeSubscription = subscription?.status === "active";

  return (
    <div className="route-stack">
      <SectionIntro
        title="Account"
        copy="Profile, billing, usage, and session controls live here."
      />

      <section className="route-card">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div className="route-inline" style={{ alignItems: "center", gap: 16, flexWrap: "wrap" }}>
            <div
              className="app-border"
              style={{
                width: 64,
                height: 64,
                borderRadius: 0,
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
              <div className="ui-block-title">{user.name || "No name set"}</div>
              <div className="route-empty">{user.email}</div>
              <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                {(user.roles?.length ? user.roles : ["buyer"]).map((role) => (
                  <span className="route-chip" key={role}>{role}</span>
                ))}
                <span className="route-chip">ID: {user.id}</span>
              </div>
            </div>
          </div>

          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/settings">
              Open settings page
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/login">
              Switch account
            </Link>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={onSignOut} type="button">
              Log out
            </button>
          </div>
        </div>
      </section>

      <section className="settings-panel">
        <header className="settings-panel__header">
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Billing & Usage</h3>
            <p className="settings-panel__meta">Subscriptions, owned marketplace items, Forge budget usage, and BYOK estimates.</p>
          </div>
        </header>
        <div className="settings-panel__content settings-panel__content--expanded">
          {billingError ? <p className="route-error">{billingError}</p> : null}
          {billingLoading ? (
            <p className="route-empty">Loading billing details...</p>
          ) : (
            <div className="route-stack">
              <div className="route-inline" style={{ gap: 10, flexWrap: "wrap" }}>
                <span className="route-chip">Plan: {subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE"}</span>
                <span className="route-chip">Status: {subscription?.status ?? "inactive"}</span>
                <span className="route-chip">Renews: {formatDate(subscription?.current_period_end)}</span>
              </div>

              <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                <button className="route-btn route-btn--primary route-btn--small" disabled={Boolean(subscribingPlan || activeSubscription)} onClick={() => void handleStartSubscription("pro")} type="button">
                  {subscribingPlan ? "Starting..." : activeSubscription ? "Active plan" : "Upgrade to Pro"}
                </button>
                <button className="route-btn route-btn--secondary route-btn--small" disabled={Boolean(cancellingSubscription || !subscription || subscription.status === "inactive")} onClick={() => setConfirmCancelOpen(true)} type="button">
                  {cancellingSubscription ? "Cancelling..." : "Cancel subscription"}
                </button>
                <Link className="route-btn route-btn--secondary route-btn--small" href="/plugins">
                  Open store
                </Link>
              </div>

              {subscription?.purchased_plugin_ids?.length ? (
                <div className="route-stack" style={{ gap: 8 }}>
                  <div className="ui-block-title">Owned marketplace items</div>
                  <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                    {subscription.purchased_plugin_ids.map((id) => (
                      <span className="route-chip" key={id}>{id}</span>
                    ))}
                  </div>
                </div>
              ) : null}

              <div className="route-grid-2">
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
                  label="GPU minutes"
                  note="Tracked compute time this billing cycle."
                  value={budget ? String(budget.gpu_minutes) : "0"}
                />
                <MetricCard
                  label="BYOK estimate"
                  note="Tokens used across all providers."
                  value={budget ? budget.tokens_used.toLocaleString() : "0"}
                />
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="route-card">
        <h3 className="route-card-title">Security & Sessions</h3>
        <div className="route-stack" style={{ marginTop: 16 }}>
          <div className="app-border" style={{ padding: "1rem", borderRadius: 0, background: "var(--app-bg-inset)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
            <div>
              <div className="ui-block-title">Current session</div>
              <p className="route-empty" style={{ margin: "0.25rem 0 0" }}>This browser session is active now.</p>
            </div>
            <span className="route-chip">Active</span>
          </div>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/login">
              Switch account
            </Link>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={onSignOut} type="button">
              Log out
            </button>
          </div>
        </div>
      </section>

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

export function AdminBackofficeSection() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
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
  }, []);

  return (
    <div className="route-stack">
      <SectionIntro
        title="Admin Backoffice"
        copy="Platform monitoring, seller review, finance, moderation, and support are grouped here."
        actions={<Link className="route-btn route-btn--secondary route-btn--small" href="/admin">Open full admin</Link>}
      />

      {error ? <p className="route-error">{error}</p> : null}

      <section className="route-card">
        <h3 className="route-card-title">Operational Snapshot</h3>
        {loading ? (
          <p className="route-empty">Loading admin health...</p>
        ) : (
          <div className="route-grid-2" style={{ marginTop: 16 }}>
            <MetricCard label="Approval backlog" value={String(health?.pending_submissions_count ?? health?.submission_backlog ?? 0)} note="Seller submissions waiting for review." />
            <MetricCard label="Fraud alerts" value={String(health?.fraud_alert_count ?? health?.abuse_cases ?? 0)} note="Trust and abuse issues flagged by the platform." />
            <MetricCard label="Payout failures" value={String(health?.payout_failures_count ?? health?.payout_failures ?? 0)} note="Seller payout operations requiring intervention." />
            <MetricCard label="Pending refunds" value={String(health?.pending_refunds_count ?? health?.pending_refunds ?? 0)} note="Refund requests awaiting processing." />
            <MetricCard label="Open disputes" value={String(health?.open_disputes_count ?? health?.open_disputes ?? 0)} note="Customer or seller disputes still unresolved." />
            <MetricCard label="Abuse reports" value={String(health?.review_abuse_reports_count ?? health?.open_review_reports ?? 0)} note="Reports requiring moderation follow-up." />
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

export function SellerConsoleSection() {
  const [analytics, setAnalytics] = useState<Record<string, unknown> | null>(null);
  const [finance, setFinance] = useState<Record<string, unknown> | null>(null);
  const [notifications, setNotifications] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [analyticsData, financeData, notificationsData] = await Promise.all([
          getSellerAnalytics(controller.signal),
          getSellerFinanceSummary(controller.signal),
          listSellerNotifications(5, controller.signal).catch(() => ({ items: [] })),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setAnalytics(analyticsData);
        setFinance(financeData);
        setNotifications(
          Array.isArray((notificationsData as Record<string, unknown>).items)
            ? ((notificationsData as Record<string, unknown>).items as Record<string, unknown>[])
            : [],
        );
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load seller dashboard."));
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
  }, []);

  const salesTotal = Number(finance?.total_sales_cents ?? finance?.gross_cents ?? 0);
  const earningsTotal = Number(finance?.total_earnings_cents ?? finance?.net_cents ?? 0);
  const availablePayout = Number(finance?.available_payout_cents ?? 0);
  const activeListings = Number(analytics?.active_listings_count ?? analytics?.listing_count ?? 0);
  const pendingReviews = Number(analytics?.pending_reviews_count ?? analytics?.pending_submission_count ?? 0);

  return (
    <div className="route-stack">
      <SectionIntro
        title="Seller Console"
        copy="Operations, sales, payouts, listings, and recent seller activity all live under this branch."
        actions={(
          <>
            <Link className="route-btn route-btn--primary route-btn--small" href="/seller/listings/new">New listing</Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/seller">Open seller page</Link>
          </>
        )}
      />

      {error ? <p className="route-error">{error}</p> : null}

      <section className="route-card">
        <h3 className="route-card-title">Business Snapshot</h3>
        {loading ? (
          <p className="route-empty">Loading seller console...</p>
        ) : (
          <div className="route-grid-2" style={{ marginTop: 16 }}>
            <MetricCard label="Total earnings" value={formatCurrency(earningsTotal / 100)} note="Net seller earnings across all closed sales." />
            <MetricCard label="Gross sales" value={formatCurrency(salesTotal / 100)} note="Top-line sales before fees and adjustments." />
            <MetricCard label="Active listings" value={String(activeListings)} note="Listings currently live in the marketplace." />
            <MetricCard label="Pending reviews" value={String(pendingReviews)} note="Listings or submissions waiting for approval." />
            <MetricCard label="Available payout" value={formatCurrency(availablePayout / 100)} note="Funds eligible for withdrawal or transfer." />
            <MetricCard label="Notifications" value={String(notifications.length)} note="Recent seller-facing alerts and platform updates." />
          </div>
        )}
      </section>

      <section className="route-card">
        <h3 className="route-card-title">Seller Shortcuts</h3>
        <div className="route-inline" style={{ gap: 8, flexWrap: "wrap", marginTop: 16 }}>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/seller">Overview</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/listings">Listings</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/listings/new">Create listing</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/onboarding">Payouts & Tax</Link>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/settings">Seller settings</Link>
        </div>
      </section>

      <section className="route-card">
        <h3 className="route-card-title">Recent Notifications</h3>
        {loading ? (
          <p className="route-empty">Loading notifications...</p>
        ) : notifications.length === 0 ? (
          <p className="route-empty">No recent notifications.</p>
        ) : (
          <div className="route-stack" style={{ marginTop: 16 }}>
            {notifications.map((notification) => (
              <div key={String(notification.id)} className="app-border" style={{ padding: "1rem", borderRadius: 0, background: "var(--app-bg-inset)" }}>
                <div className="ui-block-title">{String(notification.title ?? "Seller alert")}</div>
                <p className="route-empty" style={{ margin: "0.4rem 0 0" }}>{String(notification.message ?? notification.body ?? "")}</p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export function SellerSettingsSection() {
  const [profile, setProfile] = useState<Record<string, unknown> | null>(null);
  const [formData, setFormData] = useState<SellerProfilePatchRequest>({
    display_name: "",
    bio: "",
    website: "",
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await getSellerProfile(controller.signal);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setProfile(data);
        setFormData({
          display_name: typeof data.display_name === "string" ? data.display_name : "",
          bio: typeof data.bio === "string" ? data.bio : "",
          website: typeof data.website === "string" ? data.website : "",
        });
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load seller profile."));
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
  }, []);

  const handleChange = useCallback((field: keyof SellerProfilePatchRequest, value: string) => {
    setFormData((current) => ({ ...current, [field]: value }));
  }, []);

  const handleSave = useCallback(async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const updated = await updateSellerProfile(formData);
      setProfile(updated);
      toast.success("Seller settings saved.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to update seller profile."));
    } finally {
      setSaving(false);
    }
  }, [formData]);

  return (
    <div className="route-stack">
      <SectionIntro
        title="Seller Settings"
        copy="Public seller identity, website, bio, compliance status, and onboarding readiness all live here."
        actions={(
          <>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/settings">Open seller page</Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/onboarding">Payouts & Tax</Link>
          </>
        )}
      />

      {error ? <p className="route-error">{error}</p> : null}

      <section className="settings-panel">
        <header className="settings-panel__header">
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Public Seller Profile</h3>
            <p className="settings-panel__meta">This is the identity buyers see on listings and marketplace pages.</p>
          </div>
        </header>
        <div className="settings-panel__content settings-panel__content--expanded">
          {loading ? (
            <p className="route-empty">Loading seller settings...</p>
          ) : (
            <form className="route-stack" onSubmit={handleSave}>
              <div className="route-grid-2">
                <label className="route-field">
                  <span className="route-label">Seller display name</span>
                  <input className="route-input" onChange={(event) => handleChange("display_name", event.target.value)} placeholder="Your name or company" type="text" value={formData.display_name || ""} />
                  <span className="route-empty">This appears as the seller name on all packages.</span>
                </label>
                <label className="route-field">
                  <span className="route-label">Website</span>
                  <input className="route-input" onChange={(event) => handleChange("website", event.target.value)} placeholder="https://..." type="url" value={formData.website || ""} />
                  <span className="route-empty">Portfolio, company, or docs site for buyer trust.</span>
                </label>
                <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                  <span className="route-label">Bio</span>
                  <textarea className="route-input text-sm" maxLength={4000} onChange={(event) => handleChange("bio", event.target.value)} placeholder="Tell buyers about you, your products, and your support style..." rows={5} value={formData.bio || ""} />
                </label>
              </div>

              <div className="route-inline" style={{ justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <span className="route-empty">Current profile loaded: {profile ? "Yes" : "No"}</span>
                <button className="route-btn route-btn--primary" disabled={saving} type="submit">
                  {saving ? "Saving..." : "Save seller settings"}
                </button>
              </div>
            </form>
          )}
        </div>
      </section>

      <section className="route-card">
        <h3 className="route-card-title">Compliance & Standing</h3>
        <div className="route-grid-2" style={{ marginTop: 16 }}>
          <MetricCard label="Account standing" value="Good" note="No active warnings or compliance notices are currently open." />
          <MetricCard label="Payout setup" value="Review" note="Use the onboarding branch to verify tax, Stripe, and payout readiness." />
        </div>
      </section>
    </div>
  );
}

export function BecomeSellerSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <div className="route-stack">
      <SectionIntro
        title="Become Seller"
        copy="This branch is the starting point for marketplace onboarding, payout setup, and tax readiness when you are not yet a seller."
        actions={(
          <>
            <Link className="route-btn route-btn--primary route-btn--small" href={isAuthenticated ? "/seller/onboarding" : "/login?next=/seller/onboarding"}>
              Start onboarding
            </Link>
            {!isAuthenticated ? (
              <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
                Create account
              </Link>
            ) : null}
          </>
        )}
      />

      <section className="route-card">
        <h3 className="route-card-title">What this unlocks</h3>
        <div className="route-grid-2" style={{ marginTop: 16 }}>
          <MetricCard label="Seller Console" value="Unlock" note="Sales, listings, payouts, and notifications become available after approval." />
          <MetricCard label="Seller Settings" value="Unlock" note="Public seller profile, bio, website, and compliance controls appear after onboarding." />
          <MetricCard label="Payouts & Tax" value="Prepare" note="Connect Stripe, verify tax details, and configure payout readiness." />
          <MetricCard label="Marketplace Presence" value="Launch" note="Publish listings and manage submissions through the marketplace workflow." />
        </div>
      </section>
    </div>
  );
}
