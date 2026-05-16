"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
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

type IrbVariant = "inline" | "dock";

interface ForgeIrbProps {
  canvas: ForgeIrbCanvas;
  variant?: IrbVariant;
  defaultExpanded?: boolean;
  onAction?: ForgeIrbActionHandler;
  onToggleExpanded?: () => void;
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const rows: string[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    const token = String(item ?? "").trim();
    if (!token || seen.has(token)) {
      continue;
    }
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
    selected_model_token: typeof record.selected_model_token === "string" ? record.selected_model_token : null,
    choices: Object.fromEntries(
      Object.entries(recordValue(record.choices)).map(([key, value]) => [
        key,
        Array.isArray(value) ? stringList(value) : String(value ?? ""),
      ]),
    ),
    toggles: Object.fromEntries(
      Object.entries(recordValue(record.toggles)).map(([key, value]) => [key, Boolean(value)]),
    ),
    configuration: recordValue(record.configuration),
    tool_approvals: Object.fromEntries(
      Object.entries(recordValue(record.tool_approvals)).map(([key, value]) => {
        const token = String(value ?? "pending");
        return [key, token === "approved" || token === "denied" ? token : "pending"];
      }),
    ),
    user_note: typeof record.user_note === "string" ? record.user_note : undefined,
  };
}

function mergeRecommendedState(current: ForgeIrbState, recommended: ForgeIrbState): ForgeIrbState {
  return normalizeIrbState({
    ...current,
    selected_file_refs: recommended.selected_file_refs.length ? recommended.selected_file_refs : current.selected_file_refs,
    selected_tool_ids: recommended.selected_tool_ids.length ? recommended.selected_tool_ids : current.selected_tool_ids,
    selected_runnable_file_refs: recommended.selected_runnable_file_refs.length
      ? recommended.selected_runnable_file_refs
      : current.selected_runnable_file_refs,
    selected_program_refs: recommended.selected_program_refs?.length ? recommended.selected_program_refs : current.selected_program_refs,
    selected_resource_ids: recommended.selected_resource_ids.length ? recommended.selected_resource_ids : current.selected_resource_ids,
    selected_model_token: recommended.selected_model_token ?? current.selected_model_token,
    choices: { ...current.choices, ...recommended.choices },
    toggles: { ...current.toggles, ...recommended.toggles },
    configuration: { ...current.configuration, ...recommended.configuration },
    tool_approvals: { ...current.tool_approvals, ...recommended.tool_approvals },
    user_note: recommended.user_note ?? current.user_note,
  });
}

function statusLabel(status: ForgeIrbStatus): string {
  if (status === "submitted") return "Submitting...";
  return titleCaseWords(status);
}

function canvasActionTruthEntries(canvas: ForgeIrbCanvas): TruthEntryLike[] {
  return canvas.blocks
    .filter((block) => block.block_type === "action_truth")
    .flatMap((block) => {
      const truthBlock = block as ForgeIrbActionTruthBlock;
      if (truthBlock.states?.length) {
        return truthBlock.states;
      }
      const metadataStates = Array.isArray(truthBlock.metadata?.states)
        ? (truthBlock.metadata.states as ActionTruthEntry[])
        : [];
      return metadataStates;
    });
}

function canvasWorkshopPhase(canvas: ForgeIrbCanvas): WorkshopPhaseId {
  return workshopPhaseForTruthEntries(canvasActionTruthEntries(canvas), canvas.status);
}

function kickerFor(canvas: ForgeIrbCanvas): string {
  return phaseLabel(canvasWorkshopPhase(canvas));
}

function subtitleFor(canvas: ForgeIrbCanvas): string {
  if (canvas.summary) return canvas.summary;
  if (canvas.status === "waiting") return "Ready to continue from the current turn.";
  if (canvas.status === "filled") return "Recommendations are staged for review before continuing.";
  if (canvas.status === "submitted") return "Cultivating the selected next step.";
  if (canvas.status === "continued") return "Turn proof is recorded and ready to continue.";
  if (canvas.status === "blocked") return "Verification found a boundary that needs your decision.";
  if (canvas.status === "paused") return "Continuation is paused. Resume or stop when ready.";
  if (canvas.status === "nonstop_active") return "Nonstop cultivation is active.";
  return "";
}

function resourceLocation(resource: ForgeIrbResource): string {
  if (resource.kind === "file") {
    return resource.file?.location || resource.open.file_id || resource.subtitle || "";
  }
  if (resource.kind === "runnable_file") {
    return resource.runnable_file?.location || resource.open.runnable_file_id || resource.subtitle || "";
  }
  if (resource.kind === "option") {
    return resource.option?.label || resource.subtitle || "";
  }
  return resource.tool?.name || resource.open.tool_id || resource.subtitle || "";
}

function resourceIcon(resource: ForgeIrbResource) {
  if (resource.kind === "tool") return <Wrench aria-hidden="true" size={14} />;
  if (resource.kind === "runnable_file") return <Play aria-hidden="true" size={14} />;
  if (resource.kind === "option") return <Settings aria-hidden="true" size={14} />;
  return <FileText aria-hidden="true" size={14} />;
}

function IrbWorkshopPhaseStrip({ active }: { active: WorkshopPhaseId }) {
  return (
    <div className="workshop-phase-strip irb__phase-strip" aria-label="Workshop progress">
      {WORKSHOP_PHASES.map((phase) => (
        <span
          className={`workshop-phase-strip__item${phase.id === active ? " workshop-phase-strip__item--active" : ""}`}
          key={phase.id}
        >
          {phase.label}
        </span>
      ))}
    </div>
  );
}

function defaultActions(canvas: ForgeIrbCanvas): ForgeIrbAction[] {
  if (canvas.actions.length > 0) {
    return canvas.actions;
  }
  if (canvas.status === "blocked") {
    return [
      { action_id: "action.approve_tools", action_type: "approve_tools", label: "Approve & continue", primary: true },
      { action_id: "action.deny_tools", action_type: "deny_tools", label: "Deny & stop" },
    ];
  }
  if (canvas.status === "waiting" || canvas.status === "filled") {
    return [
      { action_id: "action.fill_recommendations", action_type: "fill_with_recommendations", label: "Fill with Forge recommendations" },
      { action_id: "action.submit_continue", action_type: "submit_and_continue", label: "Submit & continue", primary: true },
    ];
  }
  return [];
}

function actionClass(action: ForgeIrbAction): string {
  const type = String(action.action_type || "").toLowerCase();
  if (type === "deny_tools" || type === "stop") return "irb-btn irb-btn--danger";
  if (type === "pause") return "irb-btn irb-btn--warning";
  if (type === "start_nonstop") return "irb-btn irb-btn--nonstop";
  if (type === "approve_tools" || action.primary || type === "submit_and_continue" || type === "continue" || type === "retry") {
    return "irb-btn irb-btn--primary";
  }
  return "irb-btn irb-btn--secondary";
}

function actionIcon(action: ForgeIrbAction) {
  const type = String(action.action_type || "").toLowerCase();
  if (type === "fill_with_recommendations") return <Sparkles aria-hidden="true" size={14} />;
  if (type === "approve_tools") return <Check aria-hidden="true" size={14} />;
  if (type === "deny_tools") return <X aria-hidden="true" size={14} />;
  if (type === "retry") return <RotateCcw aria-hidden="true" size={14} />;
  if (type === "pause") return <Pause aria-hidden="true" size={14} />;
  if (type === "stop") return <Square aria-hidden="true" size={14} />;
  if (type === "start_nonstop") return <Zap aria-hidden="true" size={14} />;
  if (type === "switch_agent_mode") return <RefreshCw aria-hidden="true" size={14} />;
  if (type === "verify") return <CheckCircle aria-hidden="true" size={14} />;
  if (type === "continue") return <Play aria-hidden="true" size={14} />;
  if (type === "create_tool" || type === "use_tool") return <Wrench aria-hidden="true" size={14} />;
  if (type === "search_store" || type === "adjust_capabilities") return <Settings aria-hidden="true" size={14} />;
  return <Send aria-hidden="true" size={14} />;
}

function applyChoiceValue(
  state: ForgeIrbState,
  block: ForgeIrbChooseBlock,
  optionValue: string,
): ForgeIrbState {
  const key = block.state_key || block.block_id;
  const currentValue = state.choices[key];
  const selection = block.selection === "multiple" ? "multiple" : "single";
  const nextChoices = { ...state.choices };
  if (selection === "multiple") {
    const currentList = Array.isArray(currentValue) ? currentValue.map(String) : [];
    nextChoices[key] = currentList.includes(optionValue)
      ? currentList.filter((item) => item !== optionValue)
      : [...currentList, optionValue];
  } else {
    nextChoices[key] = optionValue;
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
    ["choose", "toggle", "configuration", "tool_approval"].includes(String(block.block_type)),
  );
  return interactive.length === 1 && interactive[0]?.block_type === "tool_approval";
}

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
  const [state, setState] = useState<ForgeIrbState>(() => normalizeIrbState(canvas.state));
  const [expanded, setExpanded] = useState(
    defaultExpanded ?? (canvas.status === "waiting" || canvas.status === "blocked" || canvas.status === "filled"),
  );

  useEffect(() => {
    setState(normalizeIrbState(canvas.state));
    setExpanded(defaultExpanded ?? (canvas.status === "waiting" || canvas.status === "blocked" || canvas.status === "filled"));
  }, [canvas.irb_id, canvas.state, canvas.status, defaultExpanded]);

  const resourcesById = useMemo(
    () => new Map(canvas.resources.map((resource) => [resource.resource_id, resource])),
    [canvas.resources],
  );
  const actions = useMemo(() => defaultActions(canvas), [canvas]);
  const recommendedState = useMemo(() => normalizeIrbState(canvas.recommended_state), [canvas.recommended_state]);
  const compact = variant === "dock" || !expanded;
  const activePhase = useMemo(() => canvasWorkshopPhase(canvas), [canvas]);

  const handleResourceOpen = useCallback((resource: ForgeIrbResource) => {
    if (typeof window === "undefined") {
      return;
    }
    if (resource.kind === "file") {
      window.dispatchEvent(new CustomEvent(RIC_OPEN_FILE_EVENT, {
        detail: {
          path: resource.file?.location || resource.subtitle || resource.label,
          file_id: resource.file?.file_id || resource.open.file_id || resource.resource_id,
        },
      }));
      return;
    }
    if (resource.kind === "runnable_file") {
      window.dispatchEvent(new CustomEvent(RIC_RUN_PROGRAM_EVENT, {
        detail: {
          path: resource.runnable_file?.location || resource.subtitle || resource.label,
          program_id: resource.runnable_file?.runnable_file_id || resource.open.runnable_file_id || resource.resource_id,
          file_id: resource.runnable_file?.file_id || resource.open.file_id,
        },
      }));
      return;
    }
    if (resource.kind === "option") {
      setContextOpen(true);
      setResourceSubTab("tools");
      return;
    }
    setContextOpen(true);
    setResourceSubTab("tools");
  }, [setContextOpen, setResourceSubTab]);

  const handleAction = useCallback((action: ForgeIrbAction) => {
    const actionType = String(action.action_type || "").toLowerCase();
    const nextState = actionType === "fill_with_recommendations"
      ? mergeRecommendedState(state, recommendedState)
      : state;
    if (actionType === "fill_with_recommendations") {
      setState(nextState);
    }
    const approval = actionType === "approve_tools" || actionType === "deny_tools"
      ? {
          approved_tool_ids: Object.entries(nextState.tool_approvals)
            .filter(([, value]) => value === "approved")
            .map(([toolId]) => toolId),
          denied_tool_ids: Object.entries(nextState.tool_approvals)
            .filter(([, value]) => value === "denied")
            .map(([toolId]) => toolId),
        }
      : undefined;
    onAction?.(canvas, action, nextState, approval ? { approval } : undefined);
  }, [canvas, onAction, recommendedState, state]);

  const toggleExpanded = useCallback(() => {
    setExpanded((current) => !current);
    onToggleExpanded?.();
  }, [onToggleExpanded]);

  return (
    <section
      className={`irb irb--${variant} ${compact ? "irb--mini" : "irb--expanded"} irb--${canvas.status}`}
      data-irb-schema={canvas.schema}
    >
      <div className="irb__head">
        <div className="irb__headline">
          <span className="irb__kicker">
            <span className="irb__status-dot" aria-hidden="true" />
            {kickerFor(canvas)}
          </span>
          {canvas.title && canvas.title !== "Response choices" ? (
            <div className="irb__title-row">
              <strong className="irb__title">{canvas.title}</strong>
              <span className="irb__status-label">{statusLabel(canvas.status)}</span>
            </div>
          ) : null}
          {!compact ? <p className="irb__summary">{subtitleFor(canvas)}</p> : null}
        </div>
        <button className="irb-btn irb-btn--ghost" onClick={toggleExpanded} type="button">
          {compact ? <ChevronDown aria-hidden="true" size={14} /> : <ChevronUp aria-hidden="true" size={14} />}
          {compact ? "Details" : "Less"}
        </button>
      </div>
      <IrbWorkshopPhaseStrip active={activePhase} />

      {compact ? (
        <IrbResourceStrip resources={canvas.resources.slice(0, 5)} onOpen={handleResourceOpen} />
      ) : (
        <div className="irb__body">
          <div className="irb__blocks">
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
          <div className="irb__actions">
            {actions.map((action) => (
              <button
                className={actionClass(action)}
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
        </div>
      )}
    </section>
  );
}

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
      <div className={`irb-block irb-text irb-text--${block.tone || "neutral"}`}>
        {block.label ? <strong className="irb-block__label">{block.label}</strong> : null}
        <p>{block.text || block.description || ""}</p>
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
    const key = block.state_key || block.block_id;
    const value = state.choices[key];
    return (
      <div className="irb-block irb-choose">
        <IrbBlockHead block={block} />
        <div className="irb-choose__options">
          {(block.options || []).map((option) => {
            const optionValue = String(option.value ?? option.option_id);
            const selected = Array.isArray(value)
              ? value.map(String).includes(optionValue)
              : String(value ?? "") === optionValue;
            return (
              <button
                className={`irb-choose-btn${selected ? " irb-choose-btn--selected" : ""}`}
                disabled={Boolean(block.disabled || option.disabled)}
                key={option.option_id}
                onClick={() => onStateChange(applyChoiceValue(state, block, optionValue))}
                type="button"
              >
                {option.label}
              </button>
            );
          })}
        </div>
      </div>
    );
  }
  if (block.block_type === "toggle") {
    const key = block.state_key || block.block_id;
    const enabled = key in state.toggles ? Boolean(state.toggles[key]) : Boolean(block.default_value);
    return (
      <button
        className="irb-block irb-toggle"
        disabled={Boolean(block.disabled)}
        onClick={() =>
          onStateChange(normalizeIrbState({
            ...state,
            toggles: { ...state.toggles, [key]: !enabled },
          }))
        }
        type="button"
      >
        <span>
          <IrbBlockHead block={block} />
        </span>
        <span className={`irb-toggle__track${enabled ? " irb-toggle__track--on" : ""}`}>
          <span className={`irb-toggle__thumb${enabled ? " irb-toggle__thumb--on" : ""}`} />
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
  if (block.block_type === "action_truth") {
    return <IrbActionTruthBlock block={block as ForgeIrbActionTruthBlock} />;
  }
  if (block.block_type === "continuation") {
    return <IrbContinuationBlock block={block as ForgeIrbContinuationBlock} />;
  }
  if (block.block_type === "capability_resolution") {
    return <IrbCapabilityResolutionBlock block={block as ForgeIrbCapabilityResolutionBlock} />;
  }
  return null;
}

function IrbBlockHead({ block }: { block: { label?: string; description?: string } }) {
  return (
    <span className="irb-block__head">
      {block.label ? <strong className="irb-block__label">{block.label}</strong> : null}
      {block.description ? <span className="irb-block__desc">{block.description}</span> : null}
    </span>
  );
}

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
    .filter((resource): resource is ForgeIrbResource => Boolean(resource));
  const display = block.display || "chips";
  return (
    <div className={`irb-block irb-resource irb-resource--${display}`}>
      <IrbBlockHead block={block} />
      {resources.length > 0 ? (
        <div className={display === "cards" ? "irb-resource__cards" : "irb-resource__chips"}>
          {resources.map((resource) => display === "cards" ? (
            <IrbResourceCard key={resource.resource_id} resource={resource} onOpen={onOpenResource} />
          ) : (
            <IrbResourceChip key={resource.resource_id} resource={resource} onOpen={onOpenResource} />
          ))}
        </div>
      ) : (
        <p className="irb-block__desc">{block.empty_text || "No resources attached."}</p>
      )}
    </div>
  );
}

function IrbResourceStrip({
  resources,
  onOpen,
}: {
  resources: ForgeIrbResource[];
  onOpen: (resource: ForgeIrbResource) => void;
}) {
  if (resources.length === 0) {
    return null;
  }
  return (
    <div className="irb-resource__chips">
      {resources.map((resource) => (
        <IrbResourceChip key={resource.resource_id} resource={resource} onOpen={onOpen} />
      ))}
    </div>
  );
}

function IrbResourceChip({
  resource,
  onOpen,
}: {
  resource: ForgeIrbResource;
  onOpen: (resource: ForgeIrbResource) => void;
}) {
  return (
    <button
      className={`irb-chip irb-chip--${resource.kind} irb-chip--${resource.status}`}
      onClick={() => onOpen(resource)}
      title={resourceLocation(resource) || resource.label}
      type="button"
    >
      {resourceIcon(resource)}
      <span className="irb-chip__kind">{resourceKindLabel(resource.kind)}</span>
      <span>{resource.label}</span>
      <span className="irb-badge irb-badge--neutral">{resource.status}</span>
    </button>
  );
}

function IrbResourceCard({
  resource,
  onOpen,
}: {
  resource: ForgeIrbResource;
  onOpen: (resource: ForgeIrbResource) => void;
}) {
  return (
    <button className="irb-card" onClick={() => onOpen(resource)} type="button">
      <span className="irb-card__kind">{resource.kind.replace(/_/g, " ")}</span>
      <strong>{resource.label}</strong>
      <span className="irb-card__location">{resourceLocation(resource) || resource.subtitle || "-"}</span>
      {resource.description ? <span className="irb-card__desc">{resource.description}</span> : null}
    </button>
  );
}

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
    onStateChange(normalizeIrbState({
      ...state,
      configuration: {
        ...state.configuration,
        [field.field_id]: value,
      },
    }));
  };
  return (
    <div className="irb-block irb-config">
      <IrbBlockHead block={block} />
      <div className="irb-config__grid">
        {(block.fields || []).map((field) => {
          const value = field.field_id in state.configuration ? state.configuration[field.field_id] : field.value ?? "";
          const recommendationMatches = field.recommendation !== undefined && String(value ?? "") === String(field.recommendation ?? "");
          return (
            <label className={`irb-config-field${field.field_type === "multiline" ? " irb-config-field--wide" : ""}`} key={field.field_id}>
              <span>
                {field.label}
      {recommendationMatches ? <span className="irb-badge irb-badge--teal"><Sparkles aria-hidden="true" size={11} /> AI</span> : null}
              </span>
              <IrbFieldInput field={field} value={value} onChange={(nextValue) => updateField(field, nextValue)} />
            </label>
          );
        })}
      </div>
    </div>
  );
}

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
      <button className="irb-config-field__switch" onClick={() => onChange(!enabled)} type="button">
        <span className={`irb-toggle__track${enabled ? " irb-toggle__track--on" : ""}`}>
          <span className={`irb-toggle__thumb${enabled ? " irb-toggle__thumb--on" : ""}`} />
        </span>
      </button>
    );
  }
  if (field.field_type === "choice") {
    return (
      <select
        className="irb-config-field__input"
        onChange={(event) => onChange(event.target.value)}
        value={String(value ?? "")}
      >
        {(field.options || []).map((option) => (
          <option key={option.option_id} value={String(option.value ?? "")}>{option.label}</option>
        ))}
      </select>
    );
  }
  if (field.field_type === "multiline") {
    return (
      <textarea
        className="irb-config-field__input"
        onChange={(event) => onChange(event.target.value)}
        placeholder={field.placeholder || ""}
        rows={3}
        value={String(value ?? "")}
      />
    );
  }
  return (
    <input
      className="irb-config-field__input"
      onChange={(event) => onChange(field.field_type === "number" ? Number(event.target.value) : event.target.value)}
      placeholder={field.placeholder || ""}
      type={field.field_type === "number" ? "number" : "text"}
      value={String(value ?? "")}
    />
  );
}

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
  const toolIds = (block.tools || []).map((tool) => tool.tool_id).filter(Boolean);
  return (
    <div className="irb-block irb-approval">
      <div className="irb-approval__title">
        <Shield aria-hidden="true" size={16} />
        <IrbBlockHead block={{ label: block.label || "Tools require approval", description: block.policy?.reason || block.description }} />
      </div>
      <div className="irb-approval__list">
        {(block.tools || []).map((tool) => {
          const status = state.tool_approvals[tool.tool_id] || tool.status || "pending";
          return (
            <div className="irb-approval__item" key={tool.tool_id}>
              <div>
                <strong>{tool.label || tool.tool_id}</strong>
                <span>{tool.reason}</span>
              </div>
              <div className="irb-approval__controls">
                <span className={`irb-badge irb-badge--${tool.risk === "low" ? "teal" : tool.risk === "medium" ? "amber" : "danger"}`}>{tool.risk}</span>
                <button
                  aria-pressed={status === "approved"}
                  className="irb-btn irb-btn--teal"
                  onClick={() => onStateChange(setToolApprovalState(state, [tool.tool_id], "approved"))}
                  type="button"
                >
                  Approve
                </button>
                <button
                  aria-pressed={status === "denied"}
                  className="irb-btn irb-btn--danger"
                  onClick={() => onStateChange(setToolApprovalState(state, [tool.tool_id], "denied"))}
                  type="button"
                >
                  Deny
                </button>
              </div>
            </div>
          );
        })}
      </div>
      {showBlockApprovalButtons && toolIds.length > 1 ? (
        <div className="irb-approval__bulk">
          <button className="irb-btn irb-btn--teal" onClick={() => onStateChange(setToolApprovalState(state, toolIds, "approved"))} type="button">
            Approve all
          </button>
          <button className="irb-btn irb-btn--danger" onClick={() => onStateChange(setToolApprovalState(state, toolIds, "denied"))} type="button">
            Deny all
          </button>
        </div>
      ) : null}
    </div>
  );
}

function truthStateTone(state: string): "teal" | "amber" | "danger" | "neutral" {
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

function IrbActionTruthBlock({ block }: { block: ForgeIrbActionTruthBlock }) {
  const [detailExpanded, setDetailExpanded] = useState(false);
  const metadataSummary = typeof block.metadata?.summary === "string" ? block.metadata.summary : "";
  const metadataDetail = typeof block.metadata?.detail === "string" ? block.metadata.detail : "";
  const summary = block.summary || block.description || metadataSummary || metadataDetail || "";
  const detail = block.detail || metadataDetail || "";
  const states: ActionTruthEntry[] = block.states || (Array.isArray(block.metadata?.states) ? block.metadata.states as ActionTruthEntry[] : []);
  const dominantState = dominantTruthState(states);

  return (
    <div className="irb-block irb-action-truth">
      <div className="irb-action-truth__summary">
        <span className={`irb-action-truth__icon irb-action-truth__icon--${truthStateTone(dominantState)}`}>
          <TruthStateGlyph state={dominantState} />
        </span>
        <span className="irb-action-truth__text">{summary || "Turn completed."}</span>
        {(states.length > 0 || detail) ? (
          <button
            className="irb-action-truth__toggle"
            onClick={() => setDetailExpanded((prev) => !prev)}
            type="button"
          >
            {detailExpanded ? (
              <><ChevronUp aria-hidden="true" size={12} /> Less</>
            ) : (
              <><Info aria-hidden="true" size={12} /> Proof details</>
            )}
          </button>
        ) : null}
      </div>
      {detailExpanded ? (
        <div className="irb-action-truth__detail">
          {states.length > 0 ? (
            <div className="irb-action-truth__entries">
              {states.map((entry, idx) => (
                <div className={`irb-action-truth__entry irb-action-truth__entry--${entry.state}`} key={idx}>
                  <span className={`irb-action-truth__entry-icon irb-action-truth__icon--${truthStateTone(entry.state)}`}>
                    <TruthStateGlyph state={entry.state} />
                  </span>
                  <span className="irb-action-truth__entry-state">
                    {truthStateMicroLabel(entry.state)}
                    <em>{truthStateLabel(entry.state)}</em>
                  </span>
                  <span className="irb-action-truth__entry-label">{truthEntryLabel(entry)}</span>
                  {truthEntryDetail(entry) ? (
                    <span className="irb-action-truth__entry-detail">{truthEntryDetail(entry)}</span>
                  ) : null}
                </div>
              ))}
            </div>
          ) : null}
          {detail ? (
            <pre className="irb-action-truth__technical">{detail}</pre>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function capabilityStatusLabel(status: string): string {
  if (!status) return "checked";
  return status.replace(/_/g, " ");
}

function IrbCapabilityResolutionBlock({ block }: { block: ForgeIrbCapabilityResolutionBlock }) {
  const metadata = recordValue(block.metadata);
  const status = String(metadata.status || "").trim();
  const capability = String(metadata.capability_needed || metadata.capability || "").trim();
  const resolutionPath = String(metadata.resolution_path || "").trim();
  const matchedToolIds = stringList(metadata.matched_tool_ids);
  const suggestions = Array.isArray(metadata.suggestions)
    ? metadata.suggestions
        .map((item) => recordValue(item).description)
        .map((item) => String(item || "").trim())
        .filter(Boolean)
    : [];

  return (
    <div className={`irb-block irb-capability irb-capability--${status || "checked"}`}>
      <div className="irb-capability__title">
        <Wrench aria-hidden="true" size={15} />
        <IrbBlockHead block={block} />
      </div>
      <div className="irb-capability__meta">
        {capability ? <span className="irb-badge irb-badge--neutral">{capability}</span> : null}
        {status ? <span className="irb-badge irb-badge--amber">{capabilityStatusLabel(status)}</span> : null}
        {resolutionPath ? <span className="irb-badge irb-badge--neutral">{resolutionPath.replace(/_/g, " ")}</span> : null}
      </div>
      {matchedToolIds.length > 0 ? (
        <div className="irb-capability__list">
          {matchedToolIds.map((toolId) => (
            <span key={toolId}>{toolId}</span>
          ))}
        </div>
      ) : null}
      {suggestions.length > 0 ? (
        <div className="irb-capability__list">
          {suggestions.map((suggestion) => (
            <span key={suggestion}>{suggestion}</span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function continuationModeLabel(mode: string): string {
  switch (mode) {
    case "reply_once": return "Reply once";
    case "continue_to_checkpoint": return "Continue to checkpoint";
    case "continue_until_blocked": return "Continue until blocked";
    case "continue_until_objective_complete": return "Continue until complete";
    case "nonstop": return "Nonstop";
    default: return mode.replace(/_/g, " ");
  }
}

function controlPolicyLabel(policy: string): string {
  if (policy === "forge_chooses") return "Forge Chooses";
  if (policy === "i_choose") return "I Choose";
  return policy.replace(/_/g, " ");
}

function IrbContinuationBlock({ block }: { block: ForgeIrbContinuationBlock }) {
  const mode = block.continuation_mode || block.metadata?.continuation_mode as string || "reply_once";
  const policy = block.control_policy || block.metadata?.control_policy as string || "forge_chooses";
  const isNonstop = block.is_nonstop_active || block.metadata?.is_nonstop_active as boolean || false;

  return (
    <div className={`irb-block irb-continuation${isNonstop ? " irb-continuation--nonstop" : ""}`}>
      <div className="irb-continuation__row">
        <span className="irb-continuation__label">Run Policy</span>
        <span className={`irb-badge ${mode === "nonstop" || isNonstop ? "irb-badge--amber" : "irb-badge--neutral"}`}>
          {isNonstop ? <><Zap aria-hidden="true" size={12} /> Nonstop</> : continuationModeLabel(mode)}
        </span>
      </div>
      <div className="irb-continuation__row">
        <span className="irb-continuation__label">Decision</span>
        <span className="irb-badge irb-badge--neutral">
          {controlPolicyLabel(policy)}
        </span>
      </div>
    </div>
  );
}
