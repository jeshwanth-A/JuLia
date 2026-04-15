"use client";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { formatModelLabel } from "@/lib/juliaRuntime";

interface QueryToolbarProps {
  inputId: string;
  showModeTabs: boolean;
  mode: string;
  showKeyboardHint: boolean;
  accessScopeOptions: Array<{ label: string; value: string; description?: string }>;
  memoryScopeOptions: Array<{ label: string; value: string; description?: string }>;
  queryModeOptions: Array<{ label: string; value: string; description?: string }>;
  executionModeOptions: Array<{ label: string; value: string; description?: string }>;
  accessScope?: string;
  memoryScope?: string;
  queryMode?: string;
  executionMode?: string;
  thinkingValue: string;
  visibleThinkingOptions: string[];
  model: string;
  modelOptions: string[];
  thinkingDisabled: boolean;
  onChangeMode?: (mode: string) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  onChangeQueryMode?: (mode: string) => void;
  onChangeExecutionMode?: (mode: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onChangeModel?: (model: string) => void;
}

export function QueryToolbar({
  inputId,
  showModeTabs,
  mode,
  showKeyboardHint,
  accessScopeOptions,
  memoryScopeOptions,
  queryModeOptions,
  executionModeOptions,
  accessScope,
  memoryScope,
  queryMode,
  executionMode,
  thinkingValue,
  visibleThinkingOptions,
  model,
  modelOptions,
  thinkingDisabled,
  onChangeMode,
  onChangeAccessScope,
  onChangeMemoryScope,
  onChangeQueryMode,
  onChangeExecutionMode,
  onChangeThinking,
  onChangeModel,
}: QueryToolbarProps) {
  return (
    <div className="query-toolbar" style={{ paddingBottom: "4px" }}>
      <div className="query-toolbar-head">
        {showModeTabs ? (
          <div className="query-mode-tabs" role="tablist" aria-label="Agent mode">
            {[
              { id: "build", label: "Build" },
              { id: "plan", label: "Plan" },
            ].map((tab) => {
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  aria-selected={active}
                  className={`query-mode-tab query-mode-tab--${tab.id}${active ? " query-mode-tab--active" : ""}`}
                  onClick={() => onChangeMode?.(tab.id)}
                  role="tab"
                  title={tab.label}
                  type="button"
                >
                  <span className="query-mode-tab__label">{tab.label}</span>
                </button>
              );
            })}
          </div>
        ) : null}

        {showKeyboardHint && (
          <div className="query-hint-text query-hint-text--fade" role="note" aria-label="Query keyboard helpers">
            <span className="query-hint-text__inline" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px" }}>
              <span style={{ display: "flex", alignItems: "center", gap: "4px" }}>
                <span>Tab switches</span>
                <span className="query-hint-text__chip">Build/Plan</span>
              </span>
              <span style={{ opacity: 0.3 }}>•</span>
              <span style={{ display: "flex", alignItems: "center", gap: "4px" }}>
                <span className="query-hint-text__chip">/</span>
                <span>commands</span>
              </span>
              <span style={{ opacity: 0.3 }}>•</span>
              <span style={{ display: "flex", alignItems: "center", gap: "4px" }}>
                <span className="query-hint-text__chip">@</span>
                <span>files</span>
              </span>
              <span style={{ opacity: 0.3 }}>•</span>
              <span style={{ display: "flex", alignItems: "center", gap: "4px" }}>
                <span className="query-hint-text__chip">#</span>
                <span>tools</span>
              </span>
            </span>
          </div>
        )}
      </div>

      <div className="query-toolbar-controls">
        <div className="query-toolbar-col">
          {accessScopeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--access">
              <span className="query-toolbar-label">Access</span>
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
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}

          {queryModeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--mode">
              <span className="query-toolbar-label">Mode</span>
              <SearchableDropdown
                aria-label={`${inputId}-query-mode`}
                className="query-inline-select query-inline-select--opaque"
                onValueChange={(value) => onChangeQueryMode?.(value)}
                value={queryMode}
                options={queryModeOptions}
                placeholder="Mode"
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}
        </div>

        <div className="query-toolbar-col">
          {memoryScopeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--memory">
              <span className="query-toolbar-label">Memory</span>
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
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}

          {executionModeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--tooling">
              <span className="query-toolbar-label">Tooling</span>
              <SearchableDropdown
                aria-label={`${inputId}-execution-mode`}
                className="query-inline-select query-inline-select--opaque"
                onValueChange={(value) => onChangeExecutionMode?.(value)}
                value={executionMode}
                options={executionModeOptions}
                searchPlaceholder="Search..."
                placeholder="Tooling"
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}
        </div>

        <div className="query-toolbar-col query-toolbar-col--stacked">
          <label className="query-toolbar-field query-toolbar-field--thinking">
            <span className="query-toolbar-label">Thinking</span>
            <SearchableDropdown
              aria-label={`${inputId}-thinking-level`}
              className="query-inline-select query-inline-select--opaque"
              onValueChange={(value) => onChangeThinking?.(value)}
              value={thinkingValue}
              options={visibleThinkingOptions.map((opt) => ({ label: opt, value: opt, disabled: thinkingDisabled }))}
              searchPlaceholder="Search levels..."
              placeholder="Level"
              preferUpward={true}
              showSearch={false}
            />
          </label>

          <label className="query-toolbar-field query-toolbar-field--model">
            <span className="query-toolbar-label">Model</span>
            <SearchableDropdown
              aria-label={`${inputId}-model`}
              className="query-inline-select query-inline-select--opaque"
              onValueChange={(value) => onChangeModel?.(value)}
              value={model}
              options={
                modelOptions.length === 0
                  ? []
                  : modelOptions.map((opt) => ({ label: formatModelLabel(opt), value: opt }))
              }
              searchPlaceholder="Search models..."
              placeholder="Select model"
              preferUpward={true}
            />
          </label>
        </div>
      </div>
    </div>
  );
}
