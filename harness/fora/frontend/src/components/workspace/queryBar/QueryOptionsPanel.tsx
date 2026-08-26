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
import { reasoningEffortsForModelId } from "@/hooks/opencode/openCodeProviderUtils";
import {
  SELF_MODEL_TOKEN,
  isSelfModelToken,
} from "@/components/workspace/chat/agentChatHelpers";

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
  completeTimeoutSeconds?: number;
  completeTimeoutOptions?: Array<{ label: string; value: string; description?: string }>;
  autoCompactPercent?: number;
  autoCompactPercentOptions?: Array<{ label: string; value: string; description?: string }>;
  dontStop?: boolean;
  selfRead?: boolean;
  creatorContext?: boolean;
  ultimateLocked?: boolean;
  maxToolHops?: number;
  maxPulses?: number;
  maxNodes?: number;
  maxToolHopsOptions?: Array<{ label: string; value: string; description?: string }>;
  maxPulsesOptions?: Array<{ label: string; value: string; description?: string }>;
  maxNodesOptions?: Array<{ label: string; value: string; description?: string }>;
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
  onChangeCompleteTimeoutSeconds?: (seconds: number) => void;
  onChangeAutoCompactPercent?: (percent: number) => void;
  onChangeDontStop?: (enabled: boolean) => void;
  onChangeSelfRead?: (enabled: boolean) => void;
  onChangeCreatorContext?: (enabled: boolean) => void;
  onChangeMaxToolHops?: (hops: number) => void;
  onChangeMaxPulses?: (pulses: number) => void;
  onChangeMaxNodes?: (nodes: number) => void;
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

function allowedSetForRole(list: string[]): Set<string> {
  if (list.length === 0 || (list.length === 1 && list[0] === "__none__")) {
    return new Set<string>([SELF_MODEL_TOKEN]);
  }
  return new Set(list.map((token) => (isSelfModelToken(token) ? SELF_MODEL_TOKEN : token)));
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

const DEFAULT_MAX_TOOL_HOPS_OPTIONS = [
  { label: "12 hops", value: "12", description: "Quick tool batches." },
  { label: "24 hops (default)", value: "24", description: "Standard limit per turn." },
  { label: "48 hops", value: "48", description: "Double tool batch size." },
  { label: "96 hops", value: "96", description: "Deep tool exploration." },
  { label: "200 hops", value: "200", description: "Heavy tool work." },
];

const DEFAULT_MAX_PULSES_OPTIONS = [
  { label: "12 pulses", value: "12", description: "Fewer activations." },
  { label: "24 pulses (default)", value: "24", description: "Standard activation limit." },
  { label: "48 pulses", value: "48", description: "Extended tree activations." },
  { label: "96 pulses", value: "96", description: "Deep hierarchy runs." },
  { label: "200 pulses", value: "200", description: "Large activation trees." },
];

const DEFAULT_MAX_NODES_OPTIONS = [
  { label: "8 nodes", value: "8", description: "Small compact trees." },
  { label: "16 nodes (default)", value: "16", description: "Standard hierarchy size." },
  { label: "32 nodes", value: "32", description: "Large multi-agent trees." },
  { label: "64 nodes", value: "64", description: "Deep god-mode architectures." },
  { label: "128 nodes", value: "128", description: "Very large tree structures." },
];

const OPTIONS_SECTIONS: Array<{ id: OptionsSection; label: string; detail: string }> = [
  { id: "toggles", label: "Toggles", detail: "Runtime axes" },
  { id: "permissions", label: "Permissions", detail: "Allow / ask / deny" },
  { id: "modelAvailability", label: "Model availability", detail: "Self, parent & child" },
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
  completeTimeoutSeconds,
  completeTimeoutOptions = [],
  autoCompactPercent,
  autoCompactPercentOptions = [],
  dontStop = false,
  selfRead = false,
  creatorContext = false,
  ultimateLocked = false,
  maxToolHops,
  maxPulses,
  maxNodes,
  maxToolHopsOptions = [],
  maxPulsesOptions = [],
  maxNodesOptions = [],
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
  onChangeCompleteTimeoutSeconds,
  onChangeAutoCompactPercent,
  onChangeDontStop,
  onChangeSelfRead,
  onChangeCreatorContext,
  onChangeMaxToolHops,
  onChangeMaxPulses,
  onChangeMaxNodes,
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
  const timeoutOptions = completeTimeoutOptions.length > 0
    ? completeTimeoutOptions
    : [
        { label: "1 min", value: "60", description: "Short model calls." },
        { label: "2 min", value: "120", description: "Quick turns." },
        { label: "3 min", value: "180", description: "Previous default." },
        { label: "5 min", value: "300", description: "Default. One model call may run this long." },
        { label: "8 min", value: "480", description: "Long thinking or big files." },
        { label: "10 min", value: "600", description: "Engine maximum." },
      ];
  const timeoutValue = String(completeTimeoutSeconds ?? 300);
  const compactOptions = autoCompactPercentOptions.length > 0
    ? autoCompactPercentOptions
    : [
        { label: "50%", value: "50", description: "Fold early." },
        { label: "60%", value: "60", description: "A bit over half." },
        { label: "70%", value: "70", description: "Most of the window." },
        { label: "80%", value: "80", description: "Default." },
        { label: "90%", value: "90", description: "Wait longer." },
        { label: "95%", value: "95", description: "Almost full." },
      ];
  const compactValue = String(autoCompactPercent ?? 80);

  const toolHopsOptions = maxToolHopsOptions.length > 0 ? maxToolHopsOptions : DEFAULT_MAX_TOOL_HOPS_OPTIONS;
  const toolHopsValue = String(maxToolHops ?? 24);

  const pulsesOptions = maxPulsesOptions.length > 0 ? maxPulsesOptions : DEFAULT_MAX_PULSES_OPTIONS;
  const pulsesValue = String(maxPulses ?? 24);

  const nodesOptions = maxNodesOptions.length > 0 ? maxNodesOptions : DEFAULT_MAX_NODES_OPTIONS;
  const nodesValue = String(maxNodes ?? 16);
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

  const parentAllowed = useMemo(
    () => allowedSetForRole(modelAvailability.parent),
    [modelAvailability.parent],
  );
  const childAllowed = useMemo(
    () => allowedSetForRole(modelAvailability.child),
    [modelAvailability.child],
  );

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
    const catalogPicked = modelOptions.filter((item) => selected.has(item));
    const selfOn = [...selected].some((item) => isSelfModelToken(item));
    let nextList: string[];
    if (selfOn && catalogPicked.length === 0) {
      nextList = [SELF_MODEL_TOKEN];
    } else if (!selfOn && catalogPicked.length === 0) {
      nextList = [SELF_MODEL_TOKEN];
    } else if (selfOn) {
      nextList = [SELF_MODEL_TOKEN, ...catalogPicked];
    } else {
      nextList = catalogPicked;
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

  const toggleSelfModel = (role: "parent" | "child", checked: boolean) => {
    const current = new Set(role === "parent" ? parentAllowed : childAllowed);
    if (checked) {
      current.add(SELF_MODEL_TOKEN);
    } else {
      current.delete(SELF_MODEL_TOKEN);
    }
    commitRoleList(role, current);
  };

  const setAllRoleModels = (role: "parent" | "child", enabled: boolean) => {
    if (enabled) {
      const current = new Set(role === "parent" ? parentAllowed : childAllowed);
      const next = new Set(modelOptions);
      if ([...current].some((item) => isSelfModelToken(item))) {
        next.add(SELF_MODEL_TOKEN);
      }
      commitRoleList(role, next);
      return;
    }
    commitRoleList(role, new Set([SELF_MODEL_TOKEN]));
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

  const sortAndFilterModels = (
    tokens: string[],
    query: string,
    allowedSet: Set<string>,
  ): string[] => {
    const q = query.trim().toLowerCase();
    const matched = tokens.filter((token) => {
      if (!q) return true;
      const label = modelDisplayLabel(token).toLowerCase();
      return token.toLowerCase().includes(q) || label.includes(q);
    });
    return matched.sort((a, b) => {
      const aSel = allowedSet.has(a) ? 1 : 0;
      const bSel = allowedSet.has(b) ? 1 : 0;
      if (aSel !== bSel) return bSel - aSel;
      return a.localeCompare(b);
    });
  };

  const parentFilteredModels = useMemo(
    () => sortAndFilterModels(modelOptions, parentModelSearch, parentAllowed),
    [modelOptions, parentModelSearch, parentAllowed],
  );
  const childFilteredModels = useMemo(
    () => sortAndFilterModels(modelOptions, childModelSearch, childAllowed),
    [modelOptions, childModelSearch, childAllowed],
  );

  const activeSectionMeta = useMemo(
    () => OPTIONS_SECTIONS.find((section) => section.id === activeSection) ?? OPTIONS_SECTIONS[0],
    [activeSection],
  );

  return (
    <div
      className="query-options-panel"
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

                <label className="route-field">
                  <span className="route-label">Complete timeout</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-complete-timeout`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => {
                      const parsed = Number.parseInt(value, 10);
                      onChangeCompleteTimeoutSeconds?.(
                        Number.isFinite(parsed) ? parsed : 300,
                      );
                    }}
                    options={timeoutOptions}
                    placeholder="Complete timeout"
                    preferUpward={false}
                    searchPlaceholder="Search timeouts..."
                    showSearch={false}
                    value={timeoutValue}
                  />
                  <span className="route-copy query-options-field-help">
                    How long one model call may run before it is aborted. Default 5 minutes.
                  </span>
                </label>

                <label className="route-field">
                  <span className="route-label">Auto-compact</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-auto-compact`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => {
                      const parsed = Number.parseInt(value, 10);
                      onChangeAutoCompactPercent?.(
                        Number.isFinite(parsed) ? parsed : 80,
                      );
                    }}
                    options={compactOptions}
                    placeholder="Auto-compact"
                    preferUpward={false}
                    searchPlaceholder="Search percents..."
                    showSearch={false}
                    value={compactValue}
                  />
                  <span className="route-copy query-options-field-help">
                    Fold old tool work when this run fills this much of the model window. /compact does it now.
                  </span>
                </label>

                <div className="route-field">
                  <span className="route-label">Don&apos;t Stop (No Caps)</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-dont-stop`}
                        checked={dontStop || ultimateLocked}
                        disabled={ultimateLocked}
                        onChange={(event) => {
                          if (ultimateLocked) {
                            return;
                          }
                          onChangeDontStop?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>Continuous Run (No Caps)</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    No hop, pulse, or tree-size ceiling. You watch it and stop (Esc or send a new letter).
                    Ultimate also turns this on and keeps CRUD / create-tools on the letter kit.
                  </span>
                </div>

                <div className="route-field">
                  <span className="route-label">Creator Context</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-creator-context`}
                        checked={creatorContext}
                        onChange={(event) => {
                          onChangeCreatorContext?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>About the creator</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Names who you work with and adds a read-only read_project tool over
                    your attached projects (e.g. a &apos;creator&apos; notes project).
                    Off = neutral assistant, nothing mentioned.
                  </span>
                </div>

                <div className="route-field">
                  <span className="route-label">Self Read</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-self-read`}
                        checked={selfRead}
                        onChange={(event) => {
                          onChangeSelfRead?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>Let it read JuLia&apos;s own code</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Adds a read-only self_read tool over the JuLia repo (harness / agent / engine).
                    It starts from each folder&apos;s AGENTS.md; secret files (.env, keys) are refused.
                  </span>
                </div>

                {!dontStop ? (
                  <>
                    <label className="route-field">
                      <span className="route-label">Max Tool Hops</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-tool-hops`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxToolHops?.(Number.isFinite(parsed) ? parsed : 24);
                        }}
                        options={toolHopsOptions}
                        placeholder="Max Tool Hops"
                        preferUpward={false}
                        searchPlaceholder="Search hops..."
                        showSearch={false}
                        value={toolHopsValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum consecutive tool calls Fora fulfills before ending the turn. Default 24.
                      </span>
                    </label>

                    <label className="route-field">
                      <span className="route-label">Max Pulses</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-pulses`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxPulses?.(Number.isFinite(parsed) ? parsed : 24);
                        }}
                        options={pulsesOptions}
                        placeholder="Max Pulses"
                        preferUpward={false}
                        searchPlaceholder="Search pulses..."
                        showSearch={false}
                        value={pulsesValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum node activations in Forge before returning to the harness. Default 24.
                      </span>
                    </label>

                    <label className="route-field">
                      <span className="route-label">Max Tree Nodes</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-nodes`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxNodes?.(Number.isFinite(parsed) ? parsed : 16);
                        }}
                        options={nodesOptions}
                        placeholder="Max Tree Nodes"
                        preferUpward={false}
                        searchPlaceholder="Search node limits..."
                        showSearch={false}
                        value={nodesValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum number of concurrent nodes in a multi-agent / god-mode tree. Default 16.
                      </span>
                    </label>
                  </>
                ) : null}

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
                  This list tells Forge which LLM to put on a Parent or Child node. Self copies the
                  query-bar model and thinking onto a new node — same LLM, not the same node. God vs
                  Child is the role (God may create parents and children; a child does the work), not
                  which model. Tick other models when Forge should pick among them; set thinking and a
                  When note on those (e.g. “when the job is backend”).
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
                    const selfOn = allowed.has(SELF_MODEL_TOKEN);
                    const catalogNone = modelOptions.every((m) => !allowed.has(m));
                    return (
                      <div className="model-availability-column" key={role}>
                        <div className="model-availability-column__head">
                          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                            <strong style={{ fontSize: "0.92rem" }}>{role === "parent" ? "Parent" : "Child"}</strong>
                            <label className="views-toggle" style={{ fontSize: "0.8rem", cursor: "pointer" }}>
                              <input
                                checked={selfOn}
                                onChange={(event) => toggleSelfModel(role, event.target.checked)}
                                type="checkbox"
                              />
                              <span>Self (same model + thinking as query bar)</span>
                            </label>
                          </div>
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
                              disabled={selfOn && catalogNone}
                              onClick={() => setAllRoleModels(role, false)}
                              type="button"
                            >
                              Reset
                            </button>
                          </span>
                        </div>
                        {selfOn ? (
                          <input
                            aria-label={`When to use ${role} Self (query-bar model)`}
                            className="route-input model-availability-spec"
                            onChange={(event) =>
                              setRoleSpecialization(role, SELF_MODEL_TOKEN, event.target.value)
                            }
                            placeholder="When: same model and thinking as this query, new node"
                            type="text"
                            value={specs[SELF_MODEL_TOKEN] ?? ""}
                          />
                        ) : null}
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
                              const efforts = reasoningEffortsForModelId(token);
                              const currentSpec = specs[token] ?? "";
                              return (
                                <div
                                  className={`model-availability-row${selected ? " is-selected" : ""}`}
                                  key={`${role}-${token}`}
                                >
                                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                                    <label className="views-toggle model-availability-item" style={{ flex: 1, minWidth: 200 }}>
                                      <input
                                        checked={selected}
                                        onChange={(event) =>
                                          toggleRoleModel(role, token, event.target.checked)
                                        }
                                        type="checkbox"
                                      />
                                      <span title={token}>{modelDisplayLabel(token)}</span>
                                    </label>
                                    {selected && efforts && efforts.length > 0 ? (
                                      <div className="model-availability-efforts" style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                                        <span style={{ fontSize: "0.72rem", color: "var(--app-text-muted)" }}>Thinking:</span>
                                        {efforts.map((effort) => {
                                          const isEffortSet =
                                            currentSpec.includes(`[thinking:${effort}]`) ||
                                            currentSpec.includes(`thinking: ${effort}`) ||
                                            currentSpec.includes(`thinking:${effort}`);
                                          return (
                                            <button
                                              className={`route-btn route-btn--small ${isEffortSet ? "route-btn--primary" : "route-btn--secondary"}`}
                                              key={effort}
                                              onClick={() => {
                                                const cleaned = currentSpec
                                                  .replace(/\[thinking:[^\]]+\]/gi, "")
                                                  .replace(/\bthinking:\s*\w+/gi, "")
                                                  .trim();
                                                const next = isEffortSet
                                                  ? cleaned
                                                  : `[thinking:${effort}] ${cleaned}`.trim();
                                                setRoleSpecialization(role, token, next);
                                              }}
                                              style={{
                                                padding: "1px 6px",
                                                fontSize: "0.7rem",
                                                minHeight: "20px",
                                                height: "20px",
                                                lineHeight: "1",
                                              }}
                                              type="button"
                                            >
                                              {effort}
                                            </button>
                                          );
                                        })}
                                      </div>
                                    ) : null}
                                  </div>
                                  {selected ? (
                                    <input
                                      aria-label={`When to use ${role} model ${modelDisplayLabel(token)}`}
                                      className="route-input model-availability-spec"
                                      onChange={(event) =>
                                        setRoleSpecialization(role, token, event.target.value)
                                      }
                                      placeholder="When: e.g. use for backend, review, UI"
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
    </div>
  );
}
