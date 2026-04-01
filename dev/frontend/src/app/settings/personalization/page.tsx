"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { AppHeader } from "@/components/layout/AppHeader";
import { SettingsSidebar } from "@/components/settings/SettingsSidebar";
import { useAuth } from "@/hooks/useAuth";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import { usePersonalizationConvergence } from "@/hooks/usePersonalizationConvergence";
import { usePreferenceLearning } from "@/hooks/usePreferenceLearning";
import { toast } from "@/lib/toast";
import { useUserProfile } from "@/hooks/useUserProfile";
import { useTurnPayload } from "@/hooks/useTurnPayload";
import { type UserProfile } from "@/lib/api";

function formatPreferenceValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "On" : "Off";
  if (value === null || value === undefined || value === "") return "Not set";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function formatTimestamp(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(parsed);
}

function formatMetricLabel(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatMetricValue(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

export default function PersonalizationPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const { user, isAuthenticated } = useAuth();
  const { profile, loading, error, updateProfile, resetProfile, fetchProfile } = useUserProfile();
  const {
    report,
    loading: convergenceLoading,
    error: convergenceError,
  } = usePersonalizationConvergence();
  const {
    proposals,
    events,
    loading: learningLoading,
    error: learningError,
    acceptProposal,
    rejectProposal,
    revertEvent,
  } = usePreferenceLearning();
  const { payload: turnPayload, loading: turnPayloadLoading, error: turnPayloadError, refetch: refetchTurnPayload } = useTurnPayload();
  const [isResetting, setIsResetting] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [pendingProposalId, setPendingProposalId] = useState<string | null>(null);
  const [pendingEventId, setPendingEventId] = useState<string | null>(null);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
    },
    [],
  );

  const handleUpdate = useCallback(
    async (changes: Partial<UserProfile>) => {
      setSaveState("saving");
      try {
        await updateProfile(changes);
        setSaveState("saved");
        if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
        saveTimerRef.current = setTimeout(() => setSaveState("idle"), 1500);
      } catch {
        setSaveState("error");
      }
    },
    [updateProfile]
  );

  const handleNestedUpdate = useCallback(
    <K extends keyof UserProfile>(section: K, field: string, value: unknown) => {
      if (!profile) return;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const currentSection = (profile[section] || {}) as any;
      handleUpdate({
        [section]: { ...currentSection, [field]: value },
      } as Partial<UserProfile>);
    },
    [profile, handleUpdate]
  );

  const handleReset = useCallback(async () => {
    setIsResetting(true);
    setConfirmResetOpen(false);
    try {
      await resetProfile();
      toast.success("Personalization settings reset.");
    } catch {
      toast.error("Failed to reset personalization settings.");
    } finally {
      setIsResetting(false);
    }
  }, [resetProfile]);

  const handleAcceptProposal = useCallback(
    async (proposalId: string) => {
      setPendingProposalId(proposalId);
      try {
        await acceptProposal(proposalId);
        await fetchProfile();
        toast.success("Learned preference accepted.");
      } catch {
        toast.error("Failed to accept learned preference.");
      } finally {
        setPendingProposalId(null);
      }
    },
    [acceptProposal, fetchProfile]
  );

  const handleRejectProposal = useCallback(
    async (proposalId: string) => {
      setPendingProposalId(proposalId);
      try {
        await rejectProposal(proposalId);
        toast.success("Learned preference rejected.");
      } catch {
        toast.error("Failed to reject learned preference.");
      } finally {
        setPendingProposalId(null);
      }
    },
    [rejectProposal]
  );

  const handleRevertEvent = useCallback(
    async (eventId: string) => {
      setPendingEventId(eventId);
      try {
        await revertEvent(eventId);
        await fetchProfile();
        toast.success("Learned preference reverted.");
      } catch {
        toast.error("Failed to revert learned preference.");
      } finally {
        setPendingEventId(null);
      }
    },
    [fetchProfile, revertEvent]
  );

  return (
    <main className="route-shell app-bg">
      <AppHeader
        title="Personalization"
        subtitle="Customize how JuLia collaborates with you."
        backLink={{ href: "/settings", label: "Back" }}
      >
        <div className="route-actions">
          <span
            className={`settings-save-indicator settings-save-indicator--${saveState}`}
            role="status"
            aria-live="polite"
          >
            {saveState === "saving"
              ? "Saving..."
              : saveState === "saved"
                ? "Saved"
                : saveState === "error"
                  ? "Save failed"
                  : "Auto-save on"}
          </span>
          <button
            className="route-btn route-btn--secondary"
            disabled={isResetting || loading}
            onClick={() => setConfirmResetOpen(true)}
            type="button"
          >
            {isResetting ? "Resetting..." : "Reset defaults"}
          </button>
        </div>
      </AppHeader>

      <section
        className="route-content route-content--scrollable"
        data-keyboard-scroll="true"
        tabIndex={0}
      >
        <div className="settings-shell">
          <SettingsSidebar isAuthenticated={isAuthenticated} user={user} />

          <div className="settings-main">
            {error && <p className="route-error">{error.message}</p>}
            {loading ? (
              <section className="route-stack" aria-busy="true">
                {Array.from({ length: 3 }).map((_, index) => (
                  <article className="route-card route-stack" key={`settings-skeleton-${index}`}>
                    <div className="route-skeleton route-skeleton--title" />
                    <div className="route-skeleton route-skeleton--text" />
                    <div className="route-skeleton route-skeleton--line" />
                  </article>
                ))}
              </section>
            ) : profile ? (
              <ErrorBoundary fallbackDescription="Personalization crashed.">
                <div className="settings-panel">
              <header className="settings-panel__header flex justify-between items-center">
                <h3 className="settings-panel__title">What JuLia Knows</h3>
                <button
                  type="button"
                  onClick={() => refetchTurnPayload()}
                  disabled={turnPayloadLoading}
                  className="route-btn route-btn--secondary py-1 px-3 text-xs"
                >
                  {turnPayloadLoading ? "Refreshing..." : "Refresh Payload"}
                </button>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <p className="route-copy" style={{ marginTop: 0 }}>
                  This panel proves JuLia&apos;s working memory for the active project context. It shows exactly 
                  what policy and constraints are injected into the agent&apos;s runtime context upon tool usage and turn execution.
                </p>
                {turnPayloadError ? (
                  <p className="route-error">{turnPayloadError.message}</p>
                ) : turnPayloadLoading && !turnPayload ? (
                  <div className="route-skeleton route-skeleton--text" />
                ) : turnPayload ? (
                  <div className="route-card" style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)", overflowX: "auto" }}>
                    <pre className="text-xs font-mono text-[var(--app-text)] m-0">
                      {JSON.stringify(turnPayload, null, 2)}
                    </pre>
                  </div>
                ) : null}
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Autonomy & Planning</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Autonomy Level</span>
                    <select
                      className="route-select"
                      value={profile.autonomy?.level || "medium"}
                      onChange={(e) => handleNestedUpdate("autonomy", "level", e.target.value)}
                    >
                      <option value="low">Low (Ask frequently)</option>
                      <option value="medium">Medium (Balanced)</option>
                      <option value="high">High (Maximum autonomy)</option>
                    </select>
                  </label>
                  <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-ask-irreversible"
                        checked={profile.autonomy?.ask_before_irreversible ?? true}
                        onChange={(e) =>
                          handleNestedUpdate("autonomy", "ask_before_irreversible", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-ask-irreversible" className="route-label" style={{ margin: 0 }}>
                        Ask before irreversible actions
                      </label>
                    </div>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-propose-plan"
                        checked={profile.autonomy?.propose_plan_for_multi_step ?? true}
                        onChange={(e) =>
                          handleNestedUpdate(
                            "autonomy",
                            "propose_plan_for_multi_step",
                            e.target.checked
                          )
                        }
                      />
                      <label htmlFor="chk-propose-plan" className="route-label" style={{ margin: 0 }}>
                        Propose plan for multi-step tasks
                      </label>
                    </div>
                  </div>
                </div>
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Clarification</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Frequency</span>
                    <select
                      className="route-select"
                      value={profile.clarification?.frequency || "medium"}
                      onChange={(e) => handleNestedUpdate("clarification", "frequency", e.target.value)}
                    >
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                    </select>
                  </label>
                  <label className="route-field">
                    <span className="route-label">Max questions per turn</span>
                    <input
                      type="number"
                      min={0}
                      max={10}
                      className="route-input"
                      value={profile.clarification?.max_unsolicited_questions_per_turn ?? 2}
                      onChange={(e) =>
                        handleNestedUpdate(
                          "clarification",
                          "max_unsolicited_questions_per_turn",
                          parseInt(e.target.value, 10) || 0
                        )
                      }
                    />
                  </label>
                  <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-prefer-infer"
                        checked={profile.clarification?.prefer_infer_over_ask ?? false}
                        onChange={(e) =>
                          handleNestedUpdate("clarification", "prefer_infer_over_ask", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-prefer-infer" className="route-label" style={{ margin: 0 }}>
                        Prefer inferring over asking
                      </label>
                    </div>
                  </div>
                </div>
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Explanation</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Explanation Depth</span>
                    <select
                      className="route-select"
                      value={profile.explanation?.depth || "brief"}
                      onChange={(e) => handleNestedUpdate("explanation", "depth", e.target.value)}
                    >
                      <option value="none">None</option>
                      <option value="brief">Brief</option>
                      <option value="full">Full</option>
                    </select>
                  </label>
                  <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-show-inferred"
                        checked={profile.explanation?.show_inferred_defaults ?? true}
                        onChange={(e) =>
                          handleNestedUpdate("explanation", "show_inferred_defaults", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-show-inferred" className="route-label" style={{ margin: 0 }}>
                        Show inferred defaults
                      </label>
                    </div>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-show-tool"
                        checked={profile.explanation?.show_tool_usage ?? false}
                        onChange={(e) =>
                          handleNestedUpdate("explanation", "show_tool_usage", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-show-tool" className="route-label" style={{ margin: 0 }}>
                        Show tool usage
                      </label>
                    </div>
                  </div>
                </div>
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Communication</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Response Length</span>
                    <select
                      className="route-select"
                      value={profile.communication?.response_length || "balanced"}
                      onChange={(e) =>
                        handleNestedUpdate("communication", "response_length", e.target.value)
                      }
                    >
                      <option value="concise">Concise</option>
                      <option value="balanced">Balanced</option>
                      <option value="verbose">Verbose</option>
                    </select>
                  </label>
                  <label className="route-field">
                    <span className="route-label">Tone</span>
                    <select
                      className="route-select"
                      value={profile.communication?.tone || "professional"}
                      onChange={(e) => handleNestedUpdate("communication", "tone", e.target.value)}
                    >
                      <option value="formal">Formal</option>
                      <option value="professional">Professional</option>
                      <option value="casual">Casual</option>
                    </select>
                  </label>
                  <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-summarize-long"
                        checked={profile.communication?.summarize_long_responses ?? true}
                        onChange={(e) =>
                          handleNestedUpdate("communication", "summarize_long_responses", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-summarize-long" className="route-label" style={{ margin: 0 }}>
                        Summarize long responses
                      </label>
                    </div>
                  </div>
                </div>
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Validation</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Validation Mode</span>
                    <select
                      className="route-select"
                      value={profile.validation?.mode || "propose"}
                      onChange={(e) => handleNestedUpdate("validation", "mode", e.target.value)}
                    >
                      <option value="auto">Auto-run</option>
                      <option value="propose">Propose</option>
                      <option value="skip">Skip</option>
                    </select>
                  </label>
                  <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                    <div className="route-inline" style={{ marginTop: 8 }}>
                      <input
                        type="checkbox"
                        className="route-checkbox"
                        id="chk-auto-run"
                        checked={profile.validation?.auto_run_on_save ?? false}
                        onChange={(e) =>
                          handleNestedUpdate("validation", "auto_run_on_save", e.target.checked)
                        }
                      />
                      <label htmlFor="chk-auto-run" className="route-label" style={{ margin: 0 }}>
                        Auto run on save
                      </label>
                    </div>
                  </div>
                </div>
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Convergence</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                {convergenceError ? <p className="route-error">{convergenceError.message}</p> : null}
                {convergenceLoading && !report ? (
                  <article className="route-card route-stack" aria-busy="true">
                    <div className="route-skeleton route-skeleton--title" />
                    <div className="route-skeleton route-skeleton--text" />
                    <div className="route-skeleton route-skeleton--line" />
                  </article>
                ) : report ? (
                  <div className="route-stack" style={{ gap: 12 }}>
                    <article
                      className="route-card"
                      style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)" }}
                    >
                      <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                        <div>
                          <h4 className="route-card-title" style={{ marginBottom: 6 }}>
                            Phase 7 report
                          </h4>
                          <p className="route-copy" style={{ margin: 0 }}>
                            {report.status === "pass" ? "Benchmarks currently pass." : "Benchmarks still need tuning."}
                          </p>
                        </div>
                        <span className="route-copy" style={{ margin: 0 }}>
                          {formatTimestamp(report.generated_at)}
                        </span>
                      </div>
                      <div className="route-grid-2" style={{ marginTop: 12 }}>
                        {Object.entries(report.metrics).map(([metricId, metric]) => (
                          <div
                            key={metricId}
                            className="route-card"
                            style={{ border: "1px solid var(--app-border)", background: "var(--app-surface)" }}
                          >
                            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                              <strong>{formatMetricLabel(metricId)}</strong>
                              <span>{metric.passed ? "Pass" : "Tune"}</span>
                            </div>
                            <p className="route-copy" style={{ marginBottom: 0 }}>
                              Baseline {formatMetricValue(metric.baseline)} {"->"} Personalized{" "}
                              {formatMetricValue(metric.personalized)}
                            </p>
                          </div>
                        ))}
                      </div>
                    </article>

                    <article
                      className="route-card"
                      style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)" }}
                    >
                      <h4 className="route-card-title" style={{ marginBottom: 8 }}>
                        Scenario coverage
                      </h4>
                      <div className="route-stack" style={{ gap: 10 }}>
                        {report.scenarios.map((scenario) => (
                          <article
                            key={scenario.scenario_id}
                            className="route-card"
                            style={{ border: "1px solid var(--app-border)", background: "var(--app-surface)" }}
                          >
                            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                              <strong>{scenario.label}</strong>
                              <span>{scenario.personalized_matches_expectation ? "Pass" : "Tune"}</span>
                            </div>
                            <p className="route-copy" style={{ marginBottom: 0 }}>
                              Baseline:{" "}
                              {formatPreferenceValue(
                                scenario.baseline["classification"] ??
                                  scenario.baseline["consistency_score"] ??
                                  scenario.baseline["response_length"] ??
                                  scenario.baseline["propose_plan_threshold"],
                              )}
                              {" | "}
                              Personalized:{" "}
                              {formatPreferenceValue(
                                scenario.personalized["classification"] ??
                                  scenario.personalized["consistency_score"] ??
                                  scenario.personalized["response_length"] ??
                                  scenario.personalized["propose_plan_threshold"],
                              )}
                            </p>
                          </article>
                        ))}
                      </div>
                    </article>

                    <article
                      className="route-card"
                      style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)" }}
                    >
                      <h4 className="route-card-title" style={{ marginBottom: 8 }}>
                        Tuned surfaces
                      </h4>
                      <div className="route-stack" style={{ gap: 8 }}>
                        {report.tuning_adjustments.map((item) => (
                          <p className="route-copy" key={item.adjustment_id} style={{ margin: 0 }}>
                            <strong>{item.area}:</strong> {item.change}
                          </p>
                        ))}
                        {report.control_audit.removed_controls.map((control) => (
                          <p className="route-copy" key={control.control_id} style={{ margin: 0 }}>
                            <strong>Removed:</strong> {control.label} - {control.reason}
                          </p>
                        ))}
                      </div>
                    </article>
                  </div>
                ) : null}
              </div>

              <header className="settings-panel__header">
                <h3 className="settings-panel__title">Adaptive Learning</h3>
              </header>
              <div className="settings-panel__content settings-panel__content--expanded">
                <div
                  className="route-card"
                  style={{
                    background: "var(--app-bg-inset)",
                    border: "1px solid var(--app-border)",
                    marginBottom: 16,
                  }}
                >
                  <h4 className="route-card-title" style={{ marginBottom: 8 }}>
                    Learning guardrails
                  </h4>
                  <p className="route-copy" style={{ margin: 0 }}>
                    JuLia logs one-off corrections, keeps session-only behavior temporary, and only proposes a
                    durable preference after 3 matching corrections. Durable changes still require explicit review.
                  </p>
                </div>

                {learningError ? (
                  <p className="route-error">{learningError.message}</p>
                ) : null}

                <div className="route-stack" style={{ gap: 12 }}>
                  <div
                    className="route-card"
                    style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)" }}
                  >
                    <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                      <h4 className="route-card-title" style={{ margin: 0 }}>
                        Pending Review
                      </h4>
                      <span className="route-copy" style={{ margin: 0 }}>
                        {learningLoading ? "Refreshing..." : `${proposals.length} pending`}
                      </span>
                    </div>
                    {proposals.length === 0 ? (
                      <p className="route-copy" style={{ marginTop: 12, marginBottom: 0 }}>
                        No learned preference proposals are waiting for review.
                      </p>
                    ) : (
                      <div className="route-stack" style={{ gap: 12, marginTop: 12 }}>
                        {proposals.map((proposal) => {
                          const isPending = pendingProposalId === proposal.proposal_id;
                          return (
                            <article
                              key={proposal.proposal_id}
                              className="route-card"
                              style={{ border: "1px solid var(--app-border)", background: "var(--app-surface)" }}
                            >
                              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                                <div>
                                  <h5 className="route-card-title" style={{ marginBottom: 6 }}>
                                    {proposal.display_label}
                                  </h5>
                                  <p className="route-copy" style={{ marginTop: 0, marginBottom: 8 }}>
                                    {proposal.summary}
                                  </p>
                                </div>
                                <span
                                  style={{
                                    whiteSpace: "nowrap",
                                    fontSize: 12,
                                    fontWeight: 600,
                                    color: "var(--app-text-muted)",
                                    background: "var(--app-bg)",
                                    border: "1px solid var(--app-border)",
                                    borderRadius: 0,
                                    padding: "4px 10px",
                                  }}
                                >
                                  {proposal.confidence.toFixed(2)} confidence
                                </span>
                              </div>
                              <div className="route-grid-2" style={{ marginBottom: 12 }}>
                                <div className="route-copy" style={{ margin: 0 }}>
                                  <strong>Current:</strong> {formatPreferenceValue(proposal.current_profile_value)}
                                </div>
                                <div className="route-copy" style={{ margin: 0 }}>
                                  <strong>Proposed:</strong> {formatPreferenceValue(proposal.proposed_profile_value)}
                                </div>
                                <div className="route-copy" style={{ margin: 0 }}>
                                  <strong>Evidence:</strong> {proposal.matching_corrections} matching correction(s)
                                </div>
                                <div className="route-copy" style={{ margin: 0 }}>
                                  <strong>Scope:</strong> {proposal.profile_tier}
                                  {proposal.project_id ? ` / ${proposal.project_id}` : ""}
                                </div>
                              </div>
                              {Object.keys(proposal.suggested_session_overrides || {}).length > 0 ? (
                                <p className="route-copy" style={{ marginTop: 0, marginBottom: 12 }}>
                                  Until you accept this, the learned behavior stays session-scoped:{" "}
                                  <code>{JSON.stringify(proposal.suggested_session_overrides)}</code>
                                </p>
                              ) : null}
                              <div className="route-inline" style={{ gap: 8 }}>
                                <button
                                  className="route-btn route-btn--primary"
                                  disabled={isPending}
                                  onClick={() => void handleAcceptProposal(proposal.proposal_id)}
                                  type="button"
                                >
                                  {isPending ? "Working..." : "Accept"}
                                </button>
                                <button
                                  className="route-btn route-btn--secondary"
                                  disabled={isPending}
                                  onClick={() => void handleRejectProposal(proposal.proposal_id)}
                                  type="button"
                                >
                                  Reject
                                </button>
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div
                    className="route-card"
                    style={{ border: "1px solid var(--app-border)", background: "var(--app-bg-inset)" }}
                  >
                    <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                      <h4 className="route-card-title" style={{ margin: 0 }}>
                        Learning History
                      </h4>
                      <span className="route-copy" style={{ margin: 0 }}>
                        {events.length} recent event{events.length === 1 ? "" : "s"}
                      </span>
                    </div>
                    {events.length === 0 ? (
                      <p className="route-copy" style={{ marginTop: 12, marginBottom: 0 }}>
                        JuLia has not logged any preference learning events yet.
                      </p>
                    ) : (
                      <div className="route-stack" style={{ gap: 10, marginTop: 12 }}>
                        {events.map((event) => {
                          const isPending = pendingEventId === event.event_id;
                          return (
                            <article
                              key={event.event_id}
                              className="route-card"
                              style={{ border: "1px solid var(--app-border)", background: "var(--app-surface)" }}
                            >
                              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                                <div>
                                  <h5 className="route-card-title" style={{ marginBottom: 6 }}>
                                    {event.summary}
                                  </h5>
                                  <p className="route-copy" style={{ marginTop: 0, marginBottom: 8 }}>
                                    {formatTimestamp(event.created_at)}
                                  </p>
                                </div>
                                <span
                                  style={{
                                    fontSize: 12,
                                    fontWeight: 600,
                                    color: "var(--app-text-muted)",
                                    background: "var(--app-bg)",
                                    border: "1px solid var(--app-border)",
                                    borderRadius: 0,
                                    padding: "4px 10px",
                                  }}
                                >
                                  {event.event_type}
                                </span>
                              </div>
                              {(event.current_value !== null && event.current_value !== undefined) ||
                              (event.proposed_value !== null && event.proposed_value !== undefined) ? (
                                <div className="route-grid-2" style={{ marginBottom: 8 }}>
                                  <div className="route-copy" style={{ margin: 0 }}>
                                    <strong>Before:</strong> {formatPreferenceValue(event.current_value)}
                                  </div>
                                  <div className="route-copy" style={{ margin: 0 }}>
                                    <strong>After:</strong> {formatPreferenceValue(event.proposed_value)}
                                  </div>
                                </div>
                              ) : null}
                              {event.revertible ? (
                                <button
                                  className="route-btn route-btn--secondary"
                                  disabled={isPending}
                                  onClick={() => void handleRevertEvent(event.event_id)}
                                  type="button"
                                >
                                  {isPending ? "Reverting..." : "Revert change"}
                                </button>
                              ) : null}
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              </div>

                </div>
              </ErrorBoundary>
            ) : null}
          </div>
        </div>
      </section>

      <ConfirmDialog
        cancelLabel="Keep settings"
        confirmLabel="Reset settings"
        description="This will overwrite your personalization preferences with defaults."
        isPending={isResetting}
        onCancel={() => setConfirmResetOpen(false)}
        onConfirm={() => void handleReset()}
        open={confirmResetOpen}
        title="Reset personalization?"
      />
    </main>
  );
}
