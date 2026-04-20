"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import type { UserProfile } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useUserProfile } from "@/hooks/useUserProfile";
import { getErrorMessage } from "@/lib/utils";

import { isRecord } from "./settingsUtils";
import type { SaveState } from "./settingsTypes";

export function AgentPersonalizationPanel() {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const {
    profile,
    loading: profileLoading,
    error: profileError,
    updateProfile,
  } = useUserProfile();
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [workspaceInstructions, setWorkspaceInstructions] = useState("");
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const workspaceInstructionsRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
    },
    [],
  );

  const handleProfileUpdate = useCallback(
    async (section: keyof UserProfile, field: string, value: unknown) => {
      if (!profile) {
        return;
      }
      const currentSection = isRecord(profile[section])
        ? (profile[section] as Record<string, unknown>)
        : {};
      setSaveError(null);
      setSaveState("saving");
      try {
        await updateProfile({ [section]: { ...currentSection, [field]: value } } as Partial<UserProfile>);
        setSaveState("saved");
        if (saveTimerRef.current) {
          clearTimeout(saveTimerRef.current);
        }
        saveTimerRef.current = setTimeout(() => {
          saveTimerRef.current = null;
          setSaveState("idle");
        }, 1500);
      } catch (cause) {
        setSaveError(getErrorMessage(cause, "Failed to update personalization."));
        setSaveState("error");
      }
    },
    [profile, updateProfile],
  );

  useEffect(() => {
    setWorkspaceInstructions(profile?.coding_style?.extra_notes || "");
  }, [profile?.coding_style?.extra_notes]);

  const saveWorkspaceInstructions = useCallback(() => {
    if (!profile) {
      return;
    }
    const nextValue = workspaceInstructionsRef.current?.value ?? workspaceInstructions;
    if (nextValue === (profile.coding_style?.extra_notes || "")) {
      return;
    }
    void handleProfileUpdate("coding_style", "extra_notes", nextValue);
  }, [handleProfileUpdate, profile, workspaceInstructions]);

  if (authLoading) {
    return (
      <section className="route-card">
        <div
          className="route-inline"
          style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
        >
          <div className="route-stack" style={{ gap: 6 }}>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
            <p className="route-copy" style={{ margin: 0 }}>Loading collaboration controls.</p>
          </div>
        </div>
        <div className="route-stack" style={{ marginTop: 16 }}>
          <p className="route-empty">Loading account state...</p>
        </div>
      </section>
    );
  }

  if (!isAuthenticated || !user) {
    return (
      <section className="route-card">
        <div
          className="route-inline"
          style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
        >
          <div className="route-stack" style={{ gap: 6 }}>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
            <p className="route-copy" style={{ margin: 0 }}>
              Sign in to tune how Forge plans, asks, validates, and explains.
            </p>
          </div>
        </div>
        <div className="route-stack" style={{ marginTop: 16 }}>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/workspace">
              Log in
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
              Create account
            </Link>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
          <p className="route-copy" style={{ margin: 0 }}>High-signal collaboration defaults for workspace chat.</p>
        </div>
        {saveState === "idle" ? null : (
          <span className={`settings-save-indicator settings-save-indicator--${saveState}`} role="status" aria-live="polite">
            {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Save failed"}
          </span>
        )}
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        {profileError ? <p className="route-error">{profileError.message}</p> : null}
        {saveError ? <p className="route-error">{saveError}</p> : null}
        {profileLoading || !profile ? (
          <p className="route-empty">Loading personalization controls...</p>
        ) : (
          <div className="route-stack">
            <div className="route-grid-2">
              <label className="route-field">
                <span className="route-label">Autonomy level</span>
                <select
                  className="route-select"
                  onChange={(event) => void handleProfileUpdate("autonomy", "level", event.target.value)}
                  value={profile.autonomy?.level || "medium"}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Clarification frequency</span>
                <select
                  className="route-select"
                  onChange={(event) => void handleProfileUpdate("clarification", "frequency", event.target.value)}
                  value={profile.clarification?.frequency || "medium"}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Response length</span>
                <select
                  className="route-select"
                  onChange={(event) => void handleProfileUpdate("communication", "response_length", event.target.value)}
                  value={profile.communication?.response_length || "balanced"}
                >
                  <option value="concise">Concise</option>
                  <option value="balanced">Balanced</option>
                  <option value="verbose">Verbose</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Validation mode</span>
                <select
                  className="route-select"
                  onChange={(event) => void handleProfileUpdate("validation", "mode", event.target.value)}
                  value={profile.validation?.mode || "propose"}
                >
                  <option value="auto">Auto-run</option>
                  <option value="propose">Propose</option>
                  <option value="skip">Skip</option>
                </select>
              </label>
            </div>

            <div className="route-stack" style={{ gap: 10 }}>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input
                  checked={profile.autonomy?.ask_before_irreversible ?? true}
                  className="route-checkbox"
                  onChange={(event) => void handleProfileUpdate("autonomy", "ask_before_irreversible", event.target.checked)}
                  type="checkbox"
                />
                <span className="route-label" style={{ margin: 0 }}>Ask before irreversible actions</span>
              </label>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input
                  checked={profile.clarification?.prefer_infer_over_ask ?? false}
                  className="route-checkbox"
                  onChange={(event) => void handleProfileUpdate("clarification", "prefer_infer_over_ask", event.target.checked)}
                  type="checkbox"
                />
                <span className="route-label" style={{ margin: 0 }}>Prefer inferring over asking</span>
              </label>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input
                  checked={profile.explanation?.show_tool_usage ?? false}
                  className="route-checkbox"
                  onChange={(event) => void handleProfileUpdate("explanation", "show_tool_usage", event.target.checked)}
                  type="checkbox"
                />
                <span className="route-label" style={{ margin: 0 }}>Show tool usage</span>
              </label>
            </div>

            <div className="route-stack" style={{ gap: 10 }}>
              <label className="route-field">
                <span className="route-label">Workspace instructions</span>
                <textarea
                  className="route-input"
                  onChange={(event) => setWorkspaceInstructions(event.target.value)}
                  placeholder="Tell Forge how to work across this workspace: preferred patterns, constraints, and recurring expectations."
                  ref={workspaceInstructionsRef}
                  rows={6}
                  style={{ width: "100%", resize: "vertical", minHeight: 136 }}
                  value={workspaceInstructions}
                />
              </label>
              <div
                className="route-inline"
                style={{ justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}
              >
                <p className="route-empty" style={{ margin: 0 }}>
                  Forge applies these instructions across workspace conversations. Project instructions can narrow them for one project.
                </p>
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  disabled={saveState === "saving"}
                  onClick={saveWorkspaceInstructions}
                  type="button"
                >
                  Save workspace instructions
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
