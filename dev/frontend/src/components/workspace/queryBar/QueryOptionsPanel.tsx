"use client";

import { useEffect, useMemo, useState } from "react";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { SettingsTab } from "@/components/workspace/SettingsTab";
import { ViewsTab } from "@/components/workspace/ViewsTab";
import {
  DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  shortcutFromKeyboardEvent,
  type QueryKeyboardShortcutAction,
  type QueryKeyboardShortcuts,
} from "@/components/workspace/queryBar/queryKeyboardShortcuts";
import {
  getResponseSurfaceMode,
  RESPONSE_SURFACE_MODE_CHANGED_EVENT,
  setResponseSurfaceMode,
  type ResponseSurfaceMode,
} from "@/lib/responseSurfaceMode";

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
  keyboardShortcuts?: QueryKeyboardShortcuts;
  onChangeControlPolicy?: (mode: string) => void;
  onChangeContinuationMode?: (mode: string) => void;
  onChangeTaskationMode?: (mode: string) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  onChangeCapabilitySelection?: (selection: string[]) => void;
  onChangeKeyboardShortcut?: (action: QueryKeyboardShortcutAction, shortcut: string) => void;
  onResetKeyboardShortcuts?: () => void;
}

type OptionsSection = "toggles" | "personalisation" | "appearance" | "keyboardShortcuts";

const DEFAULT_STYLE_OPTIONS = [
  { label: "Forge Chooses", value: "forge_chooses", description: "Forge proceeds through safe next actions under the selected capabilities." },
  { label: "I Choose", value: "i_choose", description: "Forge surfaces meaningful choices and waits for your selection." },
];

const DEFAULT_CONTINUATION_OPTIONS = [
  { label: "Reply once", value: "reply_once", description: "Answer this turn and stop." },
  { label: "Continue to checkpoint", value: "checkpoint", description: "Continue until a natural checkpoint is reached." },
  { label: "Continue until blocked", value: "until_blocked", description: "Keep working until blocked." },
  { label: "Continue until objective complete", value: "objective_complete", description: "Continue until the objective is met." },
  { label: "Nonstop", value: "nonstop", description: "Run a governed loop until paused, stopped, blocked, or budget-limited." },
];

const OPTIONS_SECTIONS: Array<{ id: OptionsSection; label: string; detail: string }> = [
  { id: "toggles", label: "Toggles", detail: "Runtime axes" },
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
  keyboardShortcuts = DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  onChangeControlPolicy,
  onChangeContinuationMode,
  onChangeTaskationMode,
  onChangeAccessScope,
  onChangeMemoryScope,
  onChangeCapabilitySelection,
  onChangeKeyboardShortcut,
  onResetKeyboardShortcuts,
}: QueryOptionsPanelProps) {
  const [activeSection, setActiveSection] = useState<OptionsSection>("toggles");
  const [responseSurfaceMode, setResponseSurfaceModeState] = useState<ResponseSurfaceMode>(() =>
    getResponseSurfaceMode(),
  );

  useEffect(() => {
    const refresh = () => setResponseSurfaceModeState(getResponseSurfaceMode());
    window.addEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
    return () => window.removeEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
  }, []);

  const styleOptions = controlPolicyOptions.length > 0 ? controlPolicyOptions : DEFAULT_STYLE_OPTIONS;
  const styleValue = controlPolicy ?? styleOptions[0]?.value ?? "forge_chooses";
  const runPolicyOptions = continuationModeOptions.length > 0 ? continuationModeOptions : DEFAULT_CONTINUATION_OPTIONS;
  const runPolicyValue = continuationMode ?? runPolicyOptions[0]?.value ?? "reply_once";
  const agentTypeOptions = taskationModeOptions.length > 0
    ? taskationModeOptions
    : [{ label: "Single Agent", value: "single_agent", description: "One owner agent handles the turn." }];
  const agentTypeValue = taskationMode ?? agentTypeOptions[0]?.value ?? "single_agent";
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
                </label>

                <div className="route-field">
                  <span className="route-label">Response surface</span>
                  <div className="route-stack" style={{ gap: 8 }} role="group" aria-label="Response surface mode">
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "simple"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("simple"))}
                        type="radio"
                        value="simple"
                      />
                      <span>Simple</span>
                    </label>
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "irb"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("irb"))}
                        type="radio"
                        value="irb"
                      />
                      <span>IRB</span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Simple hides IRB control docks (recommended until IRB is fixed). IRB shows full response controls.
                  </span>
                </div>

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

              </div>
              <SettingsTab surface="composerToggles" />
            </section>
          ) : null}

          {activeSection === "personalisation" ? <SettingsTab surface="personalization" /> : null}
          {activeSection === "appearance" ? <ViewsTab showView={false} viewTitle="View" /> : null}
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
