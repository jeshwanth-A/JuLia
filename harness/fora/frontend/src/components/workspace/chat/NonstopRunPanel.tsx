"use client";

import {
  CheckCircle2,
  ChevronDown,
  FileText,
  FolderOpen,
  Pause,
  Play,
  RotateCcw,
  Settings,
  SquareTerminal,
  Square,
  Wrench,
  Zap,
} from "lucide-react";
import type { ReactNode } from "react";

import type {
  NonstopActionTruthRecord,
  NonstopRunControl,
  NonstopRunState,
} from "@/lib/api";

type NonstopResourceTarget = "files" | "programs" | "tools" | "options";

interface NonstopRunPanelProps {
  busyAction?: string | null;
  controls: NonstopRunControl[];
  error?: string | null;
  modeActive: boolean;
  onControl: (actionType: string) => void;
  onOpenResource: (target: NonstopResourceTarget) => void;
  onRefresh: () => void;
  run: NonstopRunState | null;
}

const TERMINAL_STATUSES = new Set(["stopped", "completed", "failed", "budget_exhausted"]);

function compactLabel(value: unknown, fallback = "Unknown"): string {
  const text = String(value ?? "").trim();
  return text ? text.replace(/_/g, " ") : fallback;
}

function shortText(value: unknown, limit = 180): string {
  const text = String(value ?? "").replace(/\s+/g, " ").trim();
  if (text.length <= limit) {
    return text;
  }
  return `${text.slice(0, limit - 3).trimEnd()}...`;
}

function statusTone(status: string): "ready" | "busy" | "warn" | "error" | "neutral" {
  if (status === "active" || status === "recovering") return "busy";
  if (status === "paused" || status === "blocked" || status === "budget_exhausted") return "warn";
  if (status === "failed") return "error";
  if (status === "completed") return "ready";
  return "neutral";
}

function latestCheckpoint(run: NonstopRunState | null) {
  const checkpoints = Array.isArray(run?.checkpoints) ? run?.checkpoints ?? [] : [];
  return checkpoints.length > 0 ? checkpoints[checkpoints.length - 1] : null;
}

function actionTruthFor(run: NonstopRunState | null): NonstopActionTruthRecord | null {
  if (run?.last_action_truth) {
    return run.last_action_truth;
  }
  return latestCheckpoint(run)?.action_truth ?? null;
}

function controlIcon(actionType: string) {
  const token = actionType.toLowerCase();
  if (token === "pause") return <Pause aria-hidden="true" size={14} />;
  if (token === "resume") return <Play aria-hidden="true" size={14} />;
  if (token === "stop") return <Square aria-hidden="true" size={14} />;
  if (token === "retry") return <RotateCcw aria-hidden="true" size={14} />;
  if (token === "recover") return <CheckCircle2 aria-hidden="true" size={14} />;
  return <Zap aria-hidden="true" size={14} />;
}

function resourceCount(run: NonstopRunState | null): number {
  const checkpoint = latestCheckpoint(run);
  const changed = Array.isArray(checkpoint?.resources_changed) ? checkpoint?.resources_changed.length ?? 0 : 0;
  const created = Array.isArray(checkpoint?.resources_created) ? checkpoint?.resources_created.length ?? 0 : 0;
  const expected = Array.isArray(run?.next_intent?.expected_resources) ? run?.next_intent?.expected_resources.length ?? 0 : 0;
  return changed + created + expected;
}

function ResourceButton({
  icon,
  label,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button className="nonstop-resource-link" onClick={onClick} type="button">
      {icon}
      <span>{label}</span>
    </button>
  );
}

export function NonstopRunPanel({
  busyAction,
  controls,
  error,
  modeActive,
  onControl,
  onOpenResource,
  onRefresh,
  run,
}: NonstopRunPanelProps) {
  if (!modeActive && !run) {
    return null;
  }

  const status = String(run?.status ?? (modeActive ? "ready" : "idle")).toLowerCase();
  const budget = run?.budget ?? {};
  const truth = actionTruthFor(run);
  const checkpoint = latestCheckpoint(run);
  const truthStates = Array.isArray(truth?.states) ? truth?.states ?? [] : [];
  const iteration = Number.isFinite(Number(run?.iteration)) ? Number(run?.iteration) : 0;
  const maxIterations = Number.isFinite(Number(budget.max_iterations)) ? Number(budget.max_iterations) : null;
  const runId = String(run?.run_id ?? "").trim();
  const isTerminal = TERMINAL_STATUSES.has(status);
  const showArmedState = !run && modeActive;

  return (
    <section
      aria-label="Nonstop run controls"
      className={`nonstop-panel nonstop-panel--${statusTone(status)}`}
    >
      <div className="nonstop-panel__header">
        <div className="nonstop-panel__title-row">
          <span className="nonstop-panel__icon" aria-hidden="true">
            <Zap size={16} />
          </span>
          <div className="nonstop-panel__copy">
            <span className="nonstop-panel__eyebrow">Nonstop</span>
            <h3 className="nonstop-panel__title">
              {showArmedState ? "Ready for the next prompt" : shortText(run?.objective, 82)}
            </h3>
          </div>
        </div>
        <div className="nonstop-panel__actions">
          {showArmedState ? (
            <button className="nonstop-control nonstop-control--primary" disabled type="button">
              <Zap aria-hidden="true" size={14} />
              <span>Start with next prompt</span>
            </button>
          ) : null}
          {controls.map((control) => {
            const actionType = String(control.action_type || "").trim();
            const label = control.label || compactLabel(actionType, "Run");
            return (
              <button
                className={`nonstop-control${actionType === "stop" ? " nonstop-control--danger" : ""}${actionType === "resume" || actionType === "retry" ? " nonstop-control--primary" : ""}`}
                disabled={Boolean(busyAction) || !actionType}
                key={control.action_id || actionType}
                onClick={() => onControl(actionType)}
                type="button"
              >
                {controlIcon(actionType)}
                <span>{busyAction === actionType ? "Working…" : label}</span>
              </button>
            );
          })}
          {run ? (
            <button
              aria-label="Refresh Nonstop run"
              className="nonstop-control"
              title="Refresh Nonstop run"
              disabled={Boolean(busyAction)}
              onClick={onRefresh}
              type="button"
            >
              <RotateCcw aria-hidden="true" size={14} />
              <span>Refresh</span>
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="nonstop-panel__error" role="alert">
          {error}
        </div>
      ) : null}

      {run ? (
        <>
          <div className="nonstop-panel__metrics">
            <span className={`workspace-status-pill workspace-status-pill--${statusTone(status)}`}>
              {compactLabel(status, "Status")}
            </span>
            <span className="workspace-status-pill workspace-status-pill--neutral tabular-nums">
              Iteration {iteration}{maxIterations ? ` / ${maxIterations}` : ""}
            </span>
            {checkpoint?.summary ? (
              <span className="workspace-status-pill workspace-status-pill--neutral tabular-nums">
                Checkpoint {Number(checkpoint.iteration ?? iteration)}
              </span>
            ) : null}
            {run.stop_reason ? (
              <span className="workspace-status-pill workspace-status-pill--warn">
                {compactLabel(run.stop_reason)}
              </span>
            ) : null}
            {isTerminal ? (
              <span className="workspace-status-pill workspace-status-pill--neutral">
                Final
              </span>
            ) : null}
          </div>

          <div className="nonstop-panel__grid">
            <div className="nonstop-panel__section">
              <span className="nonstop-panel__label">Last action truth</span>
              <p className="nonstop-panel__summary">
                {shortText(truth?.summary || checkpoint?.summary || "No iteration checkpoint has been recorded yet.")}
              </p>
              {truthStates.length > 0 || truth?.detail ? (
                <details className="nonstop-detail">
                  <summary>
                    <ChevronDown aria-hidden="true" size={14} />
                    <span>Details</span>
                  </summary>
                  <div className="nonstop-detail__body">
                    {truthStates.map((entry, index) => (
                      <div className="nonstop-truth-row" key={`${entry.state}-${index}`}>
                        <span className="nonstop-truth-row__state">{compactLabel(entry.state)}</span>
                        <span>{shortText(entry.description || entry.detail || entry.label, 220)}</span>
                      </div>
                    ))}
                    {truth?.detail ? <pre>{truth.detail}</pre> : null}
                  </div>
                </details>
              ) : null}
            </div>

            <div className="nonstop-panel__section">
              <span className="nonstop-panel__label">Next</span>
              <p className="nonstop-panel__summary">
                {shortText(run.next_intent?.summary || run.failure_state?.message || "Awaiting the next governed lifecycle action.")}
              </p>
              <div className="nonstop-panel__resource-count">
                {resourceCount(run)} linked resource signal{resourceCount(run) === 1 ? "" : "s"}
              </div>
            </div>
          </div>
        </>
      ) : (
        <p className="nonstop-panel__summary">
          Choose a model, keep the run policy on Nonstop, and send a prompt. Forge will create a governed run tied to this project and session.
        </p>
      )}

      <div className="nonstop-panel__resources" aria-label="Nonstop resource links">
        <ResourceButton
          icon={<FileText aria-hidden="true" size={14} />}
          label="Files"
          onClick={() => onOpenResource("files")}
        />
        <ResourceButton
          icon={<SquareTerminal aria-hidden="true" size={14} />}
          label="Run"
          onClick={() => onOpenResource("programs")}
        />
        <ResourceButton
          icon={<Wrench aria-hidden="true" size={14} />}
          label="Tools"
          onClick={() => onOpenResource("tools")}
        />
        <ResourceButton
          icon={<Settings aria-hidden="true" size={14} />}
          label="Options"
          onClick={() => onOpenResource("options")}
        />
        {runId ? (
          <span className="nonstop-panel__run-id" title={runId}>
            {runId}
          </span>
        ) : (
          <span className="nonstop-panel__run-id">
            <FolderOpen aria-hidden="true" size={13} />
            Project scoped
          </span>
        )}
      </div>
    </section>
  );
}
