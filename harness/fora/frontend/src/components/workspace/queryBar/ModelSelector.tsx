"use client";

import { useMemo } from "react";

import { SearchableDropdown, type DropdownContextAction } from "@/components/ui/SearchableDropdown";
import { formatModelLabelWithToolCapability } from "@/lib/juliaRuntime";
import { orderModelsWithFavorites } from "./queryDefaults";

interface ModelSelectorProps {
  inputId: string;
  model: string;
  modelOptions: string[];
  defaultModelValue?: string | null;
  favoriteModels?: string[];
  onChangeModel?: (model: string) => void;
  onSetDefaultModel?: (model: string) => void;
  onToggleFavoriteModel?: (model: string) => void;
  openRequestKey?: number;
}

export function ModelSelector({
  inputId,
  model,
  modelOptions,
  defaultModelValue,
  favoriteModels = [],
  onChangeModel,
  onSetDefaultModel,
  onToggleFavoriteModel,
  openRequestKey,
}: ModelSelectorProps) {
  const favoriteSet = useMemo(() => new Set(favoriteModels), [favoriteModels]);
  const orderedOptions = useMemo(
    () => orderModelsWithFavorites(modelOptions, favoriteModels),
    [favoriteModels, modelOptions],
  );

  return (
    <label className="query-toolbar-field query-toolbar-field--model">
      <span className="query-toolbar-label">Model</span>
      <SearchableDropdown
        aria-label={`${inputId}-model`}
        className="query-inline-select query-inline-select--opaque"
        onValueChange={(value) => onChangeModel?.(value)}
        value={model}
        options={
          orderedOptions.length === 0
            ? []
            : orderedOptions.map((opt) => ({
                label: formatModelLabelWithToolCapability(opt),
                value: opt,
                group: favoriteSet.has(opt) ? "favorites" : "all",
              }))
        }
        getOptionContextActions={
          onSetDefaultModel || onToggleFavoriteModel
            ? (option) => {
                const actions: DropdownContextAction[] = [];
                if (onSetDefaultModel) {
                  actions.push({
                    label: option.value === defaultModelValue ? "Default model" : "Set as default",
                    disabled: option.value === defaultModelValue,
                    onSelect: () => onSetDefaultModel(option.value),
                  });
                }
                if (onToggleFavoriteModel) {
                  const isFavorite = favoriteSet.has(option.value);
                  actions.push({
                    label: isFavorite ? "Unfavourite" : "Favourite",
                    onSelect: () => onToggleFavoriteModel(option.value),
                  });
                }
                return actions;
              }
            : undefined
        }
        renderLabel={(option) => (
          <>
            {favoriteSet.has(option.value) ? (
              <span aria-hidden="true" className="sdd-option__favorite-mark">★</span>
            ) : null}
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
