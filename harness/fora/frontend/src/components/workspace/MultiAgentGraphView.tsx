"use client";

import { useCallback } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Circle,
  Clock,
  FileText,
  GitBranch,
  PlayCircle,
  ShieldCheck,
  Wrench,
  XCircle,
} from "lucide-react";

import type {
  MultiAgentGuildPreset,
  MultiAgentNode,
  MultiAgentResource,
  MultiAgentRunGraph,
} from "@/types/multiAgentGraph";

import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
} from "./WorkspaceEventContexts";
import { useWorkspaceState } from "./WorkspaceStateContext";
import {
  WORKSHOP_PHASES,
  resourceKindLabel,
  truthEntriesFromRecord,
  truthEntryDetail,
  truthEntryLabel,
  truthStateLabel,
  truthStateMicroLabel,
  truthSummaryFromRecord,
  workshopPhaseForTruthEntries,
  type WorkshopPhaseId,
} from "./workshopPresentation";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function firstString(...values: unknown[]): string {
  for (const value of values) {
    const token = stringValue(value);
    if (token) {
      return token;
    }
  }
  return "";
}

function titleCase(value: string): string {
  return value
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function statusTone(status: string): "good" | "warn" | "bad" | "live" | "muted" {
  const token = status.trim().toLowerCase();
  if (["complete", "completed", "done", "success", "succeeded"].includes(token)) {
    return "good";
  }
  if (["active", "running", "allocating", "waiting_for_children", "synthesizing", "verifying"].includes(token)) {
    return "live";
  }
  if (["blocked", "budget_exhausted", "waiting", "noop"].includes(token)) {
    return "warn";
  }
  if (["failed", "error", "cancelled", "canceled"].includes(token)) {
    return "bad";
  }
  return "muted";
}

function StatusIcon({ status }: { status: string }) {
  const tone = statusTone(status);
  if (tone === "good") {
    return <CheckCircle2 aria-hidden="true" size={14} strokeWidth={2.25} />;
  }
  if (tone === "bad") {
    return <XCircle aria-hidden="true" size={14} strokeWidth={2.25} />;
  }
  if (tone === "warn") {
    return <AlertTriangle aria-hidden="true" size={14} strokeWidth={2.25} />;
  }
  if (tone === "live") {
    return <Clock aria-hidden="true" size={14} strokeWidth={2.25} />;
  }
  return <Circle aria-hidden="true" size={14} strokeWidth={2.25} />;
}

function StatusBadge({ status }: { status: string }) {
  const label = titleCase(status || "pending");
  return (
    <span className={`multi-agent-graph__status multi-agent-graph__status--${statusTone(status)}`}>
      <StatusIcon status={status} />
      <span>{label}</span>
    </span>
  );
}

function NodeMeta({ node }: { node: MultiAgentNode }) {
  return (
    <div className="multi-agent-graph__meta">
      {node.model_token ? (
        <span title="Model">
          <Bot aria-hidden="true" size={13} strokeWidth={2.25} />
          {node.model_token}
        </span>
      ) : null}
      <span title="Scope">
        <ShieldCheck aria-hidden="true" size={13} strokeWidth={2.25} />
        {titleCase(node.access_scope || "project")} / {titleCase(node.memory_scope || "conversation")}
      </span>
      {node.model_selection_source ? <span>{titleCase(node.model_selection_source)}</span> : null}
    </div>
  );
}

function listTruthy(values: string[]): string[] {
  return values.map((value) => value.trim()).filter(Boolean);
}

function ResourceIcon({ kind }: { kind: string }) {
  const token = kind.trim().toLowerCase();
  if (token === "tool" || token === "tool_output") {
    return <Wrench aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  if (token === "runnable_file") {
    return <PlayCircle aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  if (token === "verification") {
    return <ShieldCheck aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  return <FileText aria-hidden="true" size={13} strokeWidth={2.25} />;
}

function resourceFileId(resource: MultiAgentResource): string {
  return firstString(
    resource.open?.file_id,
    resource.file?.file_id,
    resource.metadata?.file_id,
    resource.resource_id,
  );
}

function resourcePath(resource: MultiAgentResource): string {
  return firstString(
    resource.open?.path,
    resource.file?.location,
    resource.file?.path,
    resource.metadata?.location,
    resource.subtitle,
    resource.label,
  );
}

function resourceProgramId(resource: MultiAgentResource): string {
  return firstString(
    resource.open?.runnable_file_id,
    resource.runnable_file?.runnable_file_id,
    resource.metadata?.runnable_file_id,
    resource.resource_id,
  );
}

function resourceProgramPath(resource: MultiAgentResource): string {
  return firstString(
    resource.runnable_file?.location,
    resource.runnable_file?.path,
    resource.open?.path,
    resource.subtitle,
    resource.label,
  );
}

function resourceOpensPanel(resource: MultiAgentResource): boolean {
  const token = resource.kind.trim().toLowerCase();
  return token === "tool" || token === "tool_output" || token === "option";
}

function ResourceChip({
  resource,
  onOpen,
}: {
  resource: MultiAgentResource;
  onOpen: (resource: MultiAgentResource) => void;
}) {
  const opensFile = Boolean(resourceFileId(resource) || resourcePath(resource));
  const opensProgram = resource.kind === "runnable_file" && Boolean(resourceProgramId(resource) || resourceProgramPath(resource));
  const interactive = opensFile || opensProgram || resourceOpensPanel(resource);
  const content = (
    <>
      <ResourceIcon kind={resource.kind} />
      <span className="multi-agent-graph__resource-kind">{resourceKindLabel(resource.kind)}</span>
      <span>{resource.label}</span>
      {resource.status ? <em>{titleCase(resource.status)}</em> : null}
    </>
  );

  if (!interactive) {
    return <span className="multi-agent-graph__resource">{content}</span>;
  }

  return (
    <button
      className="multi-agent-graph__resource multi-agent-graph__resource--button"
      onClick={() => onOpen(resource)}
      type="button"
    >
      {content}
    </button>
  );
}

function NodeResources({
  node,
  onOpen,
}: {
  node: MultiAgentNode;
  onOpen: (resource: MultiAgentResource) => void;
}) {
  const output = node.output;
  if (!output) {
    return null;
  }
  const resources = [
    ...output.artifacts,
    ...output.patches,
    ...output.reports,
    ...output.verification_results,
    ...output.tool_outputs,
  ];
  if (resources.length === 0) {
    return null;
  }
  return (
    <div className="multi-agent-graph__resources">
      {resources.map((resource, index) => (
        <ResourceChip
          key={`${node.agent_id}-${resource.resource_id}-${index}`}
          onOpen={onOpen}
          resource={resource}
        />
      ))}
    </div>
  );
}

function ActionTruthDetails({
  actionTruth,
  label,
}: {
  actionTruth: Record<string, unknown>;
  label: string;
}) {
  const states = truthEntriesFromRecord(actionTruth);
  const summary = truthSummaryFromRecord(actionTruth);
  const rows = Object.entries(actionTruth).filter(([key, value]) => {
    if (key === "states") {
      return false;
    }
    if (value === null || value === undefined) {
      return false;
    }
    if (typeof value === "string") {
      return value.trim().length > 0;
    }
    if (Array.isArray(value)) {
      return value.length > 0;
    }
    if (isRecord(value)) {
      return Object.keys(value).length > 0;
    }
    return true;
  });
  if (states.length === 0 && rows.length === 0 && !summary) {
    return null;
  }
  return (
    <details className="multi-agent-graph__truth">
      <summary>
        <span>{label}</span>
        {summary ? <em>{summary}</em> : null}
      </summary>
      {states.length > 0 ? (
        <dl className="multi-agent-graph__truth-states">
          {states.map((state, index) => (
            <div className="multi-agent-graph__truth-state" key={`${state.state}-${index}`}>
              <dt>
                {truthStateMicroLabel(state.state)}
                <em>{truthStateLabel(state.state)}</em>
              </dt>
              <dd>
                <span>{truthEntryLabel(state)}</span>
                {truthEntryDetail(state) ? <small>{truthEntryDetail(state)}</small> : null}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {rows.length > 0 ? (
        <dl>
          {rows.map(([key, value]) => (
            <div key={key}>
              <dt>{titleCase(key)}</dt>
              <dd>{typeof value === "string" ? value : JSON.stringify(value)}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </details>
  );
}

function WorkshopPhaseStrip({ active }: { active: WorkshopPhaseId }) {
  return (
    <div className="workshop-phase-strip multi-agent-graph__phase-strip" aria-label="Multi Agent workshop progress">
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

function GuildPresetRow({ preset }: { preset: MultiAgentGuildPreset }) {
  return (
    <div className="multi-agent-graph__preset">
      <div>
        <strong>{preset.heading}</strong>
        {preset.model_token ? <span>{preset.model_token}</span> : null}
      </div>
      {preset.guidance ? <p>{preset.guidance}</p> : null}
    </div>
  );
}

function OwnerNode({
  node,
  childCount,
}: {
  node: MultiAgentNode;
  childCount: number;
}) {
  return (
    <section className="multi-agent-graph__owner" aria-label="Multi Agent owner">
      <div className="multi-agent-graph__node-heading">
        <span className="multi-agent-graph__node-icon">
          <Bot aria-hidden="true" size={15} strokeWidth={2.25} />
        </span>
        <div>
          <span className="multi-agent-graph__eyebrow">Owner</span>
          <h4>{node.heading || "Owner Agent"}</h4>
        </div>
        <StatusBadge status={node.status} />
      </div>
      <p className="multi-agent-graph__task">{node.task || "Own the request, allocate child work, then synthesize the final result."}</p>
      <NodeMeta node={node} />
      <div className="multi-agent-graph__mini-stat">
        <GitBranch aria-hidden="true" size={14} strokeWidth={2.25} />
        <span>{childCount} child {childCount === 1 ? "agent" : "agents"}</span>
      </div>
    </section>
  );
}

function ChildNode({
  node,
  onOpenResource,
}: {
  node: MultiAgentNode;
  onOpenResource: (resource: MultiAgentResource) => void;
}) {
  const output = node.output;
  const expectedOutput = node.input?.expected_output;
  const terminalReason = output?.blocked_reason || output?.failed_reason || output?.noop_reasoning || "";
  return (
    <article className="multi-agent-graph__child">
      <div className="multi-agent-graph__node-heading">
        <span className="multi-agent-graph__node-icon">
          <GitBranch aria-hidden="true" size={15} strokeWidth={2.25} />
        </span>
        <div>
          <span className="multi-agent-graph__eyebrow">{titleCase(node.role || "child")}</span>
          <h4>{node.heading || "Child Agent"}</h4>
        </div>
        <StatusBadge status={node.status} />
      </div>
      <p className="multi-agent-graph__task">{node.input?.bounded_task || node.task || "Bounded child task"}</p>
      {node.assignment_reason ? <p className="multi-agent-graph__reason">{node.assignment_reason}</p> : null}
      <NodeMeta node={node} />
      {expectedOutput ? (
        <p className="multi-agent-graph__expectation">
          <strong>{titleCase(expectedOutput.kind)}</strong>
          {expectedOutput.description ? `: ${expectedOutput.description}` : ""}
        </p>
      ) : null}
      {output?.summary ? <p className="multi-agent-graph__summary">{output.summary}</p> : null}
      {terminalReason ? <p className="multi-agent-graph__terminal">{terminalReason}</p> : null}
      {output?.next_recommendation ? <p className="multi-agent-graph__next">{output.next_recommendation}</p> : null}
      <NodeResources node={node} onOpen={onOpenResource} />
      <ActionTruthDetails actionTruth={node.action_truth} label="Child proof" />
      {output?.action_truth ? <ActionTruthDetails actionTruth={output.action_truth} label="Output proof" /> : null}
    </article>
  );
}

function SynthesisSection({ graph }: { graph: MultiAgentRunGraph }) {
  const synthesis = graph.synthesis;
  if (!synthesis) {
    return null;
  }
  const accepted = listTruthy(synthesis.accepted_outputs);
  const rejected = listTruthy(synthesis.rejected_outputs);
  const blocked = listTruthy(synthesis.blocked_paths);
  const failed = listTruthy(synthesis.failed_paths);
  const unverified = listTruthy(synthesis.unverified_claims);
  const hasLists = accepted.length > 0 || rejected.length > 0 || blocked.length > 0 || failed.length > 0 || unverified.length > 0;

  return (
    <section className="multi-agent-graph__synthesis" aria-label="Parent synthesis">
      <div className="multi-agent-graph__section-title">
        <CheckCircle2 aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Parent Synthesis</h4>
      </div>
      {synthesis.summary ? <p>{synthesis.summary}</p> : null}
      {synthesis.user_visible_result ? <p className="multi-agent-graph__summary">{synthesis.user_visible_result}</p> : null}
      {hasLists ? (
        <div className="multi-agent-graph__synthesis-grid">
          {accepted.length > 0 ? <SynthesisList label="Accepted" rows={accepted} /> : null}
          {unverified.length > 0 ? <SynthesisList label="Unverified" rows={unverified} /> : null}
          {blocked.length > 0 ? <SynthesisList label="Blocked" rows={blocked} /> : null}
          {failed.length > 0 ? <SynthesisList label="Failed" rows={failed} /> : null}
          {rejected.length > 0 ? <SynthesisList label="Rejected" rows={rejected} /> : null}
        </div>
      ) : null}
      {synthesis.next_recommendation ? <p className="multi-agent-graph__next">{synthesis.next_recommendation}</p> : null}
    </section>
  );
}

function SynthesisList({ label, rows }: { label: string; rows: string[] }) {
  return (
    <div>
      <strong>{label}</strong>
      <ul>
        {rows.map((row, index) => (
          <li key={`${label}-${index}`}>{row}</li>
        ))}
      </ul>
    </div>
  );
}

export function MultiAgentGraphView({ graph }: { graph: MultiAgentRunGraph }) {
  const { setContextOpen, setResourceSubTab } = useWorkspaceState();
  const activePhase = workshopPhaseForTruthEntries(truthEntriesFromRecord(graph.action_truth), graph.status);

  const handleOpenResource = useCallback((resource: MultiAgentResource) => {
    if (typeof window === "undefined") {
      return;
    }
    if (resource.kind === "runnable_file") {
      window.dispatchEvent(new CustomEvent(RIC_RUN_PROGRAM_EVENT, {
        detail: {
          path: resourceProgramPath(resource),
          program_id: resourceProgramId(resource),
          file_id: resourceFileId(resource),
        },
      }));
      return;
    }
    if (resource.kind === "file" || resource.kind === "artifact" || resource.kind === "patch" || resource.kind === "report") {
      window.dispatchEvent(new CustomEvent(RIC_OPEN_FILE_EVENT, {
        detail: {
          path: resourcePath(resource),
          file_id: resourceFileId(resource),
        },
      }));
      return;
    }
    setContextOpen(true);
    setResourceSubTab("tools");
  }, [setContextOpen, setResourceSubTab]);

  return (
    <div className="multi-agent-graph" aria-label="Multi Agent run graph">
      <header className="multi-agent-graph__header">
        <div>
          <span className="multi-agent-graph__eyebrow">Multi Agent</span>
          <h3>{graph.run_id ? `Run ${graph.run_id}` : "Run Graph"}</h3>
        </div>
        <StatusBadge status={graph.status} />
      </header>
      <WorkshopPhaseStrip active={activePhase} />

      <OwnerNode childCount={graph.children.length} node={graph.owner_agent} />

      {graph.children.length > 0 ? (
        <section className="multi-agent-graph__children" aria-label="Child agents">
          <div className="multi-agent-graph__section-title">
            <GitBranch aria-hidden="true" size={15} strokeWidth={2.25} />
            <h4>Child Agents</h4>
          </div>
          <div className="multi-agent-graph__child-list">
            {graph.children.map((child, index) => (
              <ChildNode
                key={`${child.agent_id || child.input?.child_task_id || "child"}-${index}`}
                node={child}
                onOpenResource={handleOpenResource}
              />
            ))}
          </div>
        </section>
      ) : (
        <p className="multi-agent-graph__empty">No child agents were allocated for this run.</p>
      )}

      <SynthesisSection graph={graph} />

      {graph.response_resources.length > 0 ? (
        <section className="multi-agent-graph__resource-section" aria-label="Response resources">
          <div className="multi-agent-graph__section-title">
            <FileText aria-hidden="true" size={15} strokeWidth={2.25} />
            <h4>Response Resources</h4>
          </div>
          <div className="multi-agent-graph__resources">
            {graph.response_resources.map((resource, index) => (
              <ResourceChip
                key={`${resource.resource_id}-${index}`}
                onOpen={handleOpenResource}
                resource={resource}
              />
            ))}
          </div>
        </section>
      ) : null}

      {graph.guild_presets.length > 0 ? (
        <section className="multi-agent-graph__presets" aria-label="Guild presets">
          <div className="multi-agent-graph__section-title">
            <Bot aria-hidden="true" size={15} strokeWidth={2.25} />
            <h4>Guild Presets</h4>
          </div>
          {graph.guild_presets.map((preset) => (
            <GuildPresetRow key={preset.preset_id} preset={preset} />
          ))}
        </section>
      ) : null}

      <ActionTruthDetails actionTruth={graph.action_truth} label="Graph proof" />
    </div>
  );
}
