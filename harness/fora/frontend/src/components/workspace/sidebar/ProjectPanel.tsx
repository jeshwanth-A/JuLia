"use client";

import Link from "next/link";
import { useCallback, useRef, useState } from "react";
import { useWorkspaceState } from "../WorkspaceStateContext";
import { useProjectProfile } from "@/hooks/useProjectProfile";
import { type ProjectProfile } from "@/lib/api";
import { ErrorBoundary } from "@/components/ErrorBoundary";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 24 }}>
      <h4 style={{ fontSize: 13, fontWeight: 600, color: "var(--app-text-muted)", marginBottom: 12, textTransform: "uppercase", letterSpacing: "0.05em" }}>
        {title}
      </h4>
      {children}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, marginBottom: 12 }}>
      <label style={{ fontSize: 13, fontWeight: 500, color: "var(--app-text)" }}>{label}</label>
      {children}
    </div>
  );
}

function CheckboxField({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12, cursor: "pointer" }}>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="route-checkbox" />
      <span style={{ fontSize: 13, color: "var(--app-text)" }}>{label}</span>
    </label>
  );
}

export function ProjectPanel() {
  const { state } = useWorkspaceState();
  const { currentProjectId } = state;
  const { profile, mergedPolicy, loading, error, updateProfile } = useProjectProfile(currentProjectId);

  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleUpdate = useCallback(
    async (changes: Partial<ProjectProfile>) => {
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
    <K extends keyof ProjectProfile>(section: K, field: string, value: unknown) => {
      if (!profile) return;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const currentSection = (profile[section] || {}) as any;
      void handleUpdate({
        [section]: { ...currentSection, [field]: value },
      } as Partial<ProjectProfile>);
    },
    [profile, handleUpdate]
  );

  if (!currentProjectId) {
    return (
      <div className="sidebar-panel">
        <div className="sidebar-panel-header">
          <h3 className="sidebar-panel-title">Project Preferences</h3>
        </div>
        <div className="sidebar-list" style={{ padding: 16 }}>
          <div className="sidebar-empty">No active project selected.</div>
          <p className="route-empty" style={{ marginTop: 8 }}>
            Start a new project or pick an existing one before adjusting project-level defaults.
          </p>
          <div className="route-inline" style={{ marginTop: 14 }}>
            <Link className="route-btn route-btn--primary route-btn--small" href="/workspace?panel=projects&new=1">
              Create Project
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/workspace?panel=projects">
              Browse Projects
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="sidebar-panel">
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Project Preferences</h3>
        <div className="route-inline" style={{ gap: 8 }}>
          <Link className="route-btn route-btn--secondary route-btn--small" href="/workspace?panel=projects">
            Switch Project
          </Link>
          <span style={{ fontSize: 12, color: saveState === "error" ? "var(--app-error)" : "var(--app-text-muted)" }}>
            {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : saveState === "error" ? "Error" : ""}
          </span>
        </div>
      </div>

      <div className="sidebar-list" style={{ padding: 16 }}>
        {loading && !profile ? (
          <div className="sidebar-empty">Loading project preferences...</div>
        ) : error ? (
          <div className="sidebar-empty sidebar-empty--error">{error.message}</div>
        ) : profile ? (
          <ErrorBoundary fallbackDescription="Project panel crashed.">
            <Section title="Conventions">
              <Field label="Directory Layout">
                <input
                  type="text"
                  className="route-input"
                  style={{ width: "100%", fontSize: 13, padding: "6px 8px" }}
                  placeholder="e.g. src/components, src/lib..."
                  value={profile.project_conventions?.directory_layout || ""}
                  onChange={(e) => handleNestedUpdate("project_conventions", "directory_layout", e.target.value)}
                />
              </Field>
              <Field label="File Naming">
                <input
                  type="text"
                  className="route-input"
                  style={{ width: "100%", fontSize: 13, padding: "6px 8px" }}
                  placeholder="e.g. kebab-case for scripts"
                  value={profile.project_conventions?.file_naming || ""}
                  onChange={(e) => handleNestedUpdate("project_conventions", "file_naming", e.target.value)}
                />
              </Field>
            </Section>

            <Section title="Verification Flow">
              <Field label="Primary Method">
                <select
                  className="route-select"
                  style={{ width: "100%", fontSize: 13, padding: "6px 8px" }}
                  value={profile.verification_flow?.primary_method || "local"}
                  onChange={(e) => handleNestedUpdate("verification_flow", "primary_method", e.target.value)}
                >
                  <option value="none">None</option>
                  <option value="local">Local</option>
                  <option value="ci">CI / Remote</option>
                  <option value="manual">Manual QA</option>
                </select>
              </Field>
              <Field label="Local Test Command">
                <input
                  type="text"
                  className="route-input"
                  style={{ width: "100%", fontSize: 13, padding: "6px 8px", fontFamily: "var(--font-mono)" }}
                  placeholder="npm test"
                  value={profile.verification_flow?.local_test_command || ""}
                  onChange={(e) => handleNestedUpdate("verification_flow", "local_test_command", e.target.value)}
                />
              </Field>
              <CheckboxField
                label="Require green tests before merge"
                checked={profile.verification_flow?.require_green_before_merge ?? false}
                onChange={(checked) => handleNestedUpdate("verification_flow", "require_green_before_merge", checked)}
              />
            </Section>

            <Section title="Planning Style">
              <Field label="Mode">
                <select
                  className="route-select"
                  style={{ width: "100%", fontSize: 13, padding: "6px 8px" }}
                  value={profile.planning_style?.mode || "auto"}
                  onChange={(e) => handleNestedUpdate("planning_style", "mode", e.target.value)}
                >
                  <option value="auto">Auto (Depends on task length)</option>
                  <option value="always">Always create plan</option>
                  <option value="never">Never create plan</option>
                </select>
              </Field>
            </Section>

            {mergedPolicy && (
              <Section title="Active Merged Policy">
                <div style={{ background: "var(--app-bg-inset)", padding: 12, borderRadius: 0, fontSize: 12, color: "var(--app-text)", fontFamily: "var(--font-mono)", whiteSpace: "pre-wrap", overflowX: "auto" }}>
                  <div style={{ marginBottom: 4 }}><strong>Autonomy:</strong> {mergedPolicy.collaboration_policy.ask_before_irreversible ? "Ask First" : "Agentic"}</div>
                  <div style={{ marginBottom: 4 }}><strong>Explanations:</strong> {mergedPolicy.collaboration_policy.inline_explanation_depth}</div>
                  <div style={{ marginBottom: 4 }}><strong>Tone:</strong> {mergedPolicy.collaboration_policy.tone}</div>
                  <div style={{ marginTop: 8, color: "var(--app-text-muted)" }}>
                    <small>Merged from: {Object.keys(mergedPolicy.merge_provenance).length > 0 ? "User + Project" : "Defaults"}</small>
                  </div>
                </div>
              </Section>
            )}
          </ErrorBoundary>
        ) : null}
      </div>
    </div>
  );
}
