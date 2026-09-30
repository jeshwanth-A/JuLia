"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useTheme } from "@/hooks/useTheme";
import {
  getSettings,
  updateSettings,
  type SettingsPayload,
} from "@/lib/api";
import {
  CORE_THEME_OPTIONS,
  FONT_FAMILY_OPTIONS,
  FONT_SIZE_MAX,
  FONT_SIZE_MIN,
  WORKSPACE_APPEARANCE_DEFAULTS as USER_PREFERENCE_DEFAULTS,
  applyWorkspaceAppearance,
  cacheWorkspaceAppearance,
  extractWorkspaceAppearance,
  loadCachedWorkspaceAppearance,
  normalizeAccentColor,
  normalizeFontFamily,
  normalizeFontSize,
} from "@/lib/workspaceAppearance";
import { toast } from "@/lib/toast";
import { buildPathPatch, getErrorMessage } from "@/lib/utils";

import {
  DEFAULT_SIDEBAR_WIDTH,
  DEFAULT_SPLIT_RATIO,
  MAX_SIDEBAR_WIDTH,
  MIN_SIDEBAR_WIDTH,
  SAVED_WORKSPACE_VIEW_STORAGE_KEY,
  type ResourceSubTab,
  type SavedWorkspaceView,
  type SidebarTab,
} from "./WorkspaceStateContext";
import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "./WorkspaceEventContexts";
import { WorkspaceThemeControl } from "./WorkspaceThemeControl";
import { useWorkspaceState } from "./WorkspaceStateContext";

type SaveState = "idle" | "saving" | "saved" | "error";

const SETTINGS_SAVE_DEBOUNCE_MS = 500;

const RESOURCE_TAB_OPTIONS: Array<{ value: ResourceSubTab; label: string }> = [
  { value: "files", label: "Files" },
  { value: "programs", label: "Run" },
  { value: "models", label: "Models" },
  { value: "tools", label: "Tools" },
  { value: "agent", label: "Agent" },
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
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

function readLoopBoolean(settings: unknown, path: string, defaultValue: boolean): boolean {
  const value = getPathValue(settings, path);
  return typeof value === "boolean" ? value : defaultValue;
}

function normalizeSidebarWidth(value: number): number {
  return Math.max(MIN_SIDEBAR_WIDTH, Math.min(MAX_SIDEBAR_WIDTH, Math.round(value)));
}

function normalizeLayoutResourceSubTab(value: ResourceSubTab, currentProjectId: string | null): ResourceSubTab {
  if (value === "views") {
    return currentProjectId ? "files" : "models";
  }
  if (value === "project-hub") {
    return "models";
  }
  return value;
}

function normalizeLayoutSidebarTab(value: unknown): SidebarTab {
  return value === "projects" ? "projects" : "sessions";
}

function formatSavedAt(value: string | null | undefined): string {
  if (!value) {
    return "No saved view";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(parsed);
}

function readSavedWorkspaceView(): SavedWorkspaceView | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(SAVED_WORKSPACE_VIEW_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as SavedWorkspaceView;
    if (!parsed || parsed.version !== 1 || !parsed.layout || !parsed.appearance) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function publishSettingsChanged(settings: SettingsPayload): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<SettingsChangedDetail>(SETTINGS_CHANGED_EVENT, {
      detail: { settings },
    }),
  );
}

function SaveIndicator({ state }: { state: SaveState }) {
  if (state === "idle") {
    return null;
  }
  return (
    <span className={`settings-save-indicator settings-save-indicator--${state}`} role="status" aria-live="polite">
      {state === "saving" ? "Saving..." : state === "saved" ? "Saved" : "Save failed"}
    </span>
  );
}

function MetricCard({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div
      className="app-border"
      style={{
        padding: "1rem",
        borderRadius: 8,
        background: "var(--app-bg-inset)",
        minWidth: 0,
      }}
    >
      <div style={{ fontSize: "0.8rem", color: "var(--app-text-dim)", marginBottom: "0.35rem" }}>{label}</div>
      <div style={{ fontSize: "1.15rem", fontWeight: 700, color: "var(--app-text)" }}>{value}</div>
      {note ? <div style={{ fontSize: "0.78rem", color: "var(--app-text-dim)", marginTop: "0.35rem" }}>{note}</div> : null}
    </div>
  );
}

interface ViewsTabProps {
  showView?: boolean;
  showAppearance?: boolean;
  showViewActions?: boolean;
  showLayout?: boolean;
  viewTitle?: string;
}

export function ViewsTab({
  showView = true,
  showAppearance = true,
  showViewActions = false,
  showLayout = false,
  viewTitle = "View",
}: ViewsTabProps = {}) {
  const initialSettings = loadCachedWorkspaceAppearance<SettingsPayload>();
  const { preference, setPreference } = useTheme();
  const {
    state: {
      splitRatio,
      chatOpen,
      contextOpen,
      sidebarOpen,
      sidebarTab,
      currentProjectId,
      resourceSubTab,
      sidebarWidth,
      autoScrollEnabled,
    },
    setSplitRatio,
    setChatOpen,
    setContextOpen,
    setSidebarOpen,
    setSidebarTab,
    setResourceSubTab,
    setSidebarWidth,
    setAutoScrollEnabled,
  } = useWorkspaceState();

  const [settings, setSettings] = useState<SettingsPayload | null>(initialSettings);
  const [settingsLoading, setSettingsLoading] = useState(initialSettings === null);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [settingsSaveState, setSettingsSaveState] = useState<SaveState>("idle");
  const [savedView, setSavedView] = useState<SavedWorkspaceView | null>(null);

  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const saveStateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingPatchRef = useRef<Record<string, unknown>>({});
  const lastSyncedSettingsRef = useRef<SettingsPayload | null>(initialSettings);

  useEffect(() => {
    setSavedView(readSavedWorkspaceView());
  }, []);

  useEffect(() => {
    if (!settings) {
      return;
    }
    applyWorkspaceAppearance(settings);
    cacheWorkspaceAppearance(settings);
  }, [settings]);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    const showLoadingState = lastSyncedSettingsRef.current === null;

    const handleSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (!detail?.settings || !mounted || controller.signal.aborted) {
        return;
      }
      setSettings(detail.settings as SettingsPayload);
      lastSyncedSettingsRef.current = detail.settings as SettingsPayload;
      setSettingsLoading(false);
      setSettingsError(null);
    };

    window.addEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);

    if (showLoadingState) {
      setSettingsLoading(true);
      setSettingsError(null);
    }

    void getSettings(controller.signal)
      .then((settingsPayload) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setSettings(settingsPayload);
        lastSyncedSettingsRef.current = settingsPayload;
      })
      .catch((cause) => {
        if (!mounted || controller.signal.aborted || lastSyncedSettingsRef.current) {
          return;
        }
        setSettingsError(getErrorMessage(cause, "Failed to load workspace appearance."));
      })
      .finally(() => {
        if (mounted && !controller.signal.aborted) {
          setSettingsLoading(false);
        }
      });

    return () => {
      mounted = false;
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    };
  }, []);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
      if (saveStateTimerRef.current) {
        clearTimeout(saveStateTimerRef.current);
      }
    },
    [],
  );

  const clearPendingSave = useCallback(() => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    pendingPatchRef.current = {};
  }, []);

  const markSaved = useCallback(() => {
    setSettingsSaveState("saved");
    if (saveStateTimerRef.current) {
      clearTimeout(saveStateTimerRef.current);
    }
    saveStateTimerRef.current = setTimeout(() => {
      saveStateTimerRef.current = null;
      setSettingsSaveState("idle");
    }, 1600);
  }, []);

  const flushPendingSave = useCallback(async () => {
    const patch = pendingPatchRef.current;
    if (!Object.keys(patch).length) {
      return;
    }
    pendingPatchRef.current = {};
    const previousSettings = lastSyncedSettingsRef.current;
    try {
      const updated = await updateSettings(patch);
      setSettings(updated);
      lastSyncedSettingsRef.current = updated;
      publishSettingsChanged(updated);
      markSaved();
    } catch (cause) {
      if (previousSettings) {
        setSettings(previousSettings);
      }
      setSettingsError(getErrorMessage(cause, "Unexpected settings error."));
      setSettingsSaveState("error");
    }
  }, [markSaved]);

  const queuePathPatch = useCallback(
    (path: string, value: unknown) => {
      const patch = buildPathPatch(path, value);
      if (!Object.keys(patch).length) {
        return;
      }

      setSettings((current) => mergePatch(current, patch));
      setSettingsError(null);
      setSettingsSaveState("saving");
      pendingPatchRef.current = mergePatch(pendingPatchRef.current, patch);

      if (saveStateTimerRef.current) {
        clearTimeout(saveStateTimerRef.current);
        saveStateTimerRef.current = null;
      }
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
      saveTimerRef.current = setTimeout(() => {
        saveTimerRef.current = null;
        void flushPendingSave();
      }, SETTINGS_SAVE_DEBOUNCE_MS);
    },
    [flushPendingSave],
  );

  const persistAppearancePatch = useCallback(
    async (patch: Record<string, unknown>) => {
      clearPendingSave();
      setSettingsSaveState("saving");
      setSettingsError(null);
      setSettings((current) => mergePatch(current, patch));
      try {
        const updated = await updateSettings(patch);
        setSettings(updated);
        lastSyncedSettingsRef.current = updated;
        publishSettingsChanged(updated);
        markSaved();
        return updated;
      } catch (cause) {
        setSettingsError(getErrorMessage(cause, "Unexpected settings error."));
        setSettingsSaveState("error");
        throw cause;
      }
    },
    [clearPendingSave, markSaved],
  );

  const appearance = extractWorkspaceAppearance(settings);
  const theme = appearance.coreTheme;
  const fontFamily = appearance.fontFamily;
  const fontFamilyContent = appearance.fontFamilyContent;
  const fontFamilyCode = appearance.fontFamilyCode;
  const fontSize = appearance.fontSize;
  const queryFontSize = appearance.queryFontSize;
  const responseFontSize = appearance.responseFontSize;
  const accentColor = appearance.accentColor;
  const showThinking = readLoopBoolean(settings, "plugin.loop.show_thinking", false);
  const showToolDetails = readLoopBoolean(settings, "plugin.loop.show_tool_details", false);
  const showGovernedProgress = readLoopBoolean(settings, "plugin.loop.show_governed_progress", false);
  const showFollowUpPrompt = readLoopBoolean(settings, "plugin.loop.show_followup_prompt", true);
  const showTokenUsage = readLoopBoolean(settings, "plugin.loop.show_token_usage", true);
  const controlPolicy = String(
    getPathValue(settings, "plugin.loop.control_policy") ??
      getPathValue(settings, "plugin.loop.query_mode") ??
      "forge_chooses",
  ).trim().toLowerCase() === "i_choose"
    ? "i_choose"
    : "forge_chooses";
  const thinkingDisplay = String(getPathValue(settings, "plugin.loop.thinking_display") ?? "collapsible").trim().toLowerCase();

  const applyLayoutSnapshot = useCallback(
    (layout: SavedWorkspaceView["layout"]) => {
      setSplitRatio(layout.split_ratio > 0 && layout.split_ratio < 1 ? layout.split_ratio : DEFAULT_SPLIT_RATIO);
      setSidebarOpen(layout.sidebar_open);
      setChatOpen(layout.chat_open);
      setContextOpen(layout.context_open);
      setSidebarTab(normalizeLayoutSidebarTab(layout.sidebar_tab));
      setResourceSubTab(normalizeLayoutResourceSubTab(layout.resource_sub_tab, currentProjectId));
      setSidebarWidth(normalizeSidebarWidth(layout.sidebar_width));
    },
    [currentProjectId, setChatOpen, setContextOpen, setResourceSubTab, setSidebarOpen, setSidebarTab, setSidebarWidth, setSplitRatio],
  );

  const saveCurrentView = useCallback(() => {
    const snapshot: SavedWorkspaceView = {
      version: 1,
      saved_at: new Date().toISOString(),
      theme_preference: preference,
      appearance: {
        core_theme: theme,
        font_family: fontFamily,
        font_family_content: fontFamilyContent,
        font_family_code: fontFamilyCode,
        font_size: Number.isFinite(fontSize) ? fontSize : USER_PREFERENCE_DEFAULTS.fontSize,
        font_size_query: Number.isFinite(queryFontSize) ? queryFontSize : USER_PREFERENCE_DEFAULTS.queryFontSize,
        font_size_response: Number.isFinite(responseFontSize) ? responseFontSize : USER_PREFERENCE_DEFAULTS.responseFontSize,
        accent_color: accentColor,
      },
      layout: {
        split_ratio: splitRatio,
        sidebar_open: sidebarOpen,
        chat_open: chatOpen,
        context_open: contextOpen,
        sidebar_tab: sidebarTab,
        resource_sub_tab: normalizeLayoutResourceSubTab(resourceSubTab, currentProjectId),
        sidebar_width: normalizeSidebarWidth(sidebarWidth),
      },
    };

    if (typeof window !== "undefined") {
      window.localStorage.setItem(SAVED_WORKSPACE_VIEW_STORAGE_KEY, JSON.stringify(snapshot));
    }
    setSavedView(snapshot);
    toast.success("Current view saved.");
  }, [accentColor, chatOpen, contextOpen, currentProjectId, fontFamily, fontFamilyCode, fontFamilyContent, fontSize, preference, queryFontSize, resourceSubTab, responseFontSize, sidebarOpen, sidebarTab, sidebarWidth, splitRatio, theme]);

  const applySavedView = useCallback(async () => {
    const snapshot = savedView ?? readSavedWorkspaceView();
    if (!snapshot) {
      toast.error("No saved view available.");
      return;
    }

    setPreference(snapshot.theme_preference);
    try {
      await persistAppearancePatch({
        core: {
          theme: snapshot.appearance.core_theme,
          font_family: snapshot.appearance.font_family,
          font_family_content: snapshot.appearance.font_family_content ?? USER_PREFERENCE_DEFAULTS.fontFamilyContent,
          font_family_code: snapshot.appearance.font_family_code ?? USER_PREFERENCE_DEFAULTS.fontFamilyCode,
          font_size: snapshot.appearance.font_size,
          font_size_query: snapshot.appearance.font_size_query ?? snapshot.appearance.font_size,
          font_size_response: snapshot.appearance.font_size_response ?? snapshot.appearance.font_size,
          accent_color: snapshot.appearance.accent_color,
        },
      });
      applyLayoutSnapshot(snapshot.layout);
      toast.success("Saved view applied.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to apply saved view."));
    }
  }, [applyLayoutSnapshot, persistAppearancePatch, savedView, setPreference]);

  const resetView = useCallback(async () => {
    setPreference("dark");

    try {
      await persistAppearancePatch({
        core: {
          theme: USER_PREFERENCE_DEFAULTS.theme,
          font_family: USER_PREFERENCE_DEFAULTS.fontFamily,
          font_family_content: USER_PREFERENCE_DEFAULTS.fontFamilyContent,
          font_family_code: USER_PREFERENCE_DEFAULTS.fontFamilyCode,
          font_size: USER_PREFERENCE_DEFAULTS.fontSize,
          font_size_query: USER_PREFERENCE_DEFAULTS.queryFontSize,
          font_size_response: USER_PREFERENCE_DEFAULTS.responseFontSize,
          accent_color: USER_PREFERENCE_DEFAULTS.accentColor,
        },
      });
      setSidebarOpen(true);
      setChatOpen(true);
      setContextOpen(true);
      setSidebarTab("projects");
      setResourceSubTab("files");
      setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
      setSplitRatio(DEFAULT_SPLIT_RATIO);
      toast.success("View reset.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to reset view."));
    }
  }, [persistAppearancePatch, setChatOpen, setContextOpen, setPreference, setResourceSubTab, setSidebarOpen, setSidebarTab, setSidebarWidth, setSplitRatio]);

  return (
    <div className="route-stack">
      {/* ── 1. Chat View ── */}
      {showView ? (
      <>
      <section className="route-card">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div className="route-stack" style={{ gap: 6 }}>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>{viewTitle}</h3>
            <p className="route-copy" style={{ margin: 0 }}>Live chat display controls that update the transcript and composer immediately.</p>
          </div>
          <SaveIndicator state={settingsSaveState} />
        </div>
        <div className="route-stack" style={{ marginTop: 16 }}>
          {settingsError ? <p className="route-error">{settingsError}</p> : null}
          <div className="route-grid-2">
            <label className="route-field">
              <span className="route-label">Decision policy</span>
              <select
                className="route-select"
                onChange={(event) => queuePathPatch("plugin.loop.control_policy", event.target.value)}
                value={controlPolicy}
              >
                <option value="forge_chooses">Forge Chooses</option>
                <option value="i_choose">I Choose</option>
              </select>
            </label>
            <label className="route-field">
              <span className="route-label">Thinking display</span>
              <select
                className="route-select"
                onChange={(event) => queuePathPatch("plugin.loop.thinking_display", event.target.value)}
                value={thinkingDisplay === "expanded" || thinkingDisplay === "hidden" ? thinkingDisplay : "collapsible"}
              >
                <option value="collapsible">Collapsible</option>
                <option value="expanded">Expanded</option>
                <option value="hidden">Hidden</option>
              </select>
            </label>
          </div>
          <div className="route-stack" style={{ gap: 10, marginTop: 10 }}>
            <label className="views-toggle">
              <input
                checked={autoScrollEnabled}
                onChange={(event) => setAutoScrollEnabled(event.target.checked)}
                type="checkbox"
              />
              <span>Auto-scroll to bottom on new messages</span>
            </label>
            <label className="views-toggle">
              <input
                checked={showThinking}
                onChange={(event) => queuePathPatch("plugin.loop.show_thinking", event.target.checked)}
                type="checkbox"
              />
              <span>Show thinking in transcript</span>
            </label>
            <label className="views-toggle">
              <input
                checked={showToolDetails}
                onChange={(event) => queuePathPatch("plugin.loop.show_tool_details", event.target.checked)}
                type="checkbox"
              />
              <span>Show tool output cards</span>
            </label>
            <label className="views-toggle">
              <input
                checked={showGovernedProgress}
                onChange={(event) => queuePathPatch("plugin.loop.show_governed_progress", event.target.checked)}
                type="checkbox"
              />
              <span>Show governed progress in transcript</span>
            </label>
            <label className="views-toggle">
              <input
                checked={showFollowUpPrompt}
                onChange={(event) => queuePathPatch("plugin.loop.show_followup_prompt", event.target.checked)}
                type="checkbox"
              />
              <span>Show follow-up prompt on every response</span>
            </label>
            <label className="views-toggle">
              <input
                checked={showTokenUsage}
                onChange={(event) => queuePathPatch("plugin.loop.show_token_usage", event.target.checked)}
                type="checkbox"
              />
              <span>Show input and output tokens</span>
            </label>
          </div>
        </div>
      </section>

      {showViewActions ? (
      <section className="route-card">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div className="route-stack" style={{ gap: 6 }}>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>View Actions</h3>
            <p className="route-copy" style={{ margin: 0 }}>Save one reusable workspace snapshot, apply it later, or restore defaults.</p>
          </div>
          
        </div>
        <div className="route-stack" style={{ marginTop: 16 }}>
          <div className="route-stack">
            <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
              <button className="route-btn route-btn--primary route-btn--small" onClick={saveCurrentView} type="button">
                Save this view
              </button>
              <button className="route-btn route-btn--secondary route-btn--small" disabled={!savedView} onClick={() => void applySavedView()} type="button">
                Apply saved view
              </button>
              <button className="route-btn route-btn--secondary route-btn--small" onClick={() => void resetView()} type="button">
                Reset view
              </button>
            </div>
            <label className="route-field">
              <span className="route-label">Saved view</span>
              <select className="route-select" disabled={!savedView} onChange={() => {}} value={savedView ? "saved" : ""}>
                {savedView ? (
                  <option value="saved">{`Saved ${formatSavedAt(savedView.saved_at)}`}</option>
                ) : (
                  <option value="">No saved view</option>
                )}
              </select>
            </label>
            <p className="route-empty" style={{ margin: 0 }}>
              Local to this browser. One reusable saved view is supported right now.
            </p>
          </div>
        </div>
      </section>
      ) : null}
      </>
      ) : null}

      {/* ── 3. Appearance ── */}
      {showAppearance ? (
      <section className="route-card">
        <div className="route-inline" style={{ justifyContent: "flex-end", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <SaveIndicator state={settingsSaveState} />
        </div>
        <div className="route-stack" style={{ marginTop: 0 }}>
          {settingsError ? <p className="route-error">{settingsError}</p> : null}
          <div className="route-stack">
            {settingsLoading ? (
              <p className="route-empty">Loading workspace appearance...</p>
            ) : (
              <div className="route-grid-3">
                <label className="route-field">
                  <span className="route-label">UI font</span>
                  <select className="route-select" onChange={(event) => queuePathPatch("core.font_family", normalizeFontFamily(event.target.value, USER_PREFERENCE_DEFAULTS.fontFamily))} value={fontFamily}>
                    {FONT_FAMILY_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="route-field">
                  <span className="route-label">Content font</span>
                  <select className="route-select" onChange={(event) => queuePathPatch("core.font_family_content", normalizeFontFamily(event.target.value, USER_PREFERENCE_DEFAULTS.fontFamilyContent))} value={fontFamilyContent}>
                    {FONT_FAMILY_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="route-field">
                  <span className="route-label">Code font</span>
                  <select className="route-select" onChange={(event) => queuePathPatch("core.font_family_code", normalizeFontFamily(event.target.value, USER_PREFERENCE_DEFAULTS.fontFamilyCode))} value={fontFamilyCode}>
                    {FONT_FAMILY_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="route-field">
                  <span className="route-label">UI size</span>
                  <input className="route-input tabular-nums" max={FONT_SIZE_MAX} min={FONT_SIZE_MIN} onChange={(event) => queuePathPatch("core.font_size", normalizeFontSize(event.target.value || USER_PREFERENCE_DEFAULTS.fontSize, USER_PREFERENCE_DEFAULTS.fontSize))} type="number" value={String(fontSize)} />
                </label>
                <label className="route-field">
                  <span className="route-label">Query bar</span>
                  <input className="route-input tabular-nums" max={FONT_SIZE_MAX} min={FONT_SIZE_MIN} onChange={(event) => queuePathPatch("core.font_size_query", normalizeFontSize(event.target.value || USER_PREFERENCE_DEFAULTS.queryFontSize, USER_PREFERENCE_DEFAULTS.queryFontSize))} type="number" value={String(queryFontSize)} />
                </label>
                <label className="route-field">
                  <span className="route-label">Response</span>
                  <input className="route-input tabular-nums" max={FONT_SIZE_MAX} min={FONT_SIZE_MIN} onChange={(event) => queuePathPatch("core.font_size_response", normalizeFontSize(event.target.value || USER_PREFERENCE_DEFAULTS.responseFontSize, USER_PREFERENCE_DEFAULTS.responseFontSize))} type="number" value={String(responseFontSize)} />
                </label>
                <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                  <span className="route-label">Accent color</span>
                  <input className="route-input" onChange={(event) => queuePathPatch("core.accent_color", normalizeAccentColor(event.target.value))} type="color" value={accentColor} />
                </label>
                <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                  <span className="route-label">Interface mode</span>
                  <WorkspaceThemeControl />
                </div>
                <div className="route-field" style={{ gridColumn: "1 / -1" }}>
                  <span className="route-label">Core theme</span>
                  <div className="views-theme-grid" role="group" aria-label="Core theme">
                    {CORE_THEME_OPTIONS.map((option) => {
                      const active = theme === option.value;
                      return (
                        <button
                          key={option.value}
                          aria-pressed={active}
                          className={`views-theme-card${active ? " views-theme-card--active" : ""}`}
                          onClick={() => queuePathPatch("core.theme", option.value)}
                          style={{
                            ["--views-theme-swatch-1" as string]: option.swatches[0],
                            ["--views-theme-swatch-2" as string]: option.swatches[1],
                            ["--views-theme-swatch-3" as string]: option.swatches[2],
                          }}
                          type="button"
                        >
                          <span className="views-theme-card__head">
                            <span className="views-theme-card__title">{option.label}</span>
                            <span className="views-theme-card__status">{active ? "Active" : "Preview"}</span>
                          </span>
                          <span className="views-theme-card__description">{option.description}</span>
                          <span className="views-theme-card__swatches" aria-hidden="true">
                            {option.swatches.map((swatch) => (
                              <span
                                key={`${option.value}-${swatch}`}
                                className="views-theme-card__swatch"
                                style={{ background: swatch }}
                              />
                            ))}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </section>
      ) : null}

      {showLayout ? (
      <section className="route-card">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
          <div className="route-stack" style={{ gap: 6 }}>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>Layout</h3>
            <p className="route-copy" style={{ margin: 0 }}>Persisted panel layout for this browser session and future workspace loads.</p>
          </div>
          
        </div>
        <div className="route-stack" style={{ marginTop: 16 }}>
          <div className="route-stack">
            <div className="route-grid-2">
              <label className="route-field">
                <span className="route-label">Default right tab</span>
                <select className="route-select" onChange={(event) => setResourceSubTab(event.target.value as ResourceSubTab)} value={resourceSubTab}>
                  {RESOURCE_TAB_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
              <div className="route-field">
                <span className="route-label">Panel visibility</span>
                <div className="views-toggle-grid">
                  <label className="views-toggle">
                    <input checked={sidebarOpen} onChange={(event) => setSidebarOpen(event.target.checked)} type="checkbox" />
                    <span>Sidebar</span>
                  </label>
                  <label className="views-toggle">
                    <input checked={chatOpen} onChange={(event) => setChatOpen(event.target.checked)} type="checkbox" />
                    <span>Chat</span>
                  </label>
                  <label className="views-toggle">
                    <input checked={contextOpen} onChange={(event) => setContextOpen(event.target.checked)} type="checkbox" />
                    <span>Right rail</span>
                  </label>
                </div>
              </div>
            </div>

            <div className="route-grid-2">
              <MetricCard label="Sidebar width" note="Resettable right from this panel." value={`${sidebarWidth}px`} />
              <MetricCard label="Split ratio" note="Right rail share of the main workspace width." value={`${Math.round(splitRatio * 100)}%`} />
            </div>

            <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
              <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setSidebarWidth(DEFAULT_SIDEBAR_WIDTH)} type="button">
                Reset sidebar width
              </button>
              <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setSplitRatio(DEFAULT_SPLIT_RATIO)} type="button">
                Reset split
              </button>
            </div>
          </div>
        </div>
      </section>
      ) : null}

    </div>
  );
}
