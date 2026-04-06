"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { RequireForgeName } from "@/components/account/RequireForgeName";
import { AppHeader } from "@/components/layout/AppHeader";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import {
  getAccountLimits,
  getAccountProfile,
  getAccountSessions,
  revokeAccountSession,
  updateAccountProfile,
  type AccountLimitsResponse,
  type AccountProfile,
  type AccountSessionRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function formatBytesToMb(value: number): string {
  return `${(Math.max(0, value) / (1024 * 1024)).toFixed(1)} MB`;
}

function formatProviderLabel(value: string): string {
  const token = value.trim().toLowerCase();
  if (!token) return "Unknown";
  if (token === "password") return "Email + password";
  if (token === "google") return "Google";
  return token.charAt(0).toUpperCase() + token.slice(1);
}

function formatTimestamp(value: string | null | undefined): string {
  const token = String(value ?? "").trim();
  if (!token) return "Unknown";
  const parsed = new Date(token);
  if (Number.isNaN(parsed.getTime())) {
    return token;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(parsed);
}

export default function AccountPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [limits, setLimits] = useState<AccountLimitsResponse | null>(null);
  const [sessions, setSessions] = useState<AccountSessionRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isEditingUsername, setIsEditingUsername] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [savingUsername, setSavingUsername] = useState(false);
  const [revokingSessionId, setRevokingSessionId] = useState<string | null>(null);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    const [profilePayload, limitsPayload, sessionsPayload] = await Promise.all([
      getAccountProfile(signal),
      getAccountLimits(signal),
      getAccountSessions(signal),
    ]);
    setProfile(profilePayload);
    setLimits(limitsPayload);
    setSessions(Array.isArray(sessionsPayload.sessions) ? sessionsPayload.sessions : []);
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

  const handleUsernameSave = useCallback(async () => {
    const username = newUsername.trim();
    if (!username) {
      return;
    }
    setSavingUsername(true);
    setError(null);
    try {
      const updatedProfile = await updateAccountProfile({ username });
      setProfile(updatedProfile);
      setIsEditingUsername(false);
      toast.success("Username updated.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to update username.");
      setError(message);
      toast.error(message);
    } finally {
      setSavingUsername(false);
    }
  }, [newUsername]);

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

  const storageUsedBytes = Number(profile?.storage_used_bytes ?? 0);
  const storageCapBytes = Number(profile?.storage_cap_bytes ?? 0);
  const storageUsedPercent = storageCapBytes > 0
    ? Math.min(100, (storageUsedBytes / storageCapBytes) * 100)
    : 0;
  const uploadLimitBytes = Number(limits?.upload_policy?.max_file_size_bytes ?? 0);
  const dailyUploadBytes = Number(limits?.quota_policy?.max_upload_bandwidth_day_bytes ?? 0);
  const userInitial = (profile?.display_name || profile?.email || "?").trim().charAt(0).toUpperCase() || "?";

  return (
    <RequireForgeName>
      <main className="route-shell app-bg">
        <AppHeader
          title="Account"
          subtitle="Manage your Forge identity, sessions, and storage limits."
          backLink={{ href: "/workspace", label: "Back" }}
        />

        <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
          {error ? <p className="route-error">{error}</p> : null}
          {isLoading ? (
            <div className="route-skeleton-grid" aria-busy="true" aria-live="polite">
              <article className="route-card route-stack route-skeleton--card">
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-skeleton route-skeleton--text" />
              </article>
            </div>
          ) : (
            <div className="route-stack">
              <section className="route-card">
                <h2 className="route-card-title">{profile?.card_title || "Forge account"}</h2>
                <div className="route-inline" style={{ marginTop: "1rem", alignItems: "flex-start" }}>
                <div
                  style={{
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
                  }}
                >
                  {userInitial}
                </div>
                <div style={{ flex: 1 }}>
                  <p className="route-label" style={{ marginBottom: "0.25rem" }}>My name</p>
                  <h3 className="ui-block-title" style={{ fontSize: "1.25rem", marginBottom: "0.25rem" }}>
                    {profile?.display_name || "No name set"}
                  </h3>
                  <p className="route-empty" style={{ marginBottom: "0.75rem" }}>{profile?.email}</p>

                  <div className="route-inline" style={{ alignItems: "center", flexWrap: "wrap", marginBottom: "0.75rem" }}>
                    <p className="route-empty" style={{ fontSize: "0.8rem", margin: 0 }}>
                      Forge name: {profile?.forge_name || "Not set"}
                    </p>
                    {profile?.forge_name ? (
                      <span className="route-chip">Locked</span>
                    ) : (
                      <Link className="route-text-link" href="/forge/setup">
                        Set Forge name
                      </Link>
                    )}
                  </div>

                  {isEditingUsername ? (
                    <form
                      className="route-inline"
                      onSubmit={async (event) => {
                        event.preventDefault();
                        await handleUsernameSave();
                      }}
                    >
                      <input
                        className="route-input"
                        disabled={savingUsername}
                        onChange={(event) => setNewUsername(event.target.value)}
                        placeholder="New username"
                        style={{ maxWidth: "200px" }}
                        value={newUsername}
                      />
                      <button className="route-btn route-btn--primary route-btn--small" disabled={savingUsername} type="submit">
                        {savingUsername ? "Saving..." : "Save"}
                      </button>
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        disabled={savingUsername}
                        onClick={() => setIsEditingUsername(false)}
                        type="button"
                      >
                        Cancel
                      </button>
                    </form>
                  ) : (
                    <div className="route-inline" style={{ alignItems: "center" }}>
                      <p className="route-empty" style={{ fontSize: "0.8rem", margin: 0 }}>
                        Username: {profile?.username || "Not set"}
                      </p>
                      <button
                        className="route-text-link"
                        onClick={() => {
                          setNewUsername(profile?.username || "");
                          setIsEditingUsername(true);
                        }}
                        style={{ fontSize: "0.8rem" }}
                        type="button"
                      >
                        Edit
                      </button>
                    </div>
                  )}

                  <p className="route-empty" style={{ fontSize: "0.8rem", marginTop: "0.75rem" }}>
                    Member #{profile?.member_number ?? 0}
                  </p>
                  <p className="route-empty" style={{ fontSize: "0.8rem", marginTop: "0.35rem" }}>
                    {profile?.username_can_change_at
                      ? `Username cooldown active until ${formatTimestamp(profile.username_can_change_at)}.`
                      : `Username changes are limited to once every ${profile?.username_change_cooldown_days ?? 30} days.`}
                  </p>
                  <div className="route-inline" style={{ marginTop: "0.75rem" }}>
                    <span className="route-chip">{String(profile?.plan_tier || "free").toUpperCase()}</span>
                    {(profile?.roles?.length ? profile.roles : ["buyer"]).map((role) => (
                      <span className="route-chip" key={role}>{role}</span>
                    ))}
                    {(profile?.auth_provider_hints ?? []).map((provider) => (
                      <span className="route-chip" key={provider}>{formatProviderLabel(provider)}</span>
                    ))}
                  </div>
                </div>
              </div>
              </section>

            <section className="route-grid-2">
              <article className="route-card route-stack">
                <span className="route-label">Storage</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>
                  {formatBytesToMb(storageUsedBytes)} / {formatBytesToMb(storageCapBytes)}
                </h2>
                <p className="route-empty">
                  Free beta storage is capped at {formatBytesToMb(storageCapBytes)} and enforced before uploads or managed runtime writes continue.
                </p>
                <div style={{ marginTop: "0.5rem", width: "100%", height: "4px", background: "var(--color-border-subtle)" }}>
                  <div
                    style={{
                      width: `${storageUsedPercent}%`,
                      height: "100%",
                      background: "var(--color-text)",
                    }}
                  />
                </div>
                <div className="route-inline" style={{ marginTop: "0.75rem" }}>
                  <span className="route-chip">Upload max {formatBytesToMb(uploadLimitBytes)}</span>
                  <span className="route-chip">Daily upload {formatBytesToMb(dailyUploadBytes)}</span>
                </div>
              </article>

              <article className="route-card route-stack">
                <span className="route-label">Beta usage model</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>BYOK only</h2>
                <p className="route-empty">
                  Forge beta 0.1 does not include shared platform AI usage. Bring your own provider keys for model traffic.
                </p>
                <div className="route-inline" style={{ marginTop: "0.75rem" }}>
                  <span className="route-chip">No subscriptions in beta 0.1</span>
                  <span className="route-chip">No marketplace entitlement required</span>
                </div>
              </article>
            </section>

            <section className="route-card">
              <h2 className="route-card-title">Security & Sessions</h2>
              <p className="route-card-description">
                Active sessions and auth methods stay here so the beta account surface remains focused on identity and security.
              </p>

              <div className="route-stack" style={{ marginTop: "1rem" }}>
                {sessions.length === 0 ? (
                  <p className="route-empty">No active sessions are registered on this account.</p>
                ) : (
                  sessions.map((session, index) => (
                    <div
                      className="app-border"
                      key={session.id}
                      style={{
                        padding: "1rem",
                        borderRadius: 0,
                        background: "var(--color-bg-secondary)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "1rem",
                      }}
                    >
                      <div>
                        <h3 className="ui-block-title" style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>
                          {index === 0 ? "Most recent session" : "Active session"}
                        </h3>
                        <p className="route-empty" style={{ fontSize: "0.85rem", marginBottom: "0.25rem" }}>
                          Provider: {formatProviderLabel(String(session.provider ?? profile?.auth_provider_hints?.[0] ?? ""))}
                        </p>
                        <p className="route-empty" style={{ fontSize: "0.8rem" }}>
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
            </div>
          )}
        </section>
      </main>
    </RequireForgeName>
  );
}
