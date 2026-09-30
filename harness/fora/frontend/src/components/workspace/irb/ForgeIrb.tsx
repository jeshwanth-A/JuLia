"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  CheckCircle,
  ChevronDown,
  ChevronUp,
  FileText,
  Info,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  Settings,
  Shield,
  ShieldCheck,
  ShieldX,
  Sparkles,
  Square,
  Wrench,
  X,
  Zap,
} from "lucide-react";

import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
} from "../WorkspaceEventContexts";
import { useWorkspaceState } from "../WorkspaceStateContext";
import {
  WORKSHOP_PHASES,
  dominantTruthState,
  phaseLabel,
  resourceKindLabel,
  titleCaseWords,
  truthEntryDetail,
  truthEntryLabel,
  truthStateLabel,
  truthStateMicroLabel,
  workshopPhaseForTruthEntries,
  type TruthEntryLike,
  type WorkshopPhaseId,
} from "../workshopPresentation";
import type {
  ActionTruthEntry,
  ForgeIrbAction,
  ForgeIrbActionHandler,
  ForgeIrbActionTruthBlock,
  ForgeIrbBlock,
  ForgeIrbCapabilityResolutionBlock,
  ForgeIrbCanvas,
  ForgeIrbChooseBlock,
  ForgeIrbConfigurationBlock,
  ForgeIrbContinuationBlock,
  ForgeIrbField,
  ForgeIrbResource,
  ForgeIrbResourceBlock,
  ForgeIrbState,
  ForgeIrbStatus,
  ForgeIrbToggleBlock,
  ForgeIrbToolApprovalBlock,
} from "@/types/forgeIrb";
import { normalizeForgeIrbCanvas } from "@/types/forgeIrb";

/* ═══════════════════════════════════════════════════════════════════
 * Types
 * ═══════════════════════════════════════════════════════════════════ */

type IrbVariant = "inline" | "dock";

interface ForgeIrbProps {
  canvas: ForgeIrbCanvas;
  variant?: IrbVariant;
  defaultExpanded?: boolean;
  onAction?: ForgeIrbActionHandler;
  onToggleExpanded?: () => void;
}

/* ═══════════════════════════════════════════════════════════════════
 * Internal helpers
 * ═══════════════════════════════════════════════════════════════════ */

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const rows: string[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    const token = String(item ?? "").trim();
    if (!token || seen.has(token)) continue;
    seen.add(token);
    rows.push(token);
  }
  return rows;
}

function recordValue(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function normalizeIrbState(value: unknown): ForgeIrbState {
  const record = recordValue(value);
  return {
    selected_file_refs: stringList(record.selected_file_refs),
    selected_tool_ids: stringList(record.selected_tool_ids),
    selected_runnable_file_refs: stringList(record.selected_runnable_file_refs),
    selected_program_refs: stringList(record.selected_program_refs),
    selected_resource_ids: stringList(record.selected_resource_ids),
    selected_model_token:
      typeof record.selected_model_token === "string"
        ? record.selected_model_token
        : null,
    choices: Object.fromEntries(
      Object.entries(recordValue(record.choices)).map(([key, value]) => [
        key,
        Array.isArray(value) ? stringList(value) : String(value ?? ""),
      ]),
    ),
    toggles: Object.fromEntries(
      Object.entries(recordValue(record.toggles)).map(([key, value]) => [
        key,
        Boolean(value),
      ]),
    ),
    configuration: recordValue(record.configuration),
    tool_approvals: Object.fromEntries(
      Object.entries(recordValue(record.tool_approvals)).map(([key, value]) => {
        const token = String(value ?? "pending");
        return [
          key,
          token === "approved" || token === "denied" ? token : "pending",
        ];
      }),
    ),
    user_note:
      typeof record.user_note === "string" ? record.user_note : undefined,
  };
}

function leafStateKey(
  stateKey: string | null | undefined,
  fallback: string,
): string {
  const raw = String(stateKey || fallback || "").trim();
  if (!raw) return fallback;
  if (
    raw.startsWith("choices.") ||
    raw.startsWith("toggles.") ||
    raw.startsWith("configuration.")
  ) {
    return raw.split(".").slice(1).join(".") || fallback;
  }
  return raw;
}

function mergeRecommendedState(
  current: ForgeIrbState,
  recommended: ForgeIrbState,
): ForgeIrbState {
  const nextChoices = { ...current.choices };
  for (const [key, value] of Object.entries(recommended.choices || {})) {
    const leaf = leafStateKey(
      key.startsWith("choices.") ? key : `choices.${key}`,
      key,
    );
    nextChoices[leaf] = value as string | string[];
    if (key.includes(".")) nextChoices[key] = value as string | string[];
  }
  const nextToggles = { ...current.toggles };
  for (const [key, value] of Object.entries(recommended.toggles || {})) {
    const leaf = leafStateKey(
      key.startsWith("toggles.") ? key : `toggles.${key}`,
      key,
    );
    nextToggles[leaf] = Boolean(value);
    if (key.includes(".")) nextToggles[key] = Boolean(value);
  }
  return normalizeIrbState({
    ...current,
    selected_file_refs: recommended.selected_file_refs.length
      ? recommended.selected_file_refs
      : current.selected_file_refs,
    selected_tool_ids: recommended.selected_tool_ids.length
      ? recommended.selected_tool_ids
      : current.selected_tool_ids,
    selected_runnable_file_refs: recommended.selected_runnable_file_refs.length
      ? recommended.selected_runnable_file_refs
      : current.selected_runnable_file_refs,
    selected_program_refs: recommended.selected_program_refs?.length
      ? recommended.selected_program_refs
      : current.selected_program_refs,
    selected_resource_ids: recommended.selected_resource_ids.length
      ? recommended.selected_resource_ids
      : current.selected_resource_ids,
    selected_model_token:
      recommended.selected_model_token ?? current.selected_model_token,
    choices: nextChoices,
    toggles: nextToggles,
    configuration: { ...current.configuration, ...recommended.configuration },
    tool_approvals: {
      ...current.tool_approvals,
      ...recommended.tool_approvals,
    },
    user_note: recommended.user_note ?? current.user_note,
  });
}

/* ─── Status helpers ─── */

type StatusTone = "live" | "success" | "warning" | "danger" | "muted";

function statusTone(status: ForgeIrbStatus): StatusTone {
  if (status === "waiting" || status === "open") return "warning";
  if (status === "blocked") return "danger";
  if (status === "submitted" || status === "continued") return "success";
  if (status === "paused") return "muted";
  return "live";
}

function statusLabel(status: ForgeIrbStatus): string {
  if (status === "auto_submitted") return "Auto-sent";
  if (status === "submitted") return "Sent";
  if (status === "waiting" || status === "open") return "Waiting";
  if (status === "filled") return "Ready";
  if (status === "continued") return "Done";
  if (status === "blocked") return "Blocked";
  if (status === "paused") return "Paused";
  return titleCaseWords(status);
}

function sequenceLabel(canvas: ForgeIrbCanvas): string {
  const n =
    (canvas as ForgeIrbCanvas & { sequence?: number }).sequence ||
    (canvas as ForgeIrbCanvas & { session_index?: number }).session_index ||
    0;
  return n > 0 ? `Decision #${n}` : "Decision";
}

function subtitleFor(canvas: ForgeIrbCanvas): string {
  if (canvas.summary) return canvas.summary;
  if (
    canvas.mode === "i_choose" &&
    ["waiting", "open", "filled"].includes(canvas.status)
  ) {
    return "Make your selections below, or use JuLia's recommendations.";
  }
  if (canvas.status === "auto_submitted") {
    return "JuLia applied defaults — you can still adjust and resubmit.";
  }
  if (canvas.status === "submitted" || canvas.status === "continued") {
    return "Choices submitted. You can revise and resubmit.";
  }
  if (canvas.status === "blocked") return "Your approval is needed to proceed.";
  if (canvas.status === "paused") return "Execution paused.";
  return "";
}

function hasRecommendations(recommended: ForgeIrbState): boolean {
  return Boolean(
    Object.keys(recommended.choices || {}).length ||
      Object.keys(recommended.toggles || {}).length ||
      Object.keys(recommended.configuration || {}).length ||
      recommended.selected_tool_ids?.length ||
      recommended.selected_file_refs?.length,
  );
}

/* ─── Resource helpers ─── */

function resourceLocation(resource: ForgeIrbResource): string {
  if (resource.kind === "file") {
    return (
      resource.file?.location ||
      resource.open.file_id ||
      resource.subtitle ||
      ""
    );
  }
  if (resource.kind === "runnable_file") {
    return (
      resource.runnable_file?.location ||
      resource.open.runnable_file_id ||
      resource.subtitle ||
      ""
    );
  }
  if (resource.kind === "option") {
    return resource.option?.label || resource.subtitle || "";
  }
  return (
    resource.tool?.name || resource.open.tool_id || resource.subtitle || ""
  );
}

function resourceIcon(resource: ForgeIrbResource) {
  if (resource.kind === "tool")
    return <Wrench aria-hidden="true" size={13} />;
  if (resource.kind === "runnable_file")
    return <Play aria-hidden="true" size={13} />;
  if (resource.kind === "option")
    return <Settings aria-hidden="true" size={13} />;
  return <FileText aria-hidden="true" size={13} />;
}

/* ─── Action helpers ─── */

function defaultActions(canvas: ForgeIrbCanvas): ForgeIrbAction[] {
  const cleaned = (canvas.actions || []).filter((action) => {
    const type = String(action.action_type || "").toLowerCase();
    return !["start_nonstop", "pause", "stop", "switch_agent_mode"].includes(
      type,
    );
  });
  if (cleaned.length > 0) {
    return cleaned.map((action) => {
      if (
        String(action.action_type || "").toLowerCase() ===
        "fill_with_recommendations"
      ) {
        return { ...action, label: "Apply AI Recommendations" };
      }
      return action;
    });
  }
  if (canvas.status === "blocked") {
    return [
      {
        action_id: "action.approve_tools",
        action_type: "approve_tools",
        label: "Approve & Continue",
        primary: true,
      },
      {
        action_id: "action.deny_tools",
        action_type: "deny_tools",
        label: "Deny & Stop",
      },
    ];
  }
  if (
    ["waiting", "open", "filled", "auto_submitted", "submitted", "continued"].includes(canvas.status)
  ) {
    const alreadySent = ["auto_submitted", "submitted", "continued"].includes(
      canvas.status,
    );
    return [
      {
        action_id: "action.fill_recommendations",
        action_type: "fill_with_recommendations",
        label: "Apply AI Recommendations",
      },
      {
        action_id: "action.submit_continue",
        action_type: "submit_and_continue",
        label: alreadySent ? "Resubmit" : "Submit & continue",
        primary: true,
      },
    ];
  }
  return [];
}

type ActionTone = "primary" | "secondary" | "danger" | "warning" | "ghost" | "ai";

function actionTone(action: ForgeIrbAction): ActionTone {
  const type = String(action.action_type || "").toLowerCase();
  if (type === "deny_tools" || type === "stop") return "danger";
  if (type === "pause") return "warning";
  if (type === "fill_with_recommendations") return "ai";
  if (
    type === "approve_tools" ||
    action.primary ||
    type === "submit_and_continue" ||
    type === "continue" ||
    type === "retry"
  ) {
    return "primary";
  }
  return "secondary";
}

function actionIcon(action: ForgeIrbAction) {
  const type = String(action.action_type || "").toLowerCase();
  if (type === "fill_with_recommendations")
    return <Sparkles aria-hidden="true" size={14} />;
  if (type === "approve_tools")
    return <ShieldCheck aria-hidden="true" size={14} />;
  if (type === "deny_tools")
    return <ShieldX aria-hidden="true" size={14} />;
  if (type === "retry")
    return <RotateCcw aria-hidden="true" size={14} />;
  if (type === "pause") return <Pause aria-hidden="true" size={14} />;
  if (type === "stop") return <Square aria-hidden="true" size={14} />;
  if (type === "start_nonstop")
    return <Zap aria-hidden="true" size={14} />;
  if (type === "switch_agent_mode")
    return <RefreshCw aria-hidden="true" size={14} />;
  if (type === "verify")
    return <CheckCircle aria-hidden="true" size={14} />;
  if (type === "continue")
    return <Play aria-hidden="true" size={14} />;
  if (type === "create_tool" || type === "use_tool")
    return <Wrench aria-hidden="true" size={14} />;
  if (type === "search_store" || type === "adjust_capabilities")
    return <Settings aria-hidden="true" size={14} />;
  return <Send aria-hidden="true" size={14} />;
}

/* ─── Choice state helpers ─── */

function choiceValueFromState(
  state: ForgeIrbState,
  block: ForgeIrbChooseBlock,
): string | string[] | undefined {
  const leaf = leafStateKey(block.state_key, block.block_id);
  const full = block.state_key || block.block_id;
  return (
    state.choices[leaf] ?? state.choices[full] ?? state.choices[block.block_id]
  );
}

function applyChoiceValue(
  state: ForgeIrbState,
  block: ForgeIrbChooseBlock,
  optionValue: string,
): ForgeIrbState {
  const leaf = leafStateKey(block.state_key, block.block_id);
  const currentValue = choiceValueFromState(state, block);
  const selection = block.selection === "multiple" ? "multiple" : "single";
  const nextChoices = { ...state.choices };
  if (selection === "multiple") {
    const currentList = Array.isArray(currentValue)
      ? currentValue.map(String)
      : [];
    nextChoices[leaf] = currentList.includes(optionValue)
      ? currentList.filter((item) => item !== optionValue)
      : [...currentList, optionValue];
  } else {
    nextChoices[leaf] = optionValue;
  }
  return normalizeIrbState({ ...state, choices: nextChoices });
}

function setToolApprovalState(
  state: ForgeIrbState,
  toolIds: string[],
  value: "approved" | "denied" | "pending",
): ForgeIrbState {
  const next = { ...state.tool_approvals };
  toolIds.forEach((toolId) => {
    next[toolId] = value;
  });
  return normalizeIrbState({ ...state, tool_approvals: next });
}

function isToolApprovalOnly(blocks: ForgeIrbBlock[]): boolean {
  const interactive = blocks.filter((block) =>
    ["choose", "toggle", "configuration", "tool_approval"].includes(
      String(block.block_type),
    ),
  );
  return (
    interactive.length === 1 && interactive[0]?.block_type === "tool_approval"
  );
}

/* ═══════════════════════════════════════════════════════════════════
 * Main component
 * ═══════════════════════════════════════════════════════════════════ */

export function ForgeIrb({
  canvas: rawCanvas,
  variant = "inline",
  defaultExpanded,
  onAction,
  onToggleExpanded,
}: ForgeIrbProps) {
  const canvas = useMemo(
    () => normalizeForgeIrbCanvas(rawCanvas) ?? rawCanvas,
    [rawCanvas],
  );
  const { setContextOpen, setResourceSubTab } = useWorkspaceState();
  const [state, setState] = useState<ForgeIrbState>(() =>
    normalizeIrbState(canvas.state),
  );
  const [expanded, setExpanded] = useState(
    defaultExpanded ??
      ["waiting", "open", "blocked", "filled", "auto_submitted"].includes(
        canvas.status,
      ),
  );

  useEffect(() => {
    setState(normalizeIrbState(canvas.state));
    setExpanded(
      defaultExpanded ??
        ["waiting", "open", "blocked", "filled", "auto_submitted"].includes(
          canvas.status,
        ),
    );
  }, [canvas.irb_id, canvas.state, canvas.status, defaultExpanded]);

  const resourcesById = useMemo(
    () =>
      new Map(canvas.resources.map((resource) => [resource.resource_id, resource])),
    [canvas.resources],
  );
  const recommendedState = useMemo(
    () => normalizeIrbState(canvas.recommended_state),
    [canvas.recommended_state],
  );
  const actions = useMemo(() => {
    return defaultActions(canvas).map((action) => {
      if (
        String(action.action_type || "").toLowerCase() !==
        "fill_with_recommendations"
      ) {
        return action;
      }
      return {
        ...action,
        label: "Apply AI Recommendations",
        disabled:
          Boolean(action.disabled) || !hasRecommendations(recommendedState),
      };
    });
  }, [canvas, recommendedState]);

  const tone = statusTone(canvas.status);
  const seq = sequenceLabel(canvas);
  const modeLabel =
    canvas.mode === "i_choose" ? "Your call" : "JuLia decides";

  const handleResourceOpen = useCallback(
    (resource: ForgeIrbResource) => {
      if (typeof window === "undefined") return;
      if (resource.kind === "file") {
        window.dispatchEvent(
          new CustomEvent(RIC_OPEN_FILE_EVENT, {
            detail: {
              path:
                resource.file?.location ||
                resource.subtitle ||
                resource.label,
              file_id:
                resource.file?.file_id ||
                resource.open.file_id ||
                resource.resource_id,
            },
          }),
        );
        return;
      }
      if (resource.kind === "runnable_file") {
        window.dispatchEvent(
          new CustomEvent(RIC_RUN_PROGRAM_EVENT, {
            detail: {
              path:
                resource.runnable_file?.location ||
                resource.subtitle ||
                resource.label,
              program_id:
                resource.runnable_file?.runnable_file_id ||
                resource.open.runnable_file_id ||
                resource.resource_id,
              file_id:
                resource.runnable_file?.file_id || resource.open.file_id,
            },
          }),
        );
        return;
      }
      if (resource.kind === "option") {
        setContextOpen(true);
        setResourceSubTab("tools");
        return;
      }
      setContextOpen(true);
      setResourceSubTab("tools");
    },
    [setContextOpen, setResourceSubTab],
  );

  const handleAction = useCallback(
    (action: ForgeIrbAction) => {
      const actionType = String(action.action_type || "").toLowerCase();
      if (actionType === "fill_with_recommendations") {
        setState((current) =>
          mergeRecommendedState(current, recommendedState),
        );
        return;
      }
      const nextState = state;
      const approval =
        actionType === "approve_tools" || actionType === "deny_tools"
          ? {
              approved_tool_ids: Object.entries(nextState.tool_approvals)
                .filter(([, value]) => value === "approved")
                .map(([toolId]) => toolId),
              denied_tool_ids: Object.entries(nextState.tool_approvals)
                .filter(([, value]) => value === "denied")
                .map(([toolId]) => toolId),
            }
          : undefined;
      onAction?.(
        canvas,
        action,
        nextState,
        approval ? { approval } : undefined,
      );
    },
    [canvas, onAction, recommendedState, state],
  );

  const toggleExpanded = useCallback(() => {
    setExpanded((current) => !current);
    onToggleExpanded?.();
  }, [onToggleExpanded]);

  const compact = variant === "dock" || !expanded;
  const subtitle = subtitleFor(canvas);

  /* ─── Render ─── */

  return (
    <section
      aria-label={seq}
      className={`irb2 irb2--${variant} irb2--${tone} ${compact ? "irb2--compact" : "irb2--open"}`}
      data-irb-schema={canvas.schema}
      data-irb-sequence={
        (canvas as { sequence?: number }).sequence || undefined
      }
    >
      {/* Accent glow line */}
      <div className="irb2__glow" aria-hidden="true" />

      {/* Header */}
      <div className="irb2__header" onClick={toggleExpanded}>
        <div className="irb2__header-left">
          <span className={`irb2__pulse irb2__pulse--${tone}`} aria-hidden="true" />
          <div className="irb2__header-info">
            <div className="irb2__title-row">
              {(() => {
                const raw = (canvas.title || "").trim();
                const hasCustomTitle = raw && raw !== "IRB" && raw !== "Response choices" && raw !== "Decision" && raw !== seq;
                if (hasCustomTitle) {
                  return (
                    <>
                      <span className="irb2__seq">{seq}</span>
                      <span className="irb2__seq-sep" aria-hidden="true">·</span>
                      <span className="irb2__custom-title">{raw}</span>
                    </>
                  );
                }
                return <span className="irb2__seq">{seq}</span>;
              })()}
              <span className={`irb2__status-badge irb2__status-badge--${tone}`}>
                {statusLabel(canvas.status)}
              </span>
              <span className="irb2__mode-badge">{modeLabel}</span>
            </div>
            {!compact && subtitle ? (
              <p className="irb2__subtitle">{subtitle}</p>
            ) : null}
          </div>
        </div>
        <button
          aria-expanded={!compact}
          className="irb2__toggle-btn"
          onClick={(e) => {
            e.stopPropagation();
            toggleExpanded();
          }}
          type="button"
        >
          {compact ? (
            <>
              <ChevronDown aria-hidden="true" size={14} />
              <span className="irb2__toggle-text">Details</span>
            </>
          ) : (
            <>
              <ChevronUp aria-hidden="true" size={14} />
              <span className="irb2__toggle-text">Less</span>
            </>
          )}
        </button>
      </div>

      {/* Compact: show resource strip */}
      {compact && canvas.resources.length > 0 ? (
        <div className="irb2__resource-strip">
          {canvas.resources.slice(0, 5).map((resource) => (
            <IrbResourceChip
              key={resource.resource_id}
              resource={resource}
              onOpen={handleResourceOpen}
            />
          ))}
        </div>
      ) : null}

      {/* Expanded body */}
      {!compact ? (
        <div className="irb2__body">
          {/* Blocks */}
          <div className="irb2__blocks">
            {canvas.blocks.map((block) => (
              <IrbBlockRenderer
                block={block}
                key={block.block_id}
                resourcesById={resourcesById}
                state={state}
                showBlockApprovalButtons={!isToolApprovalOnly(canvas.blocks)}
                onOpenResource={handleResourceOpen}
                onStateChange={setState}
              />
            ))}
          </div>

          {/* Actions */}
          {actions.length > 0 ? (
            <div className="irb2__actions">
              {actions.map((action) => (
                <button
                  className={`irb2__action-btn irb2__action-btn--${actionTone(action)}`}
                  disabled={Boolean(action.disabled)}
                  key={action.action_id || action.label}
                  onClick={() => handleAction(action)}
                  type="button"
                >
                  {actionIcon(action)}
                  <span>{action.label || action.action_type}</span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

/* ═══════════════════════════════════════════════════════════════════
 * Block Renderer
 * ═══════════════════════════════════════════════════════════════════ */

function IrbBlockRenderer({
  block,
  resourcesById,
  state,
  showBlockApprovalButtons,
  onOpenResource,
  onStateChange,
}: {
  block: ForgeIrbBlock;
  resourcesById: Map<string, ForgeIrbResource>;
  state: ForgeIrbState;
  showBlockApprovalButtons: boolean;
  onOpenResource: (resource: ForgeIrbResource) => void;
  onStateChange: (state: ForgeIrbState) => void;
}) {
  if (block.block_type === "text") {
    return (
      <div
        className={`irb2__block irb2__text-block irb2__text-block--${block.tone || "neutral"}`}
      >
        {block.label ? (
          <strong className="irb2__block-label">{block.label}</strong>
        ) : null}
        <p className="irb2__text-content">
          {block.text || block.description || ""}
        </p>
      </div>
    );
  }

  if (block.block_type === "resource") {
    return (
      <IrbResourceBlock
        block={block}
        resourcesById={resourcesById}
        onOpenResource={onOpenResource}
      />
    );
  }

  if (block.block_type === "choose") {
    const value = choiceValueFromState(state, block);
    return (
      <div className="irb2__block irb2__choose-block">
        <IrbBlockHead block={block} />
        <div
          aria-label={block.label || undefined}
          className="irb2__choose-grid"
          role={block.selection === "multiple" ? "group" : "radiogroup"}
        >
          {(block.options || []).map((option) => {
            const optionValue = String(option.value ?? option.option_id);
            const selected = Array.isArray(value)
              ? value.map(String).includes(optionValue)
              : String(value ?? "") === optionValue;
            return (
              <button
                aria-checked={selected}
                className={`irb2__choose-option ${selected ? "irb2__choose-option--selected" : ""}`}
                disabled={Boolean(block.disabled || option.disabled)}
                key={option.option_id}
                onClick={() =>
                  onStateChange(applyChoiceValue(state, block, optionValue))
                }
                role={block.selection === "multiple" ? "checkbox" : "radio"}
                type="button"
              >
                <span className="irb2__choose-check" aria-hidden="true">
                  {selected ? <Check size={12} /> : null}
                </span>
                <span className="irb2__choose-content">
                  <span className="irb2__choose-label">{option.label}</span>
                  {option.description ? (
                    <span className="irb2__choose-desc">
                      {option.description}
                    </span>
                  ) : null}
                </span>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  if (block.block_type === "toggle") {
    const leaf = leafStateKey(block.state_key, block.block_id);
    const full = block.state_key || block.block_id;
    const hasValue =
      leaf in state.toggles ||
      full in state.toggles ||
      block.block_id in state.toggles;
    const enabled = hasValue
      ? Boolean(
          state.toggles[leaf] ??
            state.toggles[full] ??
            state.toggles[block.block_id],
        )
      : Boolean(block.default_value ?? block.recommendation);
    const key = leaf;
    return (
      <button
        aria-checked={enabled}
        className="irb2__block irb2__toggle-block"
        disabled={Boolean(block.disabled)}
        role="switch"
        onClick={() =>
          onStateChange(
            normalizeIrbState({
              ...state,
              toggles: { ...state.toggles, [key]: !enabled },
            }),
          )
        }
        type="button"
      >
        <span className="irb2__toggle-info">
          <IrbBlockHead block={block} />
        </span>
        <span
          className={`irb2__switch ${enabled ? "irb2__switch--on" : ""}`}
        >
          <span className="irb2__switch-thumb" />
        </span>
      </button>
    );
  }

  if (block.block_type === "configuration") {
    return (
      <IrbConfigurationBlock
        block={block}
        state={state}
        onStateChange={onStateChange}
      />
    );
  }

  if (block.block_type === "tool_approval") {
    return (
      <IrbApprovalBlock
        block={block}
        state={state}
        showBlockApprovalButtons={showBlockApprovalButtons}
        onStateChange={onStateChange}
      />
    );
  }

  // Theater blocks never render
  if (
    block.block_type === "action_truth" ||
    block.block_type === "continuation" ||
    block.block_type === "capability_resolution"
  ) {
    return null;
  }

  return null;
}

/* ─── Block head ─── */

function IrbBlockHead({
  block,
}: {
  block: { label?: string; description?: string };
}) {
  return (
    <span className="irb2__block-head">
      {block.label ? (
        <strong className="irb2__block-label">{block.label}</strong>
      ) : null}
      {block.description ? (
        <span className="irb2__block-desc">{block.description}</span>
      ) : null}
    </span>
  );
}

/* ─── Resource blocks ─── */

function IrbResourceBlock({
  block,
  resourcesById,
  onOpenResource,
}: {
  block: ForgeIrbResourceBlock;
  resourcesById: Map<string, ForgeIrbResource>;
  onOpenResource: (resource: ForgeIrbResource) => void;
}) {
  const resources = (block.resource_ids || [])
    .map((resourceId) => resourcesById.get(resourceId))
    .filter(
      (resource): resource is ForgeIrbResource => Boolean(resource),
    );
  const display = block.display || "chips";
  return (
    <div className={`irb2__block irb2__resource-block irb2__resource-block--${display}`}>
      <IrbBlockHead block={block} />
      {resources.length > 0 ? (
        <div
          className={
            display === "cards"
              ? "irb2__resource-cards"
              : "irb2__resource-chips"
          }
        >
          {resources.map((resource) =>
            display === "cards" ? (
              <IrbResourceCard
                key={resource.resource_id}
                resource={resource}
                onOpen={onOpenResource}
              />
            ) : (
              <IrbResourceChip
                key={resource.resource_id}
                resource={resource}
                onOpen={onOpenResource}
              />
            ),
          )}
        </div>
      ) : (
        <p className="irb2__block-desc">
          {block.empty_text || "No resources attached."}
        </p>
      )}
    </div>
  );
}

/* ─── Resource chip ─── */

function IrbResourceChip({
  resource,
  onOpen,
}: {
  resource: ForgeIrbResource;
  onOpen: (resource: ForgeIrbResource) => void;
}) {
  const isBad = ["missing", "blocked", "failed"].includes(resource.status);
  return (
    <button
      className={`irb2__chip ${isBad ? "irb2__chip--error" : ""}`}
      onClick={() => onOpen(resource)}
      title={resourceLocation(resource) || resource.label}
      type="button"
    >
      <span className="irb2__chip-icon">{resourceIcon(resource)}</span>
      <span className="irb2__chip-label">{resource.label}</span>
      <span className={`irb2__chip-status irb2__chip-status--${resource.status}`}>
        {resource.status}
      </span>
    </button>
  );
}

/* ─── Resource card ─── */

function IrbResourceCard({
  resource,
  onOpen,
}: {
  resource: ForgeIrbResource;
  onOpen: (resource: ForgeIrbResource) => void;
}) {
  return (
    <button
      className="irb2__resource-card"
      onClick={() => onOpen(resource)}
      type="button"
    >
      <span className="irb2__resource-card-kind">
        {resource.kind.replace(/_/g, " ")}
      </span>
      <strong className="irb2__resource-card-name">{resource.label}</strong>
      <span className="irb2__resource-card-loc">
        {resourceLocation(resource) || resource.subtitle || "—"}
      </span>
      {resource.description ? (
        <span className="irb2__resource-card-desc">
          {resource.description}
        </span>
      ) : null}
    </button>
  );
}

/* ─── Configuration block ─── */

function IrbConfigurationBlock({
  block,
  state,
  onStateChange,
}: {
  block: ForgeIrbConfigurationBlock;
  state: ForgeIrbState;
  onStateChange: (state: ForgeIrbState) => void;
}) {
  const updateField = (field: ForgeIrbField, value: unknown) => {
    onStateChange(
      normalizeIrbState({
        ...state,
        configuration: {
          ...state.configuration,
          [field.field_id]: value,
        },
      }),
    );
  };
  return (
    <div className="irb2__block irb2__config-block">
      <IrbBlockHead block={block} />
      <div className="irb2__config-grid">
        {(block.fields || []).map((field) => {
          const value =
            field.field_id in state.configuration
              ? state.configuration[field.field_id]
              : field.value ?? "";
          const isAiRecommended =
            field.recommendation !== undefined &&
            String(value ?? "") === String(field.recommendation ?? "");
          return (
            <label
              className={`irb2__config-field ${field.field_type === "multiline" ? "irb2__config-field--wide" : ""}`}
              key={field.field_id}
            >
              <span className="irb2__config-field-label">
                {field.label}
                {isAiRecommended ? (
                  <span className="irb2__ai-badge">
                    <Sparkles aria-hidden="true" size={10} /> AI
                  </span>
                ) : null}
              </span>
              <IrbFieldInput
                field={field}
                value={value}
                onChange={(nextValue) => updateField(field, nextValue)}
              />
            </label>
          );
        })}
      </div>
    </div>
  );
}

/* ─── Field input ─── */

function IrbFieldInput({
  field,
  value,
  onChange,
}: {
  field: ForgeIrbField;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  if (field.field_type === "boolean") {
    const enabled = Boolean(value);
    return (
      <button
        aria-checked={enabled}
        className="irb2__config-switch"
        onClick={() => onChange(!enabled)}
        role="switch"
        type="button"
      >
        <span
          className={`irb2__switch ${enabled ? "irb2__switch--on" : ""}`}
        >
          <span className="irb2__switch-thumb" />
        </span>
      </button>
    );
  }
  if (field.field_type === "choice") {
    return (
      <select
        className="irb2__field-input"
        onChange={(event) => onChange(event.target.value)}
        value={String(value ?? "")}
      >
        {(field.options || []).map((option) => (
          <option key={option.option_id} value={String(option.value ?? "")}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }
  if (field.field_type === "multiline") {
    return (
      <textarea
        className="irb2__field-input irb2__field-input--textarea"
        onChange={(event) => onChange(event.target.value)}
        placeholder={field.placeholder || ""}
        rows={3}
        value={String(value ?? "")}
      />
    );
  }
  return (
    <input
      className="irb2__field-input"
      onChange={(event) =>
        onChange(
          field.field_type === "number"
            ? Number(event.target.value)
            : event.target.value,
        )
      }
      placeholder={field.placeholder || ""}
      type={field.field_type === "number" ? "number" : "text"}
      value={String(value ?? "")}
    />
  );
}

/* ─── Approval block ─── */

function IrbApprovalBlock({
  block,
  state,
  showBlockApprovalButtons,
  onStateChange,
}: {
  block: ForgeIrbToolApprovalBlock;
  state: ForgeIrbState;
  showBlockApprovalButtons: boolean;
  onStateChange: (state: ForgeIrbState) => void;
}) {
  const toolIds = (block.tools || [])
    .map((tool) => tool.tool_id)
    .filter(Boolean);
  return (
    <div className="irb2__block irb2__approval-block">
      <div className="irb2__approval-header">
        <Shield aria-hidden="true" size={16} />
        <IrbBlockHead
          block={{
            label: block.label || "Tools require approval",
            description:
              block.policy?.reason || block.description,
          }}
        />
      </div>

      <div className="irb2__approval-list">
        {(block.tools || []).map((tool) => {
          const status =
            state.tool_approvals[tool.tool_id] ||
            tool.status ||
            "pending";
          return (
            <div
              className={`irb2__approval-item irb2__approval-item--${status}`}
              key={tool.tool_id}
            >
              <div className="irb2__approval-item-info">
                <strong>{tool.label || tool.tool_id}</strong>
                <span className="irb2__approval-item-reason">
                  {tool.reason}
                </span>
              </div>
              <div className="irb2__approval-item-actions">
                <span
                  className={`irb2__risk-badge irb2__risk-badge--${tool.risk}`}
                >
                  {tool.risk}
                </span>
                <button
                  aria-pressed={status === "approved"}
                  className={`irb2__approval-btn irb2__approval-btn--approve ${status === "approved" ? "irb2__approval-btn--active" : ""}`}
                  onClick={() =>
                    onStateChange(
                      setToolApprovalState(
                        state,
                        [tool.tool_id],
                        "approved",
                      ),
                    )
                  }
                  type="button"
                >
                  <Check aria-hidden="true" size={12} /> Approve
                </button>
                <button
                  aria-pressed={status === "denied"}
                  className={`irb2__approval-btn irb2__approval-btn--deny ${status === "denied" ? "irb2__approval-btn--active" : ""}`}
                  onClick={() =>
                    onStateChange(
                      setToolApprovalState(
                        state,
                        [tool.tool_id],
                        "denied",
                      ),
                    )
                  }
                  type="button"
                >
                  <X aria-hidden="true" size={12} /> Deny
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {showBlockApprovalButtons && toolIds.length > 1 ? (
        <div className="irb2__approval-bulk">
          <button
            className="irb2__action-btn irb2__action-btn--primary"
            onClick={() =>
              onStateChange(
                setToolApprovalState(state, toolIds, "approved"),
              )
            }
            type="button"
          >
            <ShieldCheck size={14} /> Approve all
          </button>
          <button
            className="irb2__action-btn irb2__action-btn--danger"
            onClick={() =>
              onStateChange(
                setToolApprovalState(state, toolIds, "denied"),
              )
            }
            type="button"
          >
            <ShieldX size={14} /> Deny all
          </button>
        </div>
      ) : null}
    </div>
  );
}

/* ═══════════════════════════════════════════════════════════════════
 * Action Truth Block (exported for MessageRenderer)
 * ═══════════════════════════════════════════════════════════════════ */

function truthStateTone(
  state: string,
): "teal" | "amber" | "danger" | "neutral" {
  switch (state) {
    case "verified":
      return "teal";
    case "changed":
    case "attempted":
    case "next":
      return "amber";
    case "failed":
    case "blocked":
      return "danger";
    default:
      return "neutral";
  }
}

function TruthStateGlyph({ state }: { state: string }) {
  const size = 14;
  switch (state) {
    case "verified":
      return <CheckCircle aria-hidden="true" size={size} />;
    case "changed":
      return <Wrench aria-hidden="true" size={size} />;
    case "attempted":
      return <RefreshCw aria-hidden="true" size={size} />;
    case "failed":
    case "blocked":
      return <Shield aria-hidden="true" size={size} />;
    case "next":
      return <Send aria-hidden="true" size={size} />;
    default:
      return <FileText aria-hidden="true" size={size} />;
  }
}

function IrbActionTruthBlock({
  block,
}: {
  block: ForgeIrbActionTruthBlock;
}) {
  const [detailExpanded, setDetailExpanded] = useState(false);
  const metadataSummary =
    typeof block.metadata?.summary === "string"
      ? block.metadata.summary
      : "";
  const metadataDetail =
    typeof block.metadata?.detail === "string" ? block.metadata.detail : "";
  const summary =
    block.summary || block.description || metadataSummary || metadataDetail || "";
  const detail = block.detail || metadataDetail || "";
  const states: ActionTruthEntry[] =
    block.states ||
    (Array.isArray(block.metadata?.states)
      ? (block.metadata.states as ActionTruthEntry[])
      : []);
  const dominantState = dominantTruthState(states);

  return (
    <div className="irb2__block irb2__truth-block">
      <div className="irb2__truth-summary">
        <span
          className={`irb2__truth-icon irb2__truth-icon--${truthStateTone(dominantState)}`}
        >
          <TruthStateGlyph state={dominantState} />
        </span>
        <span className="irb2__truth-text">
          {summary || "Turn completed."}
        </span>
        {states.length > 0 || detail ? (
          <button
            className="irb2__truth-toggle"
            onClick={() => setDetailExpanded((prev) => !prev)}
            type="button"
          >
            {detailExpanded ? (
              <>
                <ChevronUp aria-hidden="true" size={12} /> Less
              </>
            ) : (
              <>
                <Info aria-hidden="true" size={12} /> Details
              </>
            )}
          </button>
        ) : null}
      </div>
      {detailExpanded ? (
        <div className="irb2__truth-detail">
          {states.length > 0 ? (
            <div className="irb2__truth-entries">
              {states.map((entry, idx) => (
                <div
                  className={`irb2__truth-entry irb2__truth-entry--${entry.state}`}
                  key={idx}
                >
                  <span
                    className={`irb2__truth-entry-icon irb2__truth-icon--${truthStateTone(entry.state)}`}
                  >
                    <TruthStateGlyph state={entry.state} />
                  </span>
                  <span className="irb2__truth-entry-state">
                    {truthStateMicroLabel(entry.state)}
                    <em>{truthStateLabel(entry.state)}</em>
                  </span>
                  <span className="irb2__truth-entry-label">
                    {truthEntryLabel(entry)}
                  </span>
                  {truthEntryDetail(entry) ? (
                    <span className="irb2__truth-entry-detail">
                      {truthEntryDetail(entry)}
                    </span>
                  ) : null}
                </div>
              ))}
            </div>
          ) : null}
          {detail ? (
            <pre className="irb2__truth-technical">{detail}</pre>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/* ─── Capability Resolution Block ─── */

function capabilityStatusLabel(status: string): string {
  if (!status) return "checked";
  return status.replace(/_/g, " ");
}

function IrbCapabilityResolutionBlock({
  block,
}: {
  block: ForgeIrbCapabilityResolutionBlock;
}) {
  const metadata = recordValue(block.metadata);
  const status = String(metadata.status || "").trim();
  const capability = String(
    metadata.capability_needed || metadata.capability || "",
  ).trim();
  const resolutionPath = String(metadata.resolution_path || "").trim();
  const matchedToolIds = stringList(metadata.matched_tool_ids);
  const suggestions = Array.isArray(metadata.suggestions)
    ? metadata.suggestions
        .map((item) => recordValue(item).description)
        .map((item) => String(item || "").trim())
        .filter(Boolean)
    : [];

  return (
    <div
      className={`irb2__block irb2__capability-block irb2__capability-block--${status || "checked"}`}
    >
      <div className="irb2__capability-title">
        <Wrench aria-hidden="true" size={15} />
        <IrbBlockHead block={block} />
      </div>
      <div className="irb2__capability-meta">
        {capability ? (
          <span className="irb2__chip-status">{capability}</span>
        ) : null}
        {status ? (
          <span className="irb2__chip-status irb2__chip-status--running">
            {capabilityStatusLabel(status)}
          </span>
        ) : null}
        {resolutionPath ? (
          <span className="irb2__chip-status">
            {resolutionPath.replace(/_/g, " ")}
          </span>
        ) : null}
      </div>
      {matchedToolIds.length > 0 ? (
        <div className="irb2__capability-list">
          {matchedToolIds.map((toolId) => (
            <span key={toolId}>{toolId}</span>
          ))}
        </div>
      ) : null}
      {suggestions.length > 0 ? (
        <div className="irb2__capability-list">
          {suggestions.map((suggestion) => (
            <span key={suggestion}>{suggestion}</span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/* ─── Continuation Block ─── */

function continuationModeLabel(mode: string): string {
  switch (mode) {
    case "reply_once":
      return "Reply once";
    case "continue_to_checkpoint":
      return "Continue to checkpoint";
    case "continue_until_blocked":
      return "Continue until blocked";
    case "continue_until_objective_complete":
      return "Continue until complete";
    case "nonstop":
      return "Nonstop";
    default:
      return mode.replace(/_/g, " ");
  }
}

function controlPolicyLabel(policy: string): string {
  if (policy === "forge_chooses") return "JuLia Decides";
  if (policy === "i_choose") return "You Decide";
  return policy.replace(/_/g, " ");
}

function IrbContinuationBlock({
  block,
}: {
  block: ForgeIrbContinuationBlock;
}) {
  const mode =
    block.continuation_mode ||
    (block.metadata?.continuation_mode as string) ||
    "reply_once";
  const policy =
    block.control_policy ||
    (block.metadata?.control_policy as string) ||
    "forge_chooses";
  const isNonstop =
    block.is_nonstop_active ||
    (block.metadata?.is_nonstop_active as boolean) ||
    false;

  return (
    <div
      className={`irb2__block irb2__continuation-block ${isNonstop ? "irb2__continuation-block--nonstop" : ""}`}
    >
      <div className="irb2__continuation-row">
        <span className="irb2__continuation-label">Run Policy</span>
        <span
          className={`irb2__chip-status ${mode === "nonstop" || isNonstop ? "irb2__chip-status--running" : ""}`}
        >
          {isNonstop ? (
            <>
              <Zap aria-hidden="true" size={12} /> Nonstop
            </>
          ) : (
            continuationModeLabel(mode)
          )}
        </span>
      </div>
      <div className="irb2__continuation-row">
        <span className="irb2__continuation-label">Decision</span>
        <span className="irb2__chip-status">
          {controlPolicyLabel(policy)}
        </span>
      </div>
    </div>
  );
}
