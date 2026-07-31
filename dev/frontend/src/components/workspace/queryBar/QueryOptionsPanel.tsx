"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { SettingsTab } from "@/components/workspace/SettingsTab";
import { ViewsTab } from "@/components/workspace/ViewsTab";
import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "@/components/workspace/WorkspaceEventContexts";
import { getAtPath, publishSettingsChanged } from "@/components/workspace/settings/settingsUtils";
import {
  DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  shortcutFromKeyboardEvent,
  type QueryKeyboardShortcutAction,
  type QueryKeyboardShortcuts,
} from "@/components/workspace/queryBar/queryKeyboardShortcuts";
import { getSettings, updateSettings } from "@/lib/api";
import {
  getResponseSurfaceMode,
  RESPONSE_SURFACE_MODE_CHANGED_EVENT,
  setResponseSurfaceMode,
  type ResponseSurfaceMode,
} from "@/lib/responseSurfaceMode";
import { formatModelLabelWithToolCapability } from "@/lib/juliaRuntime";

interface QueryOptionsPanelProps {
  inputId: string;
  controlPolicy?: string;
  controlPolicyOptions?: Array<{ label: string; value: string; description?: string }>;
  continuationMode?: string;
  continuationModeOptions?: Array<{ label: string; value: string; description?: string }>;
  taskationModeOptions?: Array<{ label: string; value: string; description?: string; disabled?: boolean }>;
  accessScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  memoryScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  capabilitySelectionOptions?: Array<{ label: string; value: string; description?: string }>;
  accessScope?: string;
  memoryScope?: string;
  capabilitySelection?: string[];
  taskationMode?: string;
  modelOptions?: string[];
  modelAvailability?: {
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  };
  keyboardShortcuts?: QueryKeyboardShortcuts;
  onChangeControlPolicy?: (mode: string) => void;
  onChangeContinuationMode?: (mode: string) => void;
  onChangeTaskationMode?: (mode: string) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  onChangeCapabilitySelection?: (selection: string[]) => void;
  onChangeModelAvailability?: (next: {
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  }) => void;
  onChangeKeyboardShortcut?: (action: QueryKeyboardShortcutAction, shortcut: string) => void;
  onResetKeyboardShortcuts?: () => void;
}

/** Same display label as the query-bar Model selector. */
function modelDisplayLabel(token: string): string {
  return formatModelLabelWithToolCapability(token);
}

type OptionsSection =
  | "toggles"
  | "permissions"
  | "modelAvailability"
  | "personalisation"
  | "appearance"
  | "keyboardShortcuts";

const DEFAULT_STYLE_OPTIONS = [
  { label: "Forge Chooses", value: "forge_chooses", description: "Forge proceeds through safe next actions under the selected capabilities." },
  { label: "I Choose", value: "i_choose", description: "Forge surfaces meaningful choices and waits for your selection." },
];

const DEFAULT_CONTINUATION_OPTIONS = [
  { label: "Reply once", value: "reply_once", description: "Answer this turn and stop." },
  { label: "Continue to checkpoint", value: "checkpoint", description: "Continue until a natural checkpoint is reached." },
  { label: "Continue until blocked", value: "until_blocked", description: "Keep working until blocked." },
  { label: "Continue until objective complete", value: "objective_complete", description: "Continue until the objective is met." },
];

const OPTIONS_SECTIONS: Array<{ id: OptionsSection; label: string; detail: string }> = [
  { id: "toggles", label: "Toggles", detail: "Runtime axes" },
  { id: "permissions", label: "Permissions", detail: "Allow / ask / deny" },
  { id: "modelAvailability", label: "Model availability", detail: "Parent & child" },
  { id: "personalisation", label: "Personalisation", detail: "Voice and memory" },
  { id: "appearance", label: "Appearance", detail: "Workspace view" },
  { id: "keyboardShortcuts", label: "Keyboard Shortcuts", detail: "Composer keys" },
];

function KeyboardShortcutField({
  action,
  inputId,
  label,
  onChangeKeyboardShortcut,
  onResetKeyboardShortcuts,
  value,
}: {
  action: QueryKeyboardShortcutAction;
  inputId: string;
  label: string;
  onChangeKeyboardShortcut?: (action: QueryKeyboardShortcutAction, shortcut: string) => void;
  onResetKeyboardShortcuts?: () => void;
  value: string;
}) {
  return (
    <label className="route-field query-shortcut-field">
      <span className="route-label">{label}</span>
      <span className="query-shortcut-row">
        <input
          aria-label={`${inputId}-shortcut-${action}`}
          className="route-input query-shortcut-input"
          data-query-shortcut-input="true"
          onKeyDown={(event) => {
            const shortcut = shortcutFromKeyboardEvent(event.nativeEvent);
            if (!shortcut) return;
            event.preventDefault();
            event.stopPropagation();
            onChangeKeyboardShortcut?.(action, shortcut);
            event.currentTarget.blur();
          }}
          readOnly
          title="Edit shortcut"
          value={value}
        />
        <button
          className="route-btn route-btn--secondary route-btn--small query-shortcut-reset"
          onClick={onResetKeyboardShortcuts}
          type="button"
        >
          Reset
        </button>
      </span>
    </label>
  );
}

export function QueryOptionsPanel({
  inputId,
  controlPolicy,
  controlPolicyOptions = [],
  continuationMode,
  continuationModeOptions = [],
  taskationModeOptions = [],
  accessScopeOptions = [],
  memoryScopeOptions = [],
  capabilitySelectionOptions = [],
  accessScope,
  memoryScope,
  capabilitySelection = [],
  taskationMode,
  modelOptions = [],
  modelAvailability = {
    parent: [],
    child: [],
    parent_specializations: {},
    child_specializations: {},
  },
  keyboardShortcuts = DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  onChangeControlPolicy,
  onChangeContinuationMode,
  onChangeTaskationMode,
  onChangeAccessScope,
  onChangeMemoryScope,
  onChangeCapabilitySelection,
  onChangeModelAvailability,
  onChangeKeyboardShortcut,
  onResetKeyboardShortcuts,
}: QueryOptionsPanelProps) {
  const [activeSection, setActiveSection] = useState<OptionsSection>("toggles");
  const [parentModelSearch, setParentModelSearch] = useState("");
  const [childModelSearch, setChildModelSearch] = useState("");
  const [responseSurfaceMode, setResponseSurfaceModeState] = useState<ResponseSurfaceMode>(() =>
    getResponseSurfaceMode(),
  );
  const [showTokenUsage, setShowTokenUsage] = useState(true);
  const [tokenUsageSaving, setTokenUsageSaving] = useState(false);

  useEffect(() => {
    const refresh = () => setResponseSurfaceModeState(getResponseSurfaceMode());
    window.addEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
    return () => window.removeEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
  }, []);

  useEffect(() => {
    const apply = (settings: unknown) => {
      setShowTokenUsage(getAtPath(settings, "plugin.loop.show_token_usage") !== false);
    };
    const controller = new AbortController();
    void getSettings(controller.signal)
      .then((settings) => {
        if (!controller.signal.aborted) {
          apply(settings);
        }
      })
      .catch(() => {});
    const onSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (detail?.settings) {
        apply(detail.settings);
      }
    };
    window.addEventListener(SETTINGS_CHANGED_EVENT, onSettingsChanged as EventListener);
    return () => {
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, onSettingsChanged as EventListener);
    };
  }, []);

  const handleTokenUsageToggle = useCallback(async (enabled: boolean) => {
    setShowTokenUsage(enabled);
    setTokenUsageSaving(true);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_token_usage: enabled,
          },
        },
      });
      publishSettingsChanged(nextSettings);
      setShowTokenUsage(getAtPath(nextSettings, "plugin.loop.show_token_usage") !== false);
    } catch {
      setShowTokenUsage((current) => !current);
    } finally {
      setTokenUsageSaving(false);
    }
  }, []);

  const styleOptions = controlPolicyOptions.length > 0 ? controlPolicyOptions : DEFAULT_STYLE_OPTIONS;
  const styleValue = controlPolicy ?? styleOptions[0]?.value ?? "forge_chooses";
  const runPolicyOptions = continuationModeOptions.length > 0 ? continuationModeOptions : DEFAULT_CONTINUATION_OPTIONS;
  const runPolicyValue = continuationMode ?? runPolicyOptions[0]?.value ?? "reply_once";
  const agentTypeOptions = taskationModeOptions.length > 0
    ? taskationModeOptions
    : [
        { label: "Child", value: "child", description: "One LLM executes. No tree." },
        { label: "Parent", value: "parent", description: "Parent LLM may create children." },
        { label: "God", value: "god", description: "God LLM may create parents and act lower." },
      ];
  const agentTypeValue = taskationMode ?? agentTypeOptions[0]?.value ?? "child";
  const selectedCapabilities = useMemo(() => new Set(capabilitySelection), [capabilitySelection]);
  const updateCapability = (value: string, checked: boolean) => {
    const next = new Set(selectedCapabilities);
    if (checked) {
      next.add(value);
    } else {
      next.delete(value);
    }
    onChangeCapabilitySelection?.(
      capabilitySelectionOptions
        .map((option) => option.value)
        .filter((optionValue) => next.has(optionValue)),
    );
  };

  // Empty allowlist = all models allowed. Sentinel "__none__" = none allowed.
  const isNoneList = (list: string[]) => list.length === 1 && list[0] === "__none__";

  const parentAllowed = useMemo(() => {
    if (isNoneList(modelAvailability.parent)) {
      return new Set<string>();
    }
    if (modelAvailability.parent.length === 0) {
      return new Set(modelOptions);
    }
    return new Set(modelAvailability.parent);
  }, [modelAvailability.parent, modelOptions]);
  const childAllowed = useMemo(() => {
    if (isNoneList(modelAvailability.child)) {
      return new Set<string>();
    }
    if (modelAvailability.child.length === 0) {
      return new Set(modelOptions);
    }
    return new Set(modelAvailability.child);
  }, [modelAvailability.child, modelOptions]);

  const parentSpecs = modelAvailability.parent_specializations ?? {};
  const childSpecs = modelAvailability.child_specializations ?? {};

  const commitAvailability = (patch: {
    parent?: string[];
    child?: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  }) => {
    onChangeModelAvailability?.({
      parent: patch.parent ?? modelAvailability.parent,
      child: patch.child ?? modelAvailability.child,
      parent_specializations: patch.parent_specializations ?? parentSpecs,
      child_specializations: patch.child_specializations ?? childSpecs,
    });
  };

  const commitRoleList = (role: "parent" | "child", selected: Set<string>) => {
    const catalog = modelOptions;
    let nextList: string[];
    if (selected.size === 0) {
      nextList = ["__none__"];
    } else if (catalog.length > 0 && catalog.every((m) => selected.has(m))) {
      // All selected → empty list (open allowlist for future models).
      nextList = [];
    } else {
      nextList = catalog.filter((m) => selected.has(m));
    }
    commitAvailability({
      parent: role === "parent" ? nextList : modelAvailability.parent,
      child: role === "child" ? nextList : modelAvailability.child,
    });
  };

  const toggleRoleModel = (role: "parent" | "child", token: string, checked: boolean) => {
    const current = new Set(role === "parent" ? parentAllowed : childAllowed);
    if (checked) {
      current.add(token);
    } else {
      current.delete(token);
    }
    commitRoleList(role, current);
  };

  const setAllRoleModels = (role: "parent" | "child", enabled: boolean) => {
    commitRoleList(role, enabled ? new Set(modelOptions) : new Set());
  };

  const setRoleSpecialization = (role: "parent" | "child", token: string, text: string) => {
    const key = role === "parent" ? "parent_specializations" : "child_specializations";
    const current = { ...(role === "parent" ? parentSpecs : childSpecs) };
    const trimmed = text.trim();
    if (!trimmed) {
      delete current[token];
    } else {
      current[token] = text; // keep live typing spaces until blur-normalize on save
    }
    commitAvailability({ [key]: current });
  };

  const filterModels = (tokens: string[], query: string): string[] => {
    const q = query.trim().toLowerCase();
    if (!q) {
      return tokens;
    }
    return tokens.filter((token) => {
      const label = modelDisplayLabel(token).toLowerCase();
      return token.toLowerCase().includes(q) || label.includes(q);
    });
  };

  const parentFilteredModels = useMemo(
    () => filterModels(modelOptions, parentModelSearch),
    [modelOptions, parentModelSearch],
  );
  const childFilteredModels = useMemo(
    () => filterModels(modelOptions, childModelSearch),
    [modelOptions, childModelSearch],
  );

  const activeSectionMeta = useMemo(
    () => OPTIONS_SECTIONS.find((section) => section.id === activeSection) ?? OPTIONS_SECTIONS[0],
    [activeSection],
  );

  return (
    <aside
      aria-label="Options"
      aria-modal="false"
      className="query-options-panel"
      role="dialog"
      onWheel={(event) => {
        // Keep wheel scrolling inside Options instead of the chat behind it.
        event.stopPropagation();
      }}
    >
      <div className="query-options-panel__layout">
        <nav aria-label="Options sections" aria-orientation="vertical" className="query-options-tabs" role="tablist">
          {OPTIONS_SECTIONS.map((section) => (
            <button
              key={section.id}
              aria-selected={activeSection === section.id}
              className={`query-options-tab${activeSection === section.id ? " query-options-tab--active" : ""}`}
              onClick={() => setActiveSection(section.id)}
              role="tab"
              type="button"
            >
              <span className="query-options-tab__label">{section.label}</span>
              <span className="query-options-tab__detail">{section.detail}</span>
            </button>
          ))}
        </nav>

        <div
          aria-label={activeSectionMeta.label}
          className="query-options-panel__body"
          role="tabpanel"
          tabIndex={0}
        >
          {activeSection === "toggles" ? (
            <section className="route-card route-stack">
              <div className="query-options-grid">
                <label className="route-field">
                  <span className="route-label">Agent Structure</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-taskation-mode`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onChangeTaskationMode?.(value)}
                    options={agentTypeOptions}
                    placeholder="Agent Structure"
                    preferUpward={false}
                    searchPlaceholder="Search agent structures..."
                    showSearch={false}
                    value={agentTypeValue}
                  />
                </label>

                <div className="route-field">
                  <span className="route-label">Permitted Capabilities</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    {capabilitySelectionOptions.map((option) => (
                      <label className="views-toggle" key={option.value}>
                        <input
                          checked={selectedCapabilities.has(option.value)}
                          onChange={(event) => updateCapability(option.value, event.target.checked)}
                          type="checkbox"
                        />
                        <span>{option.label}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <label className="route-field">
                  <span className="route-label">Run Policy</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-continuation-mode`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onChangeContinuationMode?.(value)}
                    options={runPolicyOptions}
                    placeholder="Run Policy"
                    preferUpward={false}
                    searchPlaceholder="Search run policies..."
                    showSearch={false}
                    value={runPolicyValue}
                  />
                </label>

                <div className="route-field">
                  <span className="route-label">IRB mode</span>
                  <div className="route-stack" style={{ gap: 8 }} role="group" aria-label="IRB mode">
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "simple"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("simple"))}
                        type="radio"
                        value="simple"
                      />
                      <span>Off (Simple)</span>
                    </label>
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "irb"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("irb"))}
                        type="radio"
                        value="irb"
                      />
                      <span>On (IRB)</span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Off (Simple) = plain chat, zero IRB — including no approval forms. Tool gates live in Options → Permissions.
                    On (IRB) = decision forms and Decision Policy.
                  </span>
                </div>

                {responseSurfaceMode === "irb" ? (
                  <label className="route-field">
                    <span className="route-label">Decision Policy</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-control-policy`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeControlPolicy?.(value)}
                      options={styleOptions}
                      placeholder="Decision Policy"
                      preferUpward={false}
                      searchPlaceholder="Search policies..."
                      showSearch={false}
                      value={styleValue}
                    />
                    <span className="route-copy query-options-field-help">
                      Only applies while IRB is on. Forge Chooses auto-picks; I Choose waits for you.
                    </span>
                  </label>
                ) : null}

                {accessScopeOptions.length > 0 ? (
                  <label className="route-field">
                    <span className="route-label">Access</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-access-scope`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeAccessScope?.(value)}
                      value={accessScope ?? accessScopeOptions[0]?.value}
                      options={accessScopeOptions.map((opt) => ({
                        label: opt.label,
                        value: opt.value,
                        description: opt.description,
                      }))}
                      searchPlaceholder="Search..."
                      placeholder="Scope"
                      preferUpward={false}
                      showSearch={false}
                    />
                  </label>
                ) : null}

                {memoryScopeOptions.length > 0 ? (
                  <label className="route-field">
                    <span className="route-label">Memory</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-memory-scope`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeMemoryScope?.(value)}
                      value={memoryScope ?? memoryScopeOptions[0]?.value}
                      options={memoryScopeOptions.map((opt) => ({
                        label: opt.label,
                        value: opt.value,
                        description: opt.description,
                      }))}
                      searchPlaceholder="Search..."
                      placeholder="Memory"
                      preferUpward={false}
                      showSearch={false}
                    />
                    <span className="route-copy query-options-field-help">
                      Controls what Forge may read for this turn. New saved context still writes to this project.
                    </span>
                  </label>
                ) : null}

                <div className="route-field">
                  <span className="route-label">Token usage</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-show-token-usage`}
                        checked={showTokenUsage}
                        disabled={tokenUsageSaving}
                        onChange={(event) => {
                          void handleTokenUsageToggle(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span>Show input and output tokens</span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Shows in/out tokens on each message and the session total at the top of the chat.
                  </span>
                </div>

              </div>
              <SettingsTab surface="composerToggles" />
            </section>
          ) : null}

          {activeSection === "permissions" ? (
            <section className="route-stack" aria-label="Permissions">
              <div className="route-stack" style={{ gap: 6, marginBottom: 4 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>
                  Permissions
                </h3>
                <p className="route-copy" style={{ margin: 0 }}>
                  Set allow / ask / deny here. Simple mode never opens IRB for this — Forge follows these policies while working.
                </p>
              </div>
              <SettingsTab surface="permissions" />
            </section>
          ) : null}

          {activeSection === "modelAvailability" ? (
            <section className="route-card route-stack" aria-label="Model availability">
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>
                  Model availability
                </h3>
                <p className="route-copy" style={{ margin: 0 }}>
                  Entry model at the prompt is always yours. Tick which models Parent and Child nodes may use.
                  For each selected model, add a short specialization so hierarchy can pick the right one
                  (e.g. “backend”, “reviewer”, “UI”). All ticked = any model allowed.
                </p>
              </div>

              {modelOptions.length === 0 ? (
                <p className="route-empty">Connect providers to list models here.</p>
              ) : (
                <div className="model-availability-grid">
                  {(["parent", "child"] as const).map((role) => {
                    const allowed = role === "parent" ? parentAllowed : childAllowed;
                    const search = role === "parent" ? parentModelSearch : childModelSearch;
                    const setSearch = role === "parent" ? setParentModelSearch : setChildModelSearch;
                    const filtered = role === "parent" ? parentFilteredModels : childFilteredModels;
                    const specs = role === "parent" ? parentSpecs : childSpecs;
                    const allSelected =
                      modelOptions.length > 0 && modelOptions.every((m) => allowed.has(m));
                    const noneSelected = modelOptions.every((m) => !allowed.has(m));
                    return (
                      <div className="model-availability-column" key={role}>
                        <div className="model-availability-column__head">
                          <strong>{role === "parent" ? "Parent" : "Child"}</strong>
                          <span className="model-availability-column__actions">
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              disabled={allSelected}
                              onClick={() => setAllRoleModels(role, true)}
                              type="button"
                            >
                              All
                            </button>
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              disabled={noneSelected}
                              onClick={() => setAllRoleModels(role, false)}
                              type="button"
                            >
                              None
                            </button>
                          </span>
                        </div>
                        <input
                          aria-label={`Search ${role} models`}
                          className="route-input model-availability-search__input"
                          onChange={(event) => setSearch(event.target.value)}
                          placeholder={`Search ${role} models…`}
                          type="search"
                          value={search}
                        />
                        <div className="model-availability-list" role="group" aria-label={`${role} models`}>
                          {filtered.length === 0 ? (
                            <p className="model-availability-empty">
                              No models match “{search.trim()}”.
                            </p>
                          ) : (
                            filtered.map((token) => {
                              const selected = allowed.has(token);
                              return (
                                <div
                                  className={`model-availability-row${selected ? " is-selected" : ""}`}
                                  key={`${role}-${token}`}
                                >
                                  <label className="views-toggle model-availability-item">
                                    <input
                                      checked={selected}
                                      onChange={(event) =>
                                        toggleRoleModel(role, token, event.target.checked)
                                      }
                                      type="checkbox"
                                    />
                                    <span title={token}>{modelDisplayLabel(token)}</span>
                                  </label>
                                  {selected ? (
                                    <input
                                      aria-label={`Specialization for ${role} model ${modelDisplayLabel(token)}`}
                                      className="route-input model-availability-spec"
                                      onChange={(event) =>
                                        setRoleSpecialization(role, token, event.target.value)
                                      }
                                      placeholder="Specialization (e.g. backend, review)"
                                      type="text"
                                      value={specs[token] ?? ""}
                                    />
                                  ) : null}
                                </div>
                              );
                            })
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          ) : null}

          {activeSection === "personalisation" ? <SettingsTab surface="personalization" /> : null}
          {activeSection === "appearance" ? <ViewsTab showView viewTitle="Chat display" /> : null}
          {activeSection === "keyboardShortcuts" ? (
            <section className="route-card route-stack">
              <div className="query-shortcuts-list">
                <KeyboardShortcutField
                  action="cycleThinking"
                  inputId={inputId}
                  label="Model thinking"
                  onChangeKeyboardShortcut={onChangeKeyboardShortcut}
                  onResetKeyboardShortcuts={onResetKeyboardShortcuts}
                  value={keyboardShortcuts.cycleThinking || DEFAULT_QUERY_KEYBOARD_SHORTCUTS.cycleThinking}
                />
              </div>
            </section>
          ) : null}
        </div>
      </div>
    </aside>
  );
}
