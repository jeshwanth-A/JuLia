"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { useWorkspaceState } from "@/components/workspace/WorkspaceStateContext";
import type { SettingsPayload, UserProfile } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useUserProfile } from "@/hooks/useUserProfile";
import { getErrorMessage } from "@/lib/utils";

import { getAtPath, isRecord } from "./settingsUtils";
import type { SaveState } from "./settingsTypes";

interface AgentPersonalizationPanelProps {
  settings?: SettingsPayload;
  onUpdateSetting?: (path: string, value: unknown) => void;
  compact?: boolean;
}

export function AgentPersonalizationPanel({
  settings = {},
  onUpdateSetting,
  compact = false,
}: AgentPersonalizationPanelProps = {}) {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const {
    state: { autoScrollEnabled },
    setAutoScrollEnabled,
  } = useWorkspaceState();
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
  const showFollowUpPrompt = getAtPath(settings, "plugin.loop.show_followup_prompt") !== false;
  const showTokenUsage = getAtPath(settings, "plugin.loop.show_token_usage") !== false;

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
    },
    [],
  );

  const handleProfileSectionUpdate = useCallback(
    async (section: keyof UserProfile, patch: Record<string, unknown>) => {
      if (!profile) {
        return;
      }
      const currentSection = isRecord(profile[section])
        ? (profile[section] as Record<string, unknown>)
        : {};
      setSaveError(null);
      setSaveState("saving");
      try {
        await updateProfile({ [section]: { ...currentSection, ...patch } } as Partial<UserProfile>);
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

  const handleProfileUpdate = useCallback(
    async (section: keyof UserProfile, field: string, value: unknown) => {
      await handleProfileSectionUpdate(section, { [field]: value });
    },
    [handleProfileSectionUpdate],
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

  const updateFollowUpPrompt = useCallback(
    (enabled: boolean) => {
      onUpdateSetting?.("plugin.loop.show_followup_prompt", enabled);
    },
    [onUpdateSetting],
  );

  const updateTokenUsage = useCallback(
    (enabled: boolean) => {
      onUpdateSetting?.("plugin.loop.show_token_usage", enabled);
    },
    [onUpdateSetting],
  );

  if (authLoading) {
    return (
      <section className="route-card">
        {!compact ? (
          <div
            className="route-inline"
            style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
          >
            <div className="route-stack" style={{ gap: 6 }}>
              <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
              <p className="route-copy" style={{ margin: 0 }}>Loading response style controls.</p>
            </div>
          </div>
        ) : null}
        <div className="route-stack" style={{ marginTop: compact ? 0 : 16 }}>
          <p className="route-empty">Loading account state...</p>
        </div>
      </section>
    );
  }

  if (!isAuthenticated || !user) {
    return (
      <section className="route-card">
        {!compact ? (
          <div
            className="route-inline"
            style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
          >
            <div className="route-stack" style={{ gap: 6 }}>
              <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
              <p className="route-copy" style={{ margin: 0 }}>
                Sign in to save response style and workspace instructions.
              </p>
            </div>
          </div>
        ) : null}
        <div className="route-stack" style={{ marginTop: compact ? 0 : 16 }}>
          {compact ? (
            <p className="route-empty">Sign in to save response style and workspace instructions.</p>
          ) : null}
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <Link className="route-btn route-btn--primary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50" href="/login?next=/workspace">
              Log in
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50" href="/signup">
              Create account
            </Link>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="route-card">
      {!compact || saveState !== "idle" ? (
        <div
          className="route-inline"
          style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
        >
          {!compact ? (
            <div className="route-stack" style={{ gap: 6 }}>
              <h3 className="route-card-title" style={{ marginBottom: 0 }}>Personalization</h3>
              <p className="route-copy" style={{ margin: 0 }}>Response style and durable workspace instructions.</p>
            </div>
          ) : (
            <span aria-hidden="true" />
          )}
          {saveState === "idle" ? null : (
            <span className={`settings-save-indicator settings-save-indicator--${saveState}`} role="status" aria-live="polite">
              {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Save failed"}
            </span>
          )}
        </div>
      ) : null}
      <div className="route-stack" style={{ marginTop: compact ? 0 : 16 }}>
        {profileError ? <p className="route-error" role="alert">{profileError.message}</p> : null}
        {saveError ? <p className="route-error" role="alert">{saveError}</p> : null}
        {profileLoading || !profile ? (
          <p aria-live="polite" className="route-empty" role="status">Loading personalization controls...</p>
        ) : (
          <div className="route-stack">
            <div className="route-grid-2">
              <label className="route-field">
                <span className="route-label">Response style</span>
                <select
                  aria-label="Response style"
                  className="route-select"
                  onChange={(event) => void handleProfileUpdate("communication", "response_length", event.target.value)}
                  value={profile.communication?.response_length || "balanced"}
                >
                  <option value="concise">Concise</option>
                  <option value="balanced">Balanced</option>
                  <option value="verbose">Detailed</option>
                </select>
                <span className="route-copy" style={{ margin: 0 }}>
                  Controls how Forge is instructed to answer. This is not memory.
                </span>
              </label>
            </div>

            <div className="route-stack" style={{ gap: 10 }}>
              <label className="views-toggle">
                <input
                  className="accent-[var(--primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                  checked={autoScrollEnabled}
                  onChange={(event) => setAutoScrollEnabled(event.target.checked)}
                  type="checkbox"
                />
                <span>Auto-scroll to bottom on new messages</span>
              </label>
              <label className="views-toggle">
                <input
                  className="accent-[var(--primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                  checked={showFollowUpPrompt}
                  onChange={(event) => updateFollowUpPrompt(event.target.checked)}
                  type="checkbox"
                />
                <span>Show follow-up prompt on every response</span>
              </label>
              <label className="views-toggle">
                <input
                  className="accent-[var(--primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                  checked={showTokenUsage}
                  onChange={(event) => updateTokenUsage(event.target.checked)}
                  type="checkbox"
                />
                <span>Show input and output tokens</span>
              </label>
            </div>

            <div className="route-stack" style={{ gap: 10 }}>
              <label className="route-field">
                <span className="route-label">Workspace instructions</span>
                <textarea
                  aria-label="Workspace instructions"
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
                  className="route-btn route-btn--primary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
