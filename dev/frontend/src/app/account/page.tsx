"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppHeader } from "@/components/layout/AppHeader";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import {
  getCurrentUser,
  getSubscriptionStatus,
  getAgentBudget,
  cancelSubscription,
  startSubscription,
  updateUsername,
  type AuthUser,
  type SubscriptionStatus,
  type AgentBudget,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";

export default function AccountPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const [user, setUser] = useState<AuthUser | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  
  const [cancellingSubscription, setCancellingSubscription] = useState(false);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);
  const [isEditingUsername, setIsEditingUsername] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [savingUsername, setSavingUsername] = useState(false);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    const [userResp, subResp, budgetResp] = await Promise.all([
      getCurrentUser(signal),
      getSubscriptionStatus(signal),
      getAgentBudget(signal).catch(() => null), // Gracefully handle if budget API not ready yet
    ]);
    
    setUser(userResp.user);
    setSubscription(subResp);
    setBudget(budgetResp);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        await loadData(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Failed to load account details.");
          setError(message);
          toast.error(message);
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [loadData]);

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

  const userInitial = user?.name ? user.name.charAt(0).toUpperCase() : user?.email ? user.email.charAt(0).toUpperCase() : "?";

  return (
    <main className="route-shell app-bg">
      <AppHeader
        title="Account"
        subtitle="Manage your profile, billing, and usage limits."
        backLink={{ href: "/workspace", label: "Back" }}
      />
      
      <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
        {error && <p className="route-error">{error}</p>}
        {isLoading ? (
          <div className="route-skeleton-grid" aria-busy="true" aria-live="polite">
             <article className="route-card route-stack route-skeleton--card">
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-skeleton route-skeleton--text" />
             </article>
          </div>
        ) : (
          <div className="route-stack">
            {/* Profile Section */}
            <section className="route-card">
              <h2 className="route-card-title">Forge for {user?.username || user?.id.substring(0, 8)}</h2>
              <div className="route-inline" style={{ marginTop: "1rem" }}>
                <div style={{
                  width: "64px",
                  height: "64px",
                  borderRadius: 0,
                  background: "var(--color-bg-secondary)",
                  border: "2px solid var(--color-border-subtle)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.5rem",
                  fontWeight: "bold",
                }}>
                  {userInitial}
                </div>
                <div style={{ flex: 1 }}>
                  <p className="route-label" style={{ marginBottom: "0.25rem" }}>My name</p>
                  <h3 className="ui-block-title" style={{ fontSize: "1.25rem", marginBottom: "0.25rem" }}>{user?.name || "No name set"}</h3>
                  <p className="route-empty" style={{ marginBottom: "0.5rem" }}>{user?.email}</p>
                  
                  {isEditingUsername ? (
                    <form 
                      className="route-inline" 
                      onSubmit={async (e) => {
                        e.preventDefault();
                        if (!newUsername.trim()) return;
                        setSavingUsername(true);
                        try {
                          await updateUsername(newUsername.trim());
                          if (user) {
                            setUser({ ...user, username: newUsername.trim() });
                          }
                          setIsEditingUsername(false);
                          toast.success("Username updated.");
                        } catch (err) {
                          toast.error(getErrorMessage(err, "Failed to update username."));
                        } finally {
                          setSavingUsername(false);
                        }
                      }}
                    >
                      <input 
                        className="route-input" 
                        value={newUsername} 
                        onChange={e => setNewUsername(e.target.value)}
                        placeholder="New username"
                        disabled={savingUsername}
                        style={{ maxWidth: "200px" }}
                      />
                      <button type="submit" className="route-btn route-btn--primary route-btn--small" disabled={savingUsername}>
                        {savingUsername ? "Saving..." : "Save"}
                      </button>
                      <button type="button" className="route-btn route-btn--secondary route-btn--small" onClick={() => setIsEditingUsername(false)} disabled={savingUsername}>
                        Cancel
                      </button>
                    </form>
                  ) : (
                    <div className="route-inline" style={{ alignItems: "center" }}>
                      <p className="route-empty" style={{ fontSize: "0.8rem", margin: 0 }}>
                        Username: {user?.username || "Not set"}
                      </p>
                      <button 
                        className="route-text-link" 
                        style={{ fontSize: "0.8rem" }} 
                        onClick={() => {
                          setNewUsername(user?.username || "");
                          setIsEditingUsername(true);
                        }}
                      >
                        Edit
                      </button>
                    </div>
                  )}

                  <p className="route-empty" style={{ fontSize: "0.8rem", marginTop: "0.75rem" }}>
                    ID: {user?.id}
                    {user?.member_number !== undefined && ` • Member #${user.member_number}`}
                  </p>
                  <div className="route-inline" style={{ marginTop: "0.75rem" }}>
                    <span className="route-chip">{subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE TIER"}</span>
                    {(user?.roles?.length ? user.roles : ["buyer"]).map((role) => (
                      <span className="route-chip" key={role}>{role}</span>
                    ))}
                  </div>
                </div>
              </div>
            </section>

            {user?.is_admin && (
              <section className="route-card">
                <h2 className="route-card-title">Admin Controls</h2>
                <div className="route-inline" style={{ marginTop: "1rem" }}>
                  <Link className="route-btn route-btn--secondary route-btn--small" href="/plugins">
                    Open Store
                  </Link>
                  <Link className="route-btn route-btn--secondary route-btn--small" href="/seller">
                    Seller Console
                  </Link>
                  <Link className="route-btn route-btn--secondary route-btn--small" href="/admin">
                    Admin Backoffice
                  </Link>
                </div>
              </section>
            )}

            {/* Usage & Limits */}
            <section className="route-card">
              <h2 className="route-card-title">Usage & Limits</h2>
              <p className="route-card-description" style={{ marginBottom: "1rem" }}>
                Track your platform storage and BYOK (Bring Your Own Key) estimates. Beta 0.1 includes lightweight storage and BYOK-only AI routing.
              </p>
              
              <div className="route-grid-2">
                <div className="app-border" style={{ padding: "1rem", borderRadius: 0, background: "var(--color-bg-secondary)" }}>
                  <div style={{ fontSize: "0.875rem", color: "var(--color-text-dim)", marginBottom: "0.5rem" }}>Storage</div>
                  <div style={{ fontSize: "1.5rem", fontWeight: "bold" }}>
                    {((user?.storage_used || 0) / (1024 * 1024)).toFixed(1)} / {((user?.storage_cap || 524288000) / (1024 * 1024)).toFixed(0)} MB
                  </div>
                  <div style={{ marginTop: "0.5rem", width: "100%", height: "4px", background: "var(--color-border-subtle)", borderRadius: 0 }}>
                    <div style={{ width: `${Math.min(100, ((user?.storage_used || 0) / (user?.storage_cap || 524288000)) * 100)}%`, height: "100%", background: "var(--color-text)", borderRadius: 0 }}></div>
                  </div>
                </div>
                <div className="app-border" style={{ padding: "1rem", borderRadius: 0, background: "var(--color-bg-secondary)" }}>
                  <div style={{ fontSize: "0.875rem", color: "var(--color-text-dim)", marginBottom: "0.5rem" }}>BYOK Estimate</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: "bold" }}>{budget?.tokens_used?.toLocaleString() || "0"}</div>
                  <div style={{ fontSize: "0.875rem", color: "var(--color-text-dim)" }}>Tokens used across all models</div>
                  <div style={{ marginTop: "0.5rem", fontSize: "0.75rem", color: "var(--color-text-dim)" }}>
                    * Does not reflect your actual provider bill.
                  </div>
                </div>
              </div>
            </section>

            {/* Security and Sessions */}
            <section className="route-card">
              <h2 className="route-card-title">Security & Sessions</h2>
              <p className="route-card-description">Active sessions and authentication methods.</p>
              
              <div className="app-border" style={{ marginTop: "1rem", padding: "1rem", borderRadius: 0, background: "var(--color-bg-secondary)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <h3 className="ui-block-title" style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>Current Session</h3>
                  <p className="route-empty" style={{ fontSize: "0.85rem" }}>This browser • Active now</p>
                </div>
                <span className="route-chip" style={{ background: "rgba(0, 255, 0, 0.1)", color: "lime", borderColor: "rgba(0, 255, 0, 0.2)" }}>Active</span>
              </div>
            </section>
          </div>
        )}
      </section>

      <ConfirmDialog
        cancelLabel="Keep subscription"
        confirmLabel="Cancel subscription"
        description="Your subscription will remain active until the end of the billing period."
        isPending={cancellingSubscription}
        onCancel={() => setConfirmCancelOpen(false)}
        onConfirm={() => void handleCancelSubscription()}
        open={confirmCancelOpen}
        title="Cancel subscription?"
      />
    </main>
  );
}
