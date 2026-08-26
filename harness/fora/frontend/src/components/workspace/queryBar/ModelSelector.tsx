"use client";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { formatModelLabelWithToolCapability } from "@/lib/juliaRuntime";

interface ModelSelectorProps {
  inputId: string;
  model: string;
  modelOptions: string[];
  defaultModelValue?: string | null;
  onChangeModel?: (model: string) => void;
  onSetDefaultModel?: (model: string) => void;
  openRequestKey?: number;
}

export function ModelSelector({
  inputId,
  model,
  modelOptions,
  defaultModelValue,
  onChangeModel,
  onSetDefaultModel,
  openRequestKey,
}: ModelSelectorProps) {
  return (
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
            : modelOptions.map((opt) => ({ label: formatModelLabelWithToolCapability(opt), value: opt }))
        }
        getOptionContextActions={
          onSetDefaultModel
            ? (option) => [{
                label: option.value === defaultModelValue ? "Default model" : "Set as default",
                disabled: option.value === defaultModelValue,
                onSelect: () => onSetDefaultModel(option.value),
              }]
            : undefined
        }
        renderLabel={(option) => (
          <>
            {option.label}
            {option.value === defaultModelValue ? (
              <span aria-hidden="true" className="sdd-option__default-badge"> (default)</span>
            ) : null}
          </>
        )}
        renderTriggerLabel={(option) => option.label}
        searchPlaceholder="Search models..."
        placeholder="Select model"
        preferUpward={true}
        openRequestKey={openRequestKey}
      />
    </label>
  );
}
