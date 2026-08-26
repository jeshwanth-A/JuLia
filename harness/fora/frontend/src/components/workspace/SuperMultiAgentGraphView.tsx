"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Circle,
  Clock,
  FileText,
  GitBranch,
  Pause,
  Play,
  RotateCcw,
  ShieldCheck,
  Square,
  Wrench,
  XCircle,
  Zap,
} from "lucide-react";

import {
  getSuperMultiAgentRun,
  pauseSuperMultiAgentRun,
  recoverSuperMultiAgentRun,
  retrySuperMultiAgentCommand,
  stopSuperMultiAgentRun,
} from "@/lib/api";
import type {
  SuperAuthorityScope,
  SuperCommand,
  SuperCommandConflict,
  SuperCommandLease,
  SuperMultiAgentResource,
  SuperMultiAgentRunGraph,
  SuperOwnerNode,
  SuperResourceRef,
  SuperWorkerNode,
} from "@/types/superMultiAgentGraph";
import { normalizeSuperMultiAgentRunGraph } from "@/types/superMultiAgentGraph";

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

type Tone = "good" | "warn" | "bad" | "live" | "muted";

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

function shortText(value: unknown, limit = 180): string {
  const text = String(value ?? "").replace(/\s+/g, " ").trim();
  if (text.length <= limit) {
    return text;
  }
  return `${text.slice(0, Math.max(0, limit - 3)).trimEnd()}...`;
}

function titleCase(value: string): string {
  return value
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function statusTone(status: string): Tone {
  const token = status.trim().toLowerCase();
  if (["complete", "completed", "done", "success", "succeeded", "released"].includes(token)) {
    return "good";
  }
  if (["active", "running", "commanding", "waiting_for_leases", "waiting_for_lanes", "resolving_conflicts", "synthesizing", "verifying", "leased", "accepted", "queued"].includes(token)) {
    return "live";
  }
  if (["blocked", "budget_exhausted", "waiting", "paused", "expired", "rejected"].includes(token)) {
    return "warn";
  }
  if (["failed", "error", "cancelled", "canceled", "policy_stopped", "stopped", "revoked"].includes(token)) {
    return "bad";
  }
  return "muted";
}

function StatusIcon({ status }: { status: string }) {
  const tone = statusTone(status);
  if (tone === "good") return <CheckCircle2 aria-hidden="true" size={14} strokeWidth={2.25} />;
  if (tone === "bad") return <XCircle aria-hidden="true" size={14} strokeWidth={2.25} />;
  if (tone === "warn") return <AlertTriangle aria-hidden="true" size={14} strokeWidth={2.25} />;
  if (tone === "live") return <Clock aria-hidden="true" size={14} strokeWidth={2.25} />;
  return <Circle aria-hidden="true" size={14} strokeWidth={2.25} />;
}

function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`super-agent-graph__status super-agent-graph__status--${statusTone(status)}`}>
      <StatusIcon status={status} />
      <span>{titleCase(status || "pending")}</span>
    </span>
  );
}

function resourceLabel(ref: SuperResourceRef): string {
  return firstString(ref.ref, ref.resource_ref, ref.path, ref.file_id, ref.id, JSON.stringify(ref));
}

function resourceFileId(resource: SuperMultiAgentResource): string {
  return firstString(
    resource.open?.file_id,
    resource.file?.file_id,
    resource.metadata?.file_id,
    resource.resource_id,
  );
}

function resourcePath(resource: SuperMultiAgentResource): string {
  return firstString(
    resource.open?.path,
    resource.file?.location,
    resource.file?.path,
    resource.metadata?.location,
    resource.subtitle,
    resource.label,
  );
}

function resourceProgramId(resource: SuperMultiAgentResource): string {
  return firstString(
    resource.open?.runnable_file_id,
    resource.runnable_file?.runnable_file_id,
    resource.metadata?.runnable_file_id,
    resource.resource_id,
  );
}

function resourceProgramPath(resource: SuperMultiAgentResource): string {
  return firstString(
    resource.runnable_file?.location,
    resource.runnable_file?.path,
    resource.open?.path,
    resource.subtitle,
    resource.label,
  );
}

function resourceOpensPanel(resource: SuperMultiAgentResource): boolean {
  const token = resource.kind.trim().toLowerCase();
  return [
    "tool",
    "tool_output",
    "option",
    "super_multi_agent_graph",
    "command_ledger",
    "command_conflicts",
    "command_leases",
  ].includes(token);
}

function ResourceIcon({ kind }: { kind: string }) {
  const token = kind.trim().toLowerCase();
  if (token === "tool" || token === "tool_output" || token === "command_ledger") {
    return <Wrench aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  if (token === "verification") {
    return <ShieldCheck aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  if (token === "super_multi_agent_graph" || token === "command_conflicts" || token === "command_leases") {
    return <GitBranch aria-hidden="true" size={13} strokeWidth={2.25} />;
  }
  return <FileText aria-hidden="true" size={13} strokeWidth={2.25} />;
}

function ResourceChip({
  resource,
  onOpen,
}: {
  resource: SuperMultiAgentResource;
  onOpen: (resource: SuperMultiAgentResource) => void;
}) {
  const opensFile = Boolean(resourceFileId(resource) || resourcePath(resource));
  const opensProgram = resource.kind === "runnable_file" && Boolean(resourceProgramId(resource) || resourceProgramPath(resource));
  const interactive = opensFile || opensProgram || resourceOpensPanel(resource);
  const content = (
    <>
      <ResourceIcon kind={resource.kind} />
      <span className="super-agent-graph__resource-kind">{resourceKindLabel(resource.kind)}</span>
      <span>{resource.label}</span>
      {resource.status ? <em>{titleCase(resource.status)}</em> : null}
    </>
  );

  if (!interactive) {
    return <span className="super-agent-graph__resource">{content}</span>;
  }

  return (
    <button
      className="super-agent-graph__resource super-agent-graph__resource--button"
      onClick={() => onOpen(resource)}
      type="button"
    >
      {content}
    </button>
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
    if (key === "states" || value === null || value === undefined) return false;
    if (typeof value === "string") return value.trim().length > 0;
    if (Array.isArray(value)) return value.length > 0;
    if (isRecord(value)) return Object.keys(value).length > 0;
    return true;
  });
  if (states.length === 0 && rows.length === 0 && !summary) {
    return null;
  }
  return (
    <details className="super-agent-graph__truth">
      <summary>
        <span>{label}</span>
        {summary ? <em>{summary}</em> : null}
      </summary>
      {states.length > 0 ? (
        <dl className="super-agent-graph__truth-states">
          {states.map((state, index) => (
            <div className="super-agent-graph__truth-state" key={`${state.state}-${index}`}>
              <dt>
                {truthStateMicroLabel(state.state)}
                <em>{truthStateLabel(state.state)}</em>
              </dt>
              <dd>
                <span>{shortText(truthEntryLabel(state), 260)}</span>
                {truthEntryDetail(state) ? <small>{shortText(truthEntryDetail(state), 220)}</small> : null}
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
    <div className="workshop-phase-strip super-agent-graph__phase-strip" aria-label="Super Multi Agent workshop progress">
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

function ScopePill({ label, value }: { label: string; value: string | number }) {
  return (
    <span className="super-agent-graph__pill">
      <strong>{label}</strong>
      <span>{String(value)}</span>
    </span>
  );
}

function AuthoritySummary({ scope }: { scope?: SuperAuthorityScope }) {
  if (!scope) {
    return null;
  }
  return (
    <div className="super-agent-graph__authority">
      <ScopePill label="Depth" value={scope.spawn_depth} />
      <ScopePill label="Access" value={titleCase(scope.access_scope)} />
      <ScopePill label="Memory" value={titleCase(scope.memory_scope)} />
      <ScopePill label="Policy" value={titleCase(scope.control_policy)} />
      <ScopePill label="Tools" value={scope.allowed_tool_ids.length} />
      <ScopePill label="Reads" value={scope.resource_read_refs.length} />
      <ScopePill label="Writes" value={scope.resource_write_refs.length} />
      <ScopePill label="Model Calls" value={scope.budget_slice.max_model_calls} />
      {scope.confirmation_required ? <ScopePill label="Confirm" value="Required" /> : null}
    </div>
  );
}

function NodeMeta({
  model,
  modelSource,
  ownerPath,
}: {
  model: string;
  modelSource?: string;
  ownerPath: string[];
}) {
  return (
    <div className="super-agent-graph__meta">
      {model ? (
        <span title="Model">
          <Bot aria-hidden="true" size={13} strokeWidth={2.25} />
          {model}
        </span>
      ) : null}
      {modelSource ? <span>{titleCase(modelSource)}</span> : null}
      {ownerPath.length > 0 ? (
        <span title="Owner path">
          <GitBranch aria-hidden="true" size={13} strokeWidth={2.25} />
          {ownerPath.join(" / ")}
        </span>
      ) : null}
    </div>
  );
}

function WorkerResources({
  node,
  onOpenResource,
}: {
  node: SuperWorkerNode;
  onOpenResource: (resource: SuperMultiAgentResource) => void;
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
    ...output.response_resources,
  ];
  if (resources.length === 0) {
    return null;
  }
  return (
    <div className="super-agent-graph__resources">
      {resources.map((resource, index) => (
        <ResourceChip
          key={`${node.agent_id}-${resource.resource_id}-${index}`}
          onOpen={onOpenResource}
          resource={resource}
        />
      ))}
    </div>
  );
}

function WorkerNodeCard({
  node,
  onOpenResource,
}: {
  node: SuperWorkerNode;
  onOpenResource: (resource: SuperMultiAgentResource) => void;
}) {
  const output = node.output;
  const summary = output?.summary || output?.public_text || output?.response || "";
  const terminalReason = output?.blocked_reason || output?.failed_reason || output?.noop_reasoning || "";
  return (
    <article className={`super-agent-graph__lane super-agent-graph__lane--${node.role === "reviewer" ? "reviewer" : "worker"}`}>
      <div className="super-agent-graph__node-heading">
        <span className="super-agent-graph__node-icon">
          {node.role === "reviewer"
            ? <ShieldCheck aria-hidden="true" size={15} strokeWidth={2.25} />
            : <Wrench aria-hidden="true" size={15} strokeWidth={2.25} />}
        </span>
        <div>
          <span className="super-agent-graph__eyebrow">{titleCase(node.role || "worker")}</span>
          <h4>{node.heading || titleCase(node.role || "Worker")}</h4>
        </div>
        <StatusBadge status={node.status} />
      </div>
      <p className="super-agent-graph__task">{node.task || "Bounded child command."}</p>
      <NodeMeta model={node.model_token} ownerPath={node.owner_path} />
      {node.command_id ? <p className="super-agent-graph__reason">Command {node.command_id}</p> : null}
      {summary ? <p className="super-agent-graph__summary">{shortText(summary, 260)}</p> : null}
      {terminalReason ? <p className="super-agent-graph__terminal">{shortText(terminalReason, 220)}</p> : null}
      {output?.next_recommendation ? <p className="super-agent-graph__next">{shortText(output.next_recommendation, 220)}</p> : null}
      <WorkerResources node={node} onOpenResource={onOpenResource} />
      <ActionTruthDetails actionTruth={node.action_truth} label={`${titleCase(node.role || "worker")} proof`} />
      {output?.action_truth ? <ActionTruthDetails actionTruth={output.action_truth} label="Output proof" /> : null}
    </article>
  );
}

interface TreeModel {
  ownerChildren: Map<string, SuperOwnerNode[]>;
  workerChildren: Map<string, SuperWorkerNode[]>;
}

function OwnerNodeCard({
  node,
  onOpenResource,
  scopesById,
  tree,
}: {
  node: SuperOwnerNode;
  onOpenResource: (resource: SuperMultiAgentResource) => void;
  scopesById: Map<string, SuperAuthorityScope>;
  tree: TreeModel;
}) {
  const scope = scopesById.get(node.authority_scope_id);
  const childOwners = tree.ownerChildren.get(node.agent_id) ?? [];
  const childWorkers = tree.workerChildren.get(node.agent_id) ?? [];
  return (
    <section className="super-agent-graph__owner" aria-label={`Owner lane ${node.heading || node.agent_id}`}>
      <div className="super-agent-graph__node-heading">
        <span className="super-agent-graph__node-icon">
          <Bot aria-hidden="true" size={15} strokeWidth={2.25} />
        </span>
        <div>
          <span className="super-agent-graph__eyebrow">Owner Depth {node.spawn_depth}</span>
          <h4>{node.heading || "Owner Agent"}</h4>
        </div>
        <StatusBadge status={node.status} />
      </div>
      <p className="super-agent-graph__task">{node.objective || "Own a bounded recursive lane."}</p>
      {node.assignment_reason ? <p className="super-agent-graph__reason">{shortText(node.assignment_reason, 220)}</p> : null}
      <NodeMeta model={node.model_token} modelSource={node.model_selection_source} ownerPath={node.owner_path} />
      <AuthoritySummary scope={scope} />
      <div className="super-agent-graph__mini-stats">
        <ScopePill label="Active Commands" value={node.active_command_ids.length} />
        <ScopePill label="Child Agents" value={node.child_agent_ids.length} />
        <ScopePill label="Budget Calls" value={node.budget_slice.max_model_calls} />
      </div>
      <ActionTruthDetails actionTruth={node.action_truth} label="Owner proof" />

      {childWorkers.length > 0 ? (
        <div className="super-agent-graph__child-list" aria-label={`Workers under ${node.heading || node.agent_id}`}>
          {childWorkers.map((worker) => (
            <WorkerNodeCard
              key={worker.agent_id}
              node={worker}
              onOpenResource={onOpenResource}
            />
          ))}
        </div>
      ) : null}

      {childOwners.length > 0 ? (
        <div className="super-agent-graph__owner-children" aria-label={`Sub-owners under ${node.heading || node.agent_id}`}>
          {childOwners.map((childOwner) => (
            <OwnerNodeCard
              key={childOwner.agent_id}
              node={childOwner}
              onOpenResource={onOpenResource}
              scopesById={scopesById}
              tree={tree}
            />
          ))}
        </div>
      ) : null}
    </section>
  );
}

function CommandRow({
  command,
  retryable,
  onRetry,
}: {
  command: SuperCommand;
  retryable: boolean;
  onRetry: (commandId: string) => void;
}) {
  const readRefs = command.resource_read_refs.map(resourceLabel).filter(Boolean);
  const writeRefs = command.resource_write_refs.map(resourceLabel).filter(Boolean);
  return (
    <article className="super-agent-graph__command">
      <div className="super-agent-graph__command-top">
        <div>
          <span className="super-agent-graph__eyebrow">{titleCase(command.kind)}</span>
          <h4>{command.objective || command.command_id}</h4>
        </div>
        <StatusBadge status={command.status} />
      </div>
      <div className="super-agent-graph__meta">
        <span>Priority {command.priority}</span>
        {command.issuer_agent_id ? <span>Issuer {command.issuer_agent_id}</span> : null}
        {command.target_agent_id ? <span>Target {command.target_agent_id}</span> : null}
        {command.lease_id ? <span>Lease {command.lease_id}</span> : null}
      </div>
      {command.rationale ? <p className="super-agent-graph__reason">{shortText(command.rationale, 220)}</p> : null}
      {command.rejection?.message ? (
        <p className="super-agent-graph__terminal">
          {titleCase(command.rejection.code)}: {command.rejection.message}
        </p>
      ) : null}
      {command.override ? (
        <p className="super-agent-graph__next">
          Override {titleCase(command.override.kind)} moved {titleCase(command.override.previous_status)} to {titleCase(command.override.new_status)}.
        </p>
      ) : null}
      <div className="super-agent-graph__command-scope">
        {command.required_capabilities.length > 0 ? <ScopePill label="Capabilities" value={command.required_capabilities.join(", ")} /> : null}
        {command.required_tool_ids.length > 0 ? <ScopePill label="Tools" value={command.required_tool_ids.join(", ")} /> : null}
        {readRefs.length > 0 ? <ScopePill label="Reads" value={readRefs.join(", ")} /> : null}
        {writeRefs.length > 0 ? <ScopePill label="Writes" value={writeRefs.join(", ")} /> : null}
        <ScopePill label="Budget Calls" value={command.budget_reservation.max_model_calls} />
      </div>
      {retryable ? (
        <button
          aria-label={`Retry Super command ${command.command_id}`}
          className="super-agent-graph__control"
          onClick={() => onRetry(command.command_id)}
          type="button"
        >
          <RotateCcw aria-hidden="true" size={14} />
          <span>Retry</span>
        </button>
      ) : null}
    </article>
  );
}

function CommandLedger({
  commands,
  onRetry,
}: {
  commands: SuperCommand[];
  onRetry: (commandId: string) => void;
}) {
  if (commands.length === 0) {
    return null;
  }
  const retryableStatuses = new Set(["failed", "blocked", "expired"]);
  return (
    <section className="super-agent-graph__section" aria-label="Super command ledger">
      <div className="super-agent-graph__section-title">
        <Wrench aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Command Ledger</h4>
      </div>
      <div className="super-agent-graph__command-list">
        {commands.map((command) => (
          <CommandRow
            command={command}
            key={command.command_id}
            onRetry={onRetry}
            retryable={retryableStatuses.has(command.status)}
          />
        ))}
      </div>
    </section>
  );
}

function ConflictList({ conflicts }: { conflicts: SuperCommandConflict[] }) {
  if (conflicts.length === 0) {
    return null;
  }
  return (
    <section className="super-agent-graph__section" aria-label="Super command conflicts">
      <div className="super-agent-graph__section-title">
        <AlertTriangle aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Command Conflicts</h4>
      </div>
      <div className="super-agent-graph__grid">
        {conflicts.map((conflict) => (
          <article className="super-agent-graph__mini-card" key={conflict.conflict_id}>
            <div className="super-agent-graph__command-top">
              <div>
                <span className="super-agent-graph__eyebrow">{titleCase(conflict.kind)}</span>
                <h4>{conflict.conflict_id || "Conflict"}</h4>
              </div>
              <StatusBadge status={conflict.severity} />
            </div>
            <p className="super-agent-graph__terminal">{shortText(conflict.reason || "Conflict blocks parallel command execution.", 220)}</p>
            <div className="super-agent-graph__meta">
              <span>Resolution {titleCase(conflict.resolution)}</span>
              {conflict.command_ids.length > 0 ? <span>{conflict.command_ids.join(", ")}</span> : null}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function LeaseList({ leases }: { leases: SuperCommandLease[] }) {
  if (leases.length === 0) {
    return null;
  }
  return (
    <section className="super-agent-graph__section" aria-label="Super command leases">
      <div className="super-agent-graph__section-title">
        <Clock aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Command Leases</h4>
      </div>
      <div className="super-agent-graph__grid">
        {leases.map((lease) => (
          <article className="super-agent-graph__mini-card" key={lease.lease_id}>
            <div className="super-agent-graph__command-top">
              <div>
                <span className="super-agent-graph__eyebrow">Lease</span>
                <h4>{lease.lease_id}</h4>
              </div>
              <StatusBadge status={lease.status} />
            </div>
            <div className="super-agent-graph__meta">
              <span>Command {lease.command_id}</span>
              <span>Agent {lease.agent_id}</span>
              {lease.expires_at ? <span>Expires {lease.expires_at}</span> : null}
            </div>
            {lease.resource_locks.length > 0 ? (
              <div className="super-agent-graph__command-scope">
                {lease.resource_locks.map((lock, index) => (
                  <ScopePill
                    key={`${lease.lease_id}-${lock.resource_ref}-${index}`}
                    label={titleCase(lock.mode)}
                    value={lock.resource_ref}
                  />
                ))}
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  );
}

function AuthoritySection({ scopes }: { scopes: SuperAuthorityScope[] }) {
  if (scopes.length === 0) {
    return null;
  }
  return (
    <section className="super-agent-graph__section" aria-label="Super authority scopes">
      <div className="super-agent-graph__section-title">
        <ShieldCheck aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Authority Scopes</h4>
      </div>
      <div className="super-agent-graph__grid">
        {scopes.map((scope) => (
          <article className="super-agent-graph__mini-card" key={scope.scope_id}>
            <div className="super-agent-graph__command-top">
              <div>
                <span className="super-agent-graph__eyebrow">Scope Depth {scope.spawn_depth}</span>
                <h4>{scope.agent_id}</h4>
              </div>
              {scope.confirmation_required ? <StatusBadge status="blocked" /> : <StatusBadge status="active" />}
            </div>
            <AuthoritySummary scope={scope} />
            {scope.capability_selection.length > 0 ? (
              <p className="super-agent-graph__reason">{scope.capability_selection.map(titleCase).join(", ")}</p>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  );
}

function SynthesisSection({ graph }: { graph: SuperMultiAgentRunGraph }) {
  const synthesis = graph.synthesis;
  const verification = graph.verification;
  if (!synthesis && !verification) {
    return null;
  }
  const listGroups = synthesis ? [
    ["Accepted", synthesis.accepted_outputs],
    ["Blocked", synthesis.blocked_paths],
    ["Failed", synthesis.failed_paths],
    ["Expired", synthesis.expired_paths],
    ["Unverified", synthesis.unverified_claims],
    ["Rejected", synthesis.rejected_outputs],
  ].filter(([, rows]) => Array.isArray(rows) && rows.length > 0) as Array<[string, string[]]> : [];

  return (
    <section className="super-agent-graph__section" aria-label="Super synthesis and verification">
      <div className="super-agent-graph__section-title">
        <CheckCircle2 aria-hidden="true" size={15} strokeWidth={2.25} />
        <h4>Synthesis & Verification</h4>
      </div>
      {synthesis?.summary ? <p className="super-agent-graph__summary">{synthesis.summary}</p> : null}
      {synthesis?.user_visible_result ? <p className="super-agent-graph__summary">{synthesis.user_visible_result}</p> : null}
      {synthesis?.next_recommendation ? <p className="super-agent-graph__next">{synthesis.next_recommendation}</p> : null}
      {verification ? (
        <div className="super-agent-graph__mini-stats">
          <ScopePill label="Passed" value={verification.passed_count} />
          <ScopePill label="Failed" value={verification.failed_count} />
          <ScopePill label="Blocked" value={verification.blocked_count} />
          <ScopePill label="Unverified" value={verification.unverified_count} />
        </div>
      ) : null}
      {verification?.notes ? <p className="super-agent-graph__reason">{verification.notes}</p> : null}
      {listGroups.length > 0 ? (
        <div className="super-agent-graph__synthesis-grid">
          {listGroups.map(([label, rows]) => (
            <div key={label}>
              <strong>{label}</strong>
              <ul>
                {rows.map((row, index) => (
                  <li key={`${label}-${index}`}>{row}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function buildTree(graph: SuperMultiAgentRunGraph): TreeModel {
  const ownerChildren = new Map<string, SuperOwnerNode[]>();
  const workerChildren = new Map<string, SuperWorkerNode[]>();
  for (const owner of graph.owner_nodes) {
    const parentId = owner.parent_agent_id || "__root__";
    ownerChildren.set(parentId, [...(ownerChildren.get(parentId) ?? []), owner]);
  }
  for (const node of [...graph.worker_nodes, ...graph.reviewer_nodes]) {
    const parentId = node.parent_agent_id || "__root__";
    workerChildren.set(parentId, [...(workerChildren.get(parentId) ?? []), node]);
  }
  return { ownerChildren, workerChildren };
}

export function SuperMultiAgentGraphView({ graph }: { graph: SuperMultiAgentRunGraph }) {
  const { setContextOpen, setResourceSubTab } = useWorkspaceState();
  const [currentGraph, setCurrentGraph] = useState(graph);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setCurrentGraph(graph);
    setNotice(null);
    setError(null);
  }, [graph]);

  const tree = useMemo(() => buildTree(currentGraph), [currentGraph]);
  const scopesById = useMemo(
    () => new Map(currentGraph.authority_scopes.map((scope) => [scope.scope_id, scope])),
    [currentGraph.authority_scopes],
  );
  const rootOwners = useMemo(() => {
    const roots = currentGraph.owner_nodes.filter((owner) => !owner.parent_agent_id);
    return roots.length > 0
      ? roots
      : currentGraph.owner_nodes.filter((owner) => owner.agent_id === currentGraph.root_owner_id);
  }, [currentGraph.owner_nodes, currentGraph.root_owner_id]);
  const retryableCommand = useMemo(
    () => currentGraph.command_ledger.find((command) => ["failed", "blocked", "expired"].includes(command.status)) ?? null,
    [currentGraph.command_ledger],
  );

  const applyRunResponse = useCallback((payload: unknown, fallbackNotice: string) => {
    const response = isRecord(payload) ? payload : {};
    const nextGraph = normalizeSuperMultiAgentRunGraph(response.run);
    if (nextGraph) {
      setCurrentGraph(nextGraph);
    }
    if (typeof response.safe_to_replay === "boolean") {
      setNotice(response.safe_to_replay ? "Retry candidate is safe to replay." : "Retry candidate is not safe to replay automatically.");
      return;
    }
    setNotice(fallbackNotice);
  }, []);

  const runControl = useCallback(async (action: "pause" | "stop" | "recover" | "refresh" | "retry", commandId?: string) => {
    if (!currentGraph.run_id) {
      return;
    }
    setBusyAction(action);
    setError(null);
    try {
      if (action === "pause") {
        applyRunResponse(await pauseSuperMultiAgentRun(currentGraph.run_id, { reason: "User paused the Super graph from the workspace." }), "Super graph paused.");
      } else if (action === "stop") {
        applyRunResponse(await stopSuperMultiAgentRun(currentGraph.run_id, { reason: "User stopped the Super graph from the workspace." }), "Super graph stopped.");
      } else if (action === "recover") {
        applyRunResponse(await recoverSuperMultiAgentRun(currentGraph.run_id), "Super graph recovery refreshed.");
      } else if (action === "retry") {
        const targetCommandId = commandId || retryableCommand?.command_id || "";
        if (!targetCommandId) {
          setError("No retryable Super command is available.");
          return;
        }
        applyRunResponse(await retrySuperMultiAgentCommand(currentGraph.run_id, targetCommandId), "Retry candidate loaded.");
      } else {
        applyRunResponse(await getSuperMultiAgentRun(currentGraph.run_id), "Super graph refreshed.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Super graph control failed.");
    } finally {
      setBusyAction(null);
    }
  }, [applyRunResponse, currentGraph.run_id, retryableCommand?.command_id]);

  const handleOpenResource = useCallback((resource: SuperMultiAgentResource) => {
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
    if (["file", "artifact", "patch", "report", "verification"].includes(resource.kind)) {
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

  const nonstopActive = currentGraph.continuation_mode === "nonstop" || Boolean(currentGraph.nonstop_run_id);
  const activeLeases = currentGraph.leases.filter((lease) => lease.status === "active").length;
  const blockedConflicts = currentGraph.conflicts.filter((conflict) => conflict.severity === "blocking" && conflict.resolution === "unresolved").length;
  const activePhase = workshopPhaseForTruthEntries(truthEntriesFromRecord(currentGraph.action_truth), currentGraph.status);

  return (
    <div className="super-agent-graph" aria-label="Super Multi Agent run graph">
      <header className="super-agent-graph__header">
        <div>
          <span className="super-agent-graph__eyebrow">Super Multi Agent</span>
          <h3>{currentGraph.run_id ? `Run ${currentGraph.run_id}` : "Recursive Run Graph"}</h3>
        </div>
        <StatusBadge status={currentGraph.status} />
      </header>
      <WorkshopPhaseStrip active={activePhase} />

      <div className="super-agent-graph__metrics" aria-label="Super Multi Agent graph metrics">
        <ScopePill label="Owners" value={currentGraph.owner_nodes.length} />
        <ScopePill label="Workers" value={currentGraph.worker_nodes.length} />
        <ScopePill label="Reviewers" value={currentGraph.reviewer_nodes.length} />
        <ScopePill label="Commands" value={currentGraph.command_ledger.length} />
        <ScopePill label="Active Leases" value={activeLeases} />
        <ScopePill label="Conflicts" value={blockedConflicts} />
        <ScopePill label="Model Calls" value={`${currentGraph.budget.model_calls_used}/${currentGraph.runtime_limits.max_model_calls ?? "open"}`} />
        {nonstopActive ? <ScopePill label="Nonstop" value={currentGraph.nonstop_run_id || "active"} /> : null}
      </div>

      <div className="super-agent-graph__controls" aria-label="Super Multi Agent controls">
        <button
          aria-label="Pause Super Multi Agent graph"
          className="super-agent-graph__control"
          disabled={Boolean(busyAction)}
          onClick={() => void runControl("pause")}
          type="button"
        >
          <Pause aria-hidden="true" size={14} />
          <span>{busyAction === "pause" ? "Pausing..." : "Pause"}</span>
        </button>
        <button
          aria-label="Stop Super Multi Agent graph"
          className="super-agent-graph__control super-agent-graph__control--danger"
          disabled={Boolean(busyAction)}
          onClick={() => void runControl("stop")}
          type="button"
        >
          <Square aria-hidden="true" size={14} />
          <span>{busyAction === "stop" ? "Stopping..." : "Stop"}</span>
        </button>
        <button
          aria-label="Recover Super Multi Agent graph"
          className="super-agent-graph__control"
          disabled={Boolean(busyAction)}
          onClick={() => void runControl("recover")}
          type="button"
        >
          <Play aria-hidden="true" size={14} />
          <span>{busyAction === "recover" ? "Recovering..." : "Recover"}</span>
        </button>
        <button
          aria-label="Refresh Super Multi Agent graph"
          className="super-agent-graph__control"
          disabled={Boolean(busyAction)}
          onClick={() => void runControl("refresh")}
          type="button"
        >
          <RotateCcw aria-hidden="true" size={14} />
          <span>{busyAction === "refresh" ? "Refreshing..." : "Refresh"}</span>
        </button>
        {retryableCommand ? (
          <button
            aria-label="Retry first blocked Super command"
            className="super-agent-graph__control super-agent-graph__control--primary"
            disabled={Boolean(busyAction)}
            onClick={() => void runControl("retry", retryableCommand.command_id)}
            type="button"
          >
            <RotateCcw aria-hidden="true" size={14} />
            <span>{busyAction === "retry" ? "Checking..." : "Retry Command"}</span>
          </button>
        ) : null}
      </div>

      {notice ? <p className="super-agent-graph__notice">{notice}</p> : null}
      {error ? <p className="super-agent-graph__error" role="alert">{error}</p> : null}

      <section className="super-agent-graph__tree" aria-label="Recursive owner and child visualization">
        <div className="super-agent-graph__section-title">
          <GitBranch aria-hidden="true" size={15} strokeWidth={2.25} />
          <h4>Recursive Ownership</h4>
        </div>
        {rootOwners.length > 0 ? (
          <div className="super-agent-graph__owner-list">
            {rootOwners.map((owner) => (
              <OwnerNodeCard
                key={owner.agent_id}
                node={owner}
                onOpenResource={handleOpenResource}
                scopesById={scopesById}
                tree={tree}
              />
            ))}
          </div>
        ) : (
          <p className="super-agent-graph__empty">No owner lanes were recorded for this Super graph.</p>
        )}
      </section>

      <CommandLedger commands={currentGraph.command_ledger} onRetry={(commandId) => void runControl("retry", commandId)} />
      <ConflictList conflicts={currentGraph.conflicts} />
      <LeaseList leases={currentGraph.leases} />
      <AuthoritySection scopes={currentGraph.authority_scopes} />
      <SynthesisSection graph={currentGraph} />

      {currentGraph.response_resources.length > 0 ? (
        <section className="super-agent-graph__section" aria-label="Super response resources">
          <div className="super-agent-graph__section-title">
            <FileText aria-hidden="true" size={15} strokeWidth={2.25} />
            <h4>Response Resources</h4>
          </div>
          <div className="super-agent-graph__resources">
            {currentGraph.response_resources.map((resource, index) => (
              <ResourceChip
                key={`${resource.resource_id}-${index}`}
                onOpen={handleOpenResource}
                resource={resource}
              />
            ))}
          </div>
        </section>
      ) : null}

      <ActionTruthDetails actionTruth={currentGraph.action_truth} label="Graph proof" />

      {currentGraph.budget.blocked_reason ? (
        <p className="super-agent-graph__terminal">{currentGraph.budget.blocked_reason}</p>
      ) : null}
      {nonstopActive ? (
        <p className="super-agent-graph__nonstop">
          <Zap aria-hidden="true" size={14} />
          <span>Super graph is tied to Nonstop run {currentGraph.nonstop_run_id || "active"}.</span>
        </p>
      ) : null}
    </div>
  );
}
