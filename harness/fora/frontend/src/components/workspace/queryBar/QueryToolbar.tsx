"use client";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { ModelSelector } from "./ModelSelector";

interface QueryToolbarProps {
  inputId: string;
  showModeTabs: boolean;
  mode: string;
  showKeyboardHint: boolean;
  thinkingValue: string;
  visibleThinkingOptions: string[];
  model: string;
  modelOptions: string[];
  defaultModelValue?: string | null;
  defaultThinkingValue?: string | null;
  favoriteModels?: string[];
  thinkingDisabled: boolean;
  modelOpenRequestKey?: number;
  thinkingOpenRequestKey?: number;
  onChangeMode?: (mode: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onChangeModel?: (model: string) => void;
  onSetDefaultModel?: (model: string) => void;
  onToggleFavoriteModel?: (model: string) => void;
  onSetDefaultThinking?: (thinking: string) => void;
}

export function QueryToolbar({
  inputId,
  showModeTabs,
  mode,
  showKeyboardHint,
  thinkingValue,
  visibleThinkingOptions,
  model,
  modelOptions,
  defaultModelValue,
  defaultThinkingValue,
  favoriteModels,
  thinkingDisabled,
  modelOpenRequestKey,
  thinkingOpenRequestKey,
  onChangeMode,
  onChangeThinking,
  onChangeModel,
  onSetDefaultModel,
  onToggleFavoriteModel,
  onSetDefaultThinking,
}: QueryToolbarProps) {
  const activeModeLabel = mode === "plan" ? "Plan" : "Build";

  return (
    <div className="query-toolbar">
      <div className="query-toolbar-controls">
        {showModeTabs ? (
          <div className="query-toolbar-field query-toolbar-field--mode">
            <span className="query-toolbar-label" id={`${inputId}-mode-label`}>Mode</span>
            <button
              aria-labelledby={`${inputId}-mode-label`}
              aria-pressed={mode === "plan"}
              className="query-mode-active-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              onClick={() => onChangeMode?.(mode === "plan" ? "build" : "plan")}
              title={mode === "plan" ? "Planning mode — switch to Build" : "Build mode — switch to Plan"}
              type="button"
            >
              {activeModeLabel}
            </button>
          </div>
        ) : null}

        <ModelSelector
          inputId={inputId}
          model={model}
          modelOptions={modelOptions}
          defaultModelValue={defaultModelValue}
          favoriteModels={favoriteModels}
          onChangeModel={onChangeModel}
          onSetDefaultModel={onSetDefaultModel}
          onToggleFavoriteModel={onToggleFavoriteModel}
          openRequestKey={modelOpenRequestKey}
        />

        <label className="query-toolbar-field query-toolbar-field--thinking">
          <SearchableDropdown
            aria-label={`${inputId}-thinking-level`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(value) => onChangeThinking?.(value)}
            value={thinkingValue}
            options={visibleThinkingOptions.map((opt) => ({ label: opt, value: opt, disabled: thinkingDisabled }))}
            getOptionContextActions={
              onSetDefaultThinking
                ? (option) => [{
                    label: option.value === defaultThinkingValue ? "Default thinking" : "Set as default",
                    disabled: option.value === defaultThinkingValue,
                    onSelect: () => onSetDefaultThinking(option.value),
                  }]
                : undefined
            }
            renderLabel={(option) => (
              <>
                {option.label}
                {option.value === defaultThinkingValue ? (
                  <span aria-hidden="true" className="sdd-option__default-badge"> (default)</span>
                ) : null}
              </>
            )}
            renderTriggerLabel={(option) => option.label}
            searchPlaceholder="Search levels..."
            placeholder="Level"
            preferUpward={true}
            showSearch={false}
            openRequestKey={thinkingOpenRequestKey}
          />
        </label>
      </div>
    </div>
  );
}
