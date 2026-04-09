"use client";
/* eslint-disable @next/next/no-img-element */

import React, { useState, useCallback, useMemo, useEffect } from "react";
import { sanitizeVisibleText } from "@/lib/publicText";
import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
} from "./WorkspaceEventContexts";
import type {
  ResponseInteractionCanvas,
  InteractionAction,
  InteractionBlock,
  InteractionField,
  InteractionOption,
} from "@/types/interaction";

function dispatchRicEvent(eventName: string, detail: Record<string, unknown>) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(eventName, { detail }));
  }
}

/* ------------------------------------------------------------------ */
/*  Props                                                              */
/* ------------------------------------------------------------------ */

export interface ResponseInteractionViewProps {
  canvas: ResponseInteractionCanvas;
  onSubmit?: (action: InteractionAction, state: Record<string, unknown>) => void;
}

/* ------------------------------------------------------------------ */
/*  Root component                                                     */
/* ------------------------------------------------------------------ */

export function ResponseInteractionView({ canvas, onSubmit }: ResponseInteractionViewProps) {
  const [formState, setFormState] = useState<Record<string, unknown>>(canvas.state || {});
  const visibleTitle = sanitizeVisibleText(canvas.title);
  const visibleSubtitle = sanitizeVisibleText(canvas.subtitle);

  const recommendedState = useMemo(() => canvas.recommended_state || {}, [canvas.recommended_state]);
  const recommendedBaseline = useMemo(
    () => ({ ...(canvas.state || {}), ...recommendedState }),
    [canvas.state, recommendedState],
  );

  useEffect(() => {
    setFormState(canvas.state || {});
  }, [canvas.canvas_id, canvas.updated_at, canvas.state]);

  const patchState = useCallback((key: string, value: unknown) => {
    setFormState((prev) => ({ ...prev, [key]: value }));
  }, []);

  const handleAction = (action: InteractionAction) => {
    if (action.action_type === "submit_with_recommendations") {
      onSubmit?.(action, recommendedBaseline);
      return;
    }
    onSubmit?.(action, formState);
  };

  const hasUserChanges = useMemo(
    () => JSON.stringify(formState) !== JSON.stringify(recommendedBaseline),
    [formState, recommendedBaseline],
  );
  const hasRecommendations = useMemo(
    () => Object.keys(recommendedState).length > 0,
    [recommendedState],
  );

  /* ─ Skip rendering when canvas is just an echo of scope-locked tools ─ */
  const blocks = canvas.blocks || [];
  const actions = canvas.actions || [];
  const isBoilerplateSteering =
    visibleTitle === "Continue This Work" &&
    blocks.length <= 1 &&
    blocks.every((b) => b.block_type === "choice_group" && b.state_key === "selected_tool_ids") &&
    !hasRecommendations &&
    actions.every((a) => a.action_type === "apply_selection" || a.action_type === "continue_with_selection");
  if (isBoilerplateSteering) return null;

  return (
    <div className="ric">
      {visibleTitle && <h3 className="ric__title">{visibleTitle}</h3>}
      {visibleSubtitle && <p className="ric__subtitle">{visibleSubtitle}</p>}

      <div className="ric__blocks">
        {(canvas.blocks || []).map((block) => (
          <BlockRenderer
            key={block.block_id}
            block={block}
            allBlocks={canvas.blocks || []}
            formState={formState}
            patchState={patchState}
            recommendedState={recommendedState}
          />
        ))}
      </div>

      {(canvas.actions || []).length > 0 && (
        <div className="ric__actions">
          {canvas.actions!.filter((action) => {
            if (action.action_type === "apply_selection") {
              return false;
            }
            if (action.action_type === "continue_with_selection" && !hasUserChanges) {
              return false;
            }
            return true;
          }).map((action) => {
            const isPrimary = action.action_type === "submit_with_recommendations";
            const cls = [
              "ric-action-btn",
              isPrimary ? "ric-action-btn--primary" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return (
              <button
                key={action.action_id}
                className={cls}
                onClick={() => handleAction(action)}
              >
                {sanitizeVisibleText(action.label)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Block dispatcher                                                   */
/* ------------------------------------------------------------------ */

interface BlockRendererProps {
  block: InteractionBlock;
  allBlocks: InteractionBlock[];
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
  recommendedState: Record<string, unknown>;
}

function BlockRenderer({ block, allBlocks, formState, patchState, recommendedState }: BlockRendererProps) {
  switch (block.block_type) {
    case "choice_group":
      return <ChoiceGroupBlock block={block} formState={formState} patchState={patchState} />;
    case "toggle":
      return <ToggleBlock block={block} formState={formState} patchState={patchState} />;
    case "config_form":
      return <ConfigFormBlock block={block} formState={formState} patchState={patchState} recommendedState={recommendedState} />;
    case "tool_approval":
      return <ToolApprovalBlock block={block} formState={formState} patchState={patchState} />;
    case "text_block":
      return <TextBlock block={block} />;
    case "image":
    case "video":
      return <MediaBlock block={block} />;
    case "file_preview":
      return <FilePreviewBlock block={block} />;
    case "program_preview":
      return <ProgramPreviewBlock block={block} />;
    case "model_preview":
      return <ModelPreviewBlock block={block} />;
    case "workspace_preview":
      return <WorkspacePreviewBlock block={block} />;
    case "artifact_preview":
      return <ArtifactPreviewBlock block={block} />;
    case "card":
      return <CardBlock block={block} />;
    case "section":
      return <SectionBlock block={block} allBlocks={allBlocks} formState={formState} patchState={patchState} recommendedState={recommendedState} />;
    case "container":
      return <ContainerBlock block={block} allBlocks={allBlocks} formState={formState} patchState={patchState} recommendedState={recommendedState} />;
    default:
      return <FallbackBlock block={block} />;
  }
}

/* ------------------------------------------------------------------ */
/*  Tool Approval Block                                                */
/* ------------------------------------------------------------------ */

function ToolApprovalBlock({
  block,
  formState,
  patchState,
}: {
  block: InteractionBlock;
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
}) {
  const tools = block.options || [];
  const stateKey = block.state_key || "approved_tools";
  const currentApproved = Array.isArray(formState[stateKey]) ? (formState[stateKey] as string[]) : [];
  const visibleLabel = sanitizeVisibleText(block.label || "Tools Require Approval");
  const visibleDescription = sanitizeVisibleText(block.description);

  const toggleTool = (toolId: string) => {
    const next = currentApproved.includes(toolId)
      ? currentApproved.filter((id) => id !== toolId)
      : [...currentApproved, toolId];
    patchState(stateKey, next);
  };

  const approveAll = () => {
    patchState(stateKey, tools.filter((t) => !t.disabled).map((t) => t.option_id));
  };

  const denyAll = () => {
    patchState(stateKey, []);
  };

  return (
    <div className="ric-block ric-tool-approval">
      <div className="ric-tool-approval__header">
        <span className="ric-tool-approval__icon">🛡️</span>
        <div>
          <div className="ric-tool-approval__title">{visibleLabel}</div>
          {visibleDescription && <div className="ric-tool-approval__desc">{visibleDescription}</div>}
        </div>
      </div>
      <div className="ric-tool-approval__list">
        {tools.map((tool) => {
          const isApproved = currentApproved.includes(tool.option_id);
          return (
            <div
              key={tool.option_id}
              className={`ric-tool-approval__item ${isApproved ? "ric-tool-approval__item--approved" : ""} ${tool.disabled ? "ric-tool-approval__item--disabled" : ""}`}
            >
              <div className="ric-tool-approval__item-info">
                <span className="ric-tool-approval__item-name">{sanitizeVisibleText(tool.label)}</span>
                {tool.description && <span className="ric-tool-approval__item-desc">{sanitizeVisibleText(tool.description)}</span>}
              </div>
              <button
                type="button"
                className={`ric-tool-approval__toggle ${isApproved ? "ric-tool-approval__toggle--on" : ""}`}
                disabled={tool.disabled}
                onClick={() => toggleTool(tool.option_id)}
              >
                {isApproved ? "✓ Approved" : "Approve"}
              </button>
            </div>
          );
        })}
      </div>
      <div className="ric-tool-approval__actions">
        <button type="button" className="ric-tool-approval__bulk-btn ric-tool-approval__bulk-btn--approve" onClick={approveAll}>
          Approve All
        </button>
        <button type="button" className="ric-tool-approval__bulk-btn ric-tool-approval__bulk-btn--deny" onClick={denyAll}>
          Deny All
        </button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Text Block                                                         */
/* ------------------------------------------------------------------ */

function TextBlock({ block }: { block: InteractionBlock }) {
  const visibleLabel = sanitizeVisibleText(block.label);
  const text = sanitizeVisibleText(block.content || block.description || "");
  if (!text && !visibleLabel) return null;

  return (
    <div className="ric-block ric-text-block">
      {visibleLabel && <div className="ric-text-block__heading">{visibleLabel}</div>}
      {text && <div className="ric-text-block__body">{text}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Choice Group                                                       */
/* ------------------------------------------------------------------ */

function ChoiceGroupBlock({
  block,
  formState,
  patchState,
}: {
  block: InteractionBlock;
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
}) {
  const visibleLabel = sanitizeVisibleText(block.label);
  const visibleDescription = sanitizeVisibleText(block.description);
  const selected = block.state_key ? formState[block.state_key] ?? block.value : block.value;
  const multiSelect = String(block.mode || "").trim().toLowerCase() === "multi";
  const selectedValues = Array.isArray(selected)
    ? selected.map((item) => String(item))
    : selected === undefined || selected === null || selected === ""
      ? []
      : [String(selected)];

  const toggleOption = (optionId: string) => {
    if (!block.state_key) {
      return;
    }
    if (!multiSelect) {
      patchState(block.state_key, optionId);
      return;
    }
    const nextValues = selectedValues.includes(optionId)
      ? selectedValues.filter((item) => item !== optionId)
      : [...selectedValues, optionId];
    patchState(block.state_key, nextValues);
  };

  return (
    <div className="ric-block">
      {visibleLabel && <div className="ric-block__label">{visibleLabel}</div>}
      {visibleDescription && <div className="ric-block__desc">{visibleDescription}</div>}
      <div className="ric-choice-group__options">
        {(block.options || []).map((opt) => {
          const isSelected = multiSelect
            ? selectedValues.includes(opt.option_id)
            : selectedValues[0] === opt.option_id;
          const cls = [
            "ric-choice-btn",
            isSelected ? "ric-choice-btn--selected" : "",
            opt.disabled ? "ric-choice-btn--disabled" : "",
          ]
            .filter(Boolean)
            .join(" ");
          return (
            <button
              key={opt.option_id}
              type="button"
              className={cls}
              disabled={opt.disabled}
              onClick={() => toggleOption(opt.option_id)}
            >
              {sanitizeVisibleText(opt.label)}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Toggle                                                             */
/* ------------------------------------------------------------------ */

function ToggleBlock({
  block,
  formState,
  patchState,
}: {
  block: InteractionBlock;
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
}) {
  const checked = Boolean(block.state_key ? formState[block.state_key] ?? block.value : block.value);
  const visibleLabel = sanitizeVisibleText(block.label);

  return (
    <label
      className="ric-toggle ric-block"
      onClick={() => block.state_key && patchState(block.state_key, !checked)}
    >
      <div className={`ric-toggle__track${checked ? " ric-toggle__track--on" : ""}`}>
        <div className="ric-toggle__thumb" />
      </div>
      <span>{visibleLabel}</span>
    </label>
  );
}

/* ------------------------------------------------------------------ */
/*  Config Form — with AI Recommendations                              */
/* ------------------------------------------------------------------ */

function ConfigFormBlock({
  block,
  formState,
  patchState,
  recommendedState,
}: {
  block: InteractionBlock;
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
  recommendedState: Record<string, unknown>;
}) {
  const fields = block.fields || [];
  const visibleLabel = sanitizeVisibleText(block.label);

  return (
    <div className="ric-block ric-config-form">
      {visibleLabel && <div className="ric-block__label">{visibleLabel}</div>}
      {fields.map((field) => (
        <ConfigField
          key={field.field_id}
          field={field}
          formState={formState}
          patchState={patchState}
          recommendedState={recommendedState}
        />
      ))}
    </div>
  );
}

function ConfigField({
  field,
  formState,
  patchState,
  recommendedState,
}: {
  field: InteractionField;
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
  recommendedState: Record<string, unknown>;
}) {
  const key = field.field_id;
  const value = formState[key] ?? field.value ?? field.default ?? "";
  const recommendation = field.recommendation ?? recommendedState[key];
  const recommendationText = sanitizeVisibleText(
    recommendation === undefined || recommendation === null ? "" : String(recommendation),
  );
  const hasReco = recommendationText.length > 0;
  const isUsingReco = hasReco && sanitizeVisibleText(String(value)) === recommendationText;
  const visibleLabel = sanitizeVisibleText(field.label);
  const visibleDescription = sanitizeVisibleText(field.description);
  const visiblePlaceholder = sanitizeVisibleText(field.placeholder || "");

  const applyRecommendation = () => {
    if (hasReco) {
      patchState(key, recommendation);
    }
  };

  if (field.field_type === "boolean") {
    const checked = Boolean(value);
    return (
      <div className="ric-config-field">
        <div className="ric-config-field__row">
          <label className="ric-toggle" onClick={() => patchState(key, !checked)}>
            <div className={`ric-toggle__track${checked ? " ric-toggle__track--on" : ""}`}>
              <div className="ric-toggle__thumb" />
            </div>
            <span>{visibleLabel}</span>
          </label>
          {hasReco && !isUsingReco && (
            <button type="button" className="ric-field-recommendation__btn" onClick={applyRecommendation} title={`Forge recommends: ${recommendationText}`}>
              Use AI ↗
            </button>
          )}
          {isUsingReco && <span className="ric-field-recommendation__active">✨ AI</span>}
        </div>
      </div>
    );
  }

  if (field.field_type === "choice" || field.field_type === "multi_choice") {
    const multiSelect = field.field_type === "multi_choice";
    const selectedValues = Array.isArray(value)
      ? value.map((item) => String(item))
      : value === undefined || value === null || value === ""
        ? []
        : [String(value)];
    return (
      <div className="ric-config-field">
        <div className="ric-config-field__header">
          <label className="ric-config-field__label">{visibleLabel}{field.required ? " *" : ""}</label>
          {hasReco && !isUsingReco && (
            <button type="button" className="ric-field-recommendation__btn" onClick={applyRecommendation} title={`Forge recommends: ${recommendationText}`}>
              Use AI ↗
            </button>
          )}
          {isUsingReco && <span className="ric-field-recommendation__active">✨ AI</span>}
        </div>
        <select
          className="ric-config-field__input"
          multiple={multiSelect}
          value={multiSelect ? selectedValues : String(selectedValues[0] || "")}
          onChange={(e) =>
            patchState(
              key,
              multiSelect
                ? Array.from(e.target.selectedOptions).map((option) => option.value)
                : e.target.value,
            )
          }
        >
          {!multiSelect && <option value="">— Select —</option>}
          {(field.options || []).map((opt) => (
            <option key={opt.option_id} value={opt.option_id} disabled={opt.disabled}>
              {sanitizeVisibleText(opt.label)}
            </option>
          ))}
        </select>
        {hasReco && !isUsingReco && (
          <div className="ric-field-recommendation__hint">Forge recommends: {recommendationText}</div>
        )}
        {visibleDescription && <div className="ric-config-field__desc">{visibleDescription}</div>}
      </div>
    );
  }

  if (field.field_type === "number") {
    return (
      <div className="ric-config-field">
        <div className="ric-config-field__header">
          <label className="ric-config-field__label">{visibleLabel}{field.required ? " *" : ""}</label>
          {hasReco && !isUsingReco && (
            <button type="button" className="ric-field-recommendation__btn" onClick={applyRecommendation} title={`Forge recommends: ${recommendationText}`}>
              Use AI ↗
            </button>
          )}
          {isUsingReco && <span className="ric-field-recommendation__active">✨ AI</span>}
        </div>
        <input
          className="ric-config-field__input"
          type="number"
          value={String(value)}
          placeholder={hasReco ? `Forge: ${recommendationText}` : visiblePlaceholder}
          onChange={(e) => patchState(key, e.target.valueAsNumber)}
        />
        {hasReco && !isUsingReco && (
          <div className="ric-field-recommendation__hint">Forge recommends: {recommendationText}</div>
        )}
        {visibleDescription && <div className="ric-config-field__desc">{visibleDescription}</div>}
      </div>
    );
  }

  // Default: string
  return (
    <div className="ric-config-field">
      <div className="ric-config-field__header">
        <label className="ric-config-field__label">{visibleLabel}{field.required ? " *" : ""}</label>
        {hasReco && !isUsingReco && (
          <button type="button" className="ric-field-recommendation__btn" onClick={applyRecommendation} title={`Forge recommends: ${recommendationText}`}>
            Use AI ↗
          </button>
        )}
        {isUsingReco && <span className="ric-field-recommendation__active">✨ AI</span>}
      </div>
      <input
        className="ric-config-field__input"
        type="text"
        value={String(value)}
        placeholder={hasReco ? `Forge: ${recommendationText}` : visiblePlaceholder}
        onChange={(e) => patchState(key, e.target.value)}
      />
      {hasReco && !isUsingReco && (
        <div className="ric-field-recommendation__hint">Forge recommends: {recommendationText}</div>
      )}
      {visibleDescription && <div className="ric-config-field__desc">{visibleDescription}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Media (image / video)                                              */
/* ------------------------------------------------------------------ */

function MediaBlock({ block }: { block: InteractionBlock }) {
  const url = typeof block.media?.url === "string" ? block.media.url : "";
  const visibleLabel = sanitizeVisibleText(block.label || "Media");
  if (!url && !visibleLabel) return null;

  return (
    <div className="ric-block ric-media">
      {url && (
        <img src={url} alt={visibleLabel} className="ric-media__img" />
      )}
      {visibleLabel && <div className="ric-media__caption">{visibleLabel}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  File Preview — Interactable                                        */
/* ------------------------------------------------------------------ */

function FilePreviewBlock({ block }: { block: InteractionBlock }) {
  const filePath = typeof block.metadata?.path === "string" ? block.metadata.path : "";
  const visibleFilePath = sanitizeVisibleText(filePath);
  const visibleLabel = sanitizeVisibleText(block.label || "File");
  const visibleDescription = sanitizeVisibleText(block.description);
  const handleDoubleClick = () => {
    if (filePath) {
      dispatchRicEvent(RIC_OPEN_FILE_EVENT, { path: filePath, block_id: block.block_id });
    }
  };

  return (
    <div
      className={`ric-block ric-preview${filePath ? " ric-interactable" : ""}`}
      onDoubleClick={handleDoubleClick}
      title={filePath ? "Double-click to open" : undefined}
    >
      <div className="ric-preview__icon">📄</div>
      <div className="ric-preview__body">
        <div className="ric-preview__title">{visibleLabel}</div>
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        {visibleFilePath && (
          <div className="ric-preview__meta" style={{ fontFamily: "monospace", fontSize: "0.74rem" }}>
            {visibleFilePath}
          </div>
        )}
      </div>
      {filePath && <div className="ric-interactable__hint">Double-click to open</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Program Preview — Interactable                                     */
/* ------------------------------------------------------------------ */

function ProgramPreviewBlock({ block }: { block: InteractionBlock }) {
  const programId = typeof block.metadata?.program_id === "string" ? block.metadata.program_id : "";
  const programPath = typeof block.metadata?.path === "string" ? block.metadata.path : "";
  const visibleProgramPath = sanitizeVisibleText(programPath);
  const status = typeof block.metadata?.status === "string" ? block.metadata.status : "";
  const visibleLabel = sanitizeVisibleText(block.label || "Program");
  const visibleDescription = sanitizeVisibleText(block.description);

  const handleDoubleClick = () => {
    dispatchRicEvent(RIC_RUN_PROGRAM_EVENT, {
      program_id: programId,
      path: programPath,
      block_id: block.block_id,
    });
  };

  return (
    <div
      className="ric-block ric-preview ric-program-preview ric-interactable"
      onDoubleClick={handleDoubleClick}
      title="Double-click to run"
    >
      <div className="ric-preview__icon ric-program-preview__icon">▶</div>
      <div className="ric-preview__body">
        <div className="ric-preview__title">{visibleLabel}</div>
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        {visibleProgramPath && (
          <div className="ric-preview__meta" style={{ fontFamily: "monospace", fontSize: "0.74rem" }}>
            {visibleProgramPath}
          </div>
        )}
        {status && (
          <div className="ric-preview__tags">
            <StatusBadge status={status} />
          </div>
        )}
      </div>
      <div className="ric-interactable__hint">Double-click to run</div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Model Preview                                                      */
/* ------------------------------------------------------------------ */

function ModelPreviewBlock({ block }: { block: InteractionBlock }) {
  const url = typeof block.media?.url === "string" ? block.media.url : "";
  const modelType = typeof block.metadata?.model_type === "string" ? block.metadata.model_type : "";
  const visibleModelType = sanitizeVisibleText(modelType);
  const status = typeof block.metadata?.status === "string" ? block.metadata.status : "";
  const visibleLabel = sanitizeVisibleText(block.label || "Model");
  const visibleDescription = sanitizeVisibleText(block.description);

  return (
    <div className="ric-block ric-preview">
      {url ? (
        <img src={url} alt={visibleLabel} className="ric-preview__thumb" />
      ) : (
        <div className="ric-preview__icon">🧊</div>
      )}
      <div className="ric-preview__body">
        <div className="ric-preview__title">{visibleLabel}</div>
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        <div className="ric-preview__tags">
          {visibleModelType && <span className="ric-badge ric-badge--pending">{visibleModelType}</span>}
          {status && <StatusBadge status={status} />}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Workspace Preview                                                  */
/* ------------------------------------------------------------------ */

function WorkspacePreviewBlock({ block }: { block: InteractionBlock }) {
  const status = typeof block.metadata?.status === "string" ? block.metadata.status : "";
  const refs = Array.isArray(block.children) ? block.children : [];
  const savedViewRefs = Array.isArray(block.media?.saved_view_refs)
    ? (block.media?.saved_view_refs as string[])
    : [];
  const viewportPreviewRefs = Array.isArray(block.media?.viewport_preview_refs)
    ? (block.media?.viewport_preview_refs as string[])
    : [];
  const refCount = refs.length + savedViewRefs.length + viewportPreviewRefs.length;
  const visibleLabel = sanitizeVisibleText(block.label || "Workspace State");
  const visibleDescription = sanitizeVisibleText(block.description);

  return (
    <div className="ric-block ric-preview">
      <div className="ric-preview__icon">🗂️</div>
      <div className="ric-preview__body">
        <div className="ric-preview__title">{visibleLabel}</div>
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        <div className="ric-preview__tags">
          {status && <StatusBadge status={status} />}
          {refCount > 0 && (
            <span className="ric-badge ric-badge--pending">{refCount} ref{refCount !== 1 ? "s" : ""}</span>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Artifact Preview                                                   */
/* ------------------------------------------------------------------ */

function ArtifactPreviewBlock({ block }: { block: InteractionBlock }) {
  const status = typeof block.metadata?.status === "string" ? block.metadata.status : "";
  const kind = typeof block.metadata?.kind === "string" ? block.metadata.kind : "";
  const visibleKind = sanitizeVisibleText(kind);
  const tags = Array.isArray(block.metadata?.tags) ? (block.metadata.tags as string[]) : [];
  const filesCount =
    typeof block.metadata?.related_files_count === "number" ? block.metadata.related_files_count : 0;
  const visibleLabel = sanitizeVisibleText(block.label || "Artifact");
  const visibleDescription = sanitizeVisibleText(block.description);
  const visibleTags = tags.map((tag) => sanitizeVisibleText(tag)).filter(Boolean);

  return (
    <div className="ric-block ric-preview">
      <div className="ric-preview__icon">📦</div>
      <div className="ric-preview__body">
        <div className="ric-preview__title">{visibleLabel}</div>
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        <div className="ric-preview__tags">
          {visibleKind && <span className="ric-badge ric-badge--pending">{visibleKind}</span>}
          {status && <StatusBadge status={status} />}
          {visibleTags.map((tag) => (
            <span key={tag} className="ric-badge ric-badge--pending">
              {tag}
            </span>
          ))}
          {filesCount > 0 && (
            <span className="ric-badge ric-badge--pending">
              📁 {filesCount} file{filesCount !== 1 ? "s" : ""}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Card                                                               */
/* ------------------------------------------------------------------ */

function CardBlock({ block }: { block: InteractionBlock }) {
  const url = typeof block.media?.url === "string" ? block.media.url : "";
  const visibleLabel = sanitizeVisibleText(block.label || "Card");
  const visibleDescription = sanitizeVisibleText(block.description);
  const visibleContent = sanitizeVisibleText(block.content);

  return (
    <div className="ric-block ric-card">
      {url && (
        <img src={url} alt={visibleLabel} className="ric-card__media" />
      )}
      <div className="ric-card__body">
        {visibleLabel && <div className="ric-card__title">{visibleLabel}</div>}
        {visibleDescription && <div className="ric-card__desc">{visibleDescription}</div>}
        {visibleContent && <div className="ric-card__desc">{visibleContent}</div>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Section                                                            */
/* ------------------------------------------------------------------ */

function SectionBlock({
  block,
  allBlocks,
  formState,
  patchState,
  recommendedState,
}: {
  block: InteractionBlock;
  allBlocks: InteractionBlock[];
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
  recommendedState: Record<string, unknown>;
}) {
  const childBlocks = resolveChildren(block, allBlocks);
  const visibleLabel = sanitizeVisibleText(block.label);
  const visibleDescription = sanitizeVisibleText(block.description);

  return (
    <div className="ric-block ric-section">
      {visibleLabel && <div className="ric-section__heading">{visibleLabel}</div>}
      {visibleDescription && <div className="ric-block__desc">{visibleDescription}</div>}
      {childBlocks.map((child) => (
        <BlockRenderer key={child.block_id} block={child} allBlocks={allBlocks} formState={formState} patchState={patchState} recommendedState={recommendedState} />
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Container                                                          */
/* ------------------------------------------------------------------ */

function ContainerBlock({
  block,
  allBlocks,
  formState,
  patchState,
  recommendedState,
}: {
  block: InteractionBlock;
  allBlocks: InteractionBlock[];
  formState: Record<string, unknown>;
  patchState: (key: string, value: unknown) => void;
  recommendedState: Record<string, unknown>;
}) {
  const childBlocks = resolveChildren(block, allBlocks);
  const mode = (block.mode || "column").toLowerCase();
  const modeCls = mode === "row" ? " ric-container--row" : mode === "grid" ? " ric-container--grid" : "";

  return (
    <div className={`ric-block ric-container${modeCls}`}>
      {childBlocks.map((child) => (
        <BlockRenderer key={child.block_id} block={child} allBlocks={allBlocks} formState={formState} patchState={patchState} recommendedState={recommendedState} />
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Fallback                                                           */
/* ------------------------------------------------------------------ */

function FallbackBlock({ block }: { block: InteractionBlock }) {
  const visibleLabel = sanitizeVisibleText(block.label);
  const visibleDescription = sanitizeVisibleText(block.description);
  const visibleContent = sanitizeVisibleText(block.content);
  if (!visibleLabel && !visibleDescription && !visibleContent) return null;

  return (
    <div className="ric-block ric-preview">
      <div className="ric-preview__body">
        {visibleLabel && <div className="ric-preview__title">{visibleLabel}</div>}
        {visibleDescription && <div className="ric-preview__meta">{visibleDescription}</div>}
        {visibleContent && <div className="ric-preview__meta">{visibleContent}</div>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

function StatusBadge({ status }: { status: string }) {
  const visibleStatus = sanitizeVisibleText(status);
  if (!visibleStatus) {
    return null;
  }
  const s = visibleStatus.toLowerCase();
  const cls =
    s === "completed" || s === "done" || s === "success"
      ? "ric-badge--success"
      : s === "running" || s === "in_progress" || s === "executing"
        ? "ric-badge--running"
        : s === "failed" || s === "error"
          ? "ric-badge--error"
          : "ric-badge--pending";

  return <span className={`ric-badge ${cls}`}>{visibleStatus}</span>;
}

function resolveChildren(block: InteractionBlock, allBlocks: InteractionBlock[]): InteractionBlock[] {
  // Items take priority (inline child blocks)
  if (block.items && block.items.length > 0) {
    return block.items;
  }
  // Children IDs reference other blocks in the canvas
  if (block.children && block.children.length > 0) {
    const idSet = new Set(block.children);
    return allBlocks.filter((b) => idSet.has(b.block_id));
  }
  return [];
}

// Re-export types for compatibility
export type { InteractionOption, InteractionField };
