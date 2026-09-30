"use client";

import { sanitizeVisibleText } from "@/lib/publicText";
import { formatModelLabel } from "@/lib/juliaRuntime";
import type { WorkItemRecord, WorkItemTaskPayload } from "@/lib/api";
import { ForgeIrb } from "./irb/ForgeIrb";
import type { ForgeIrbActionHandler, ForgeIrbCanvas } from "@/types/forgeIrb";

interface TaskBoardProps {
  tasks: WorkItemRecord[];
  selectedTaskId: string | null;
  activeIrb: ForgeIrbCanvas | null;
  showInteractionControls?: boolean;
  modelOptions: string[];
  onSelectTask: (taskId: string) => void;
  onChangeTaskModel: (taskId: string, modelToken: string) => void;
  onIrbAction: ForgeIrbActionHandler;
}

function formatTaskTime(value: string): string {
  if (!value) {
    return "";
  }
  try {
    return new Intl.DateTimeFormat(undefined, {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    }).format(new Date(value));
  } catch {
    return value;
  }
}

function formatTaskStatus(status: string): string {
  const token = status.replace(/_/g, " ").trim();
  if (!token) {
    return "Unknown";
  }
  return token.charAt(0).toUpperCase() + token.slice(1);
}

function formatTimelineStatus(status: string): string {
  const token = status.replace(/_/g, " ").trim();
  return token || "recorded";
}

function countDelegatedSteps(task: WorkItemTaskPayload | null | undefined): number {
  if (!task) {
    return 0;
  }
  return task.delegation_timeline.filter((entry) => entry.event_type === "agent_task").length;
}

export function TaskBoard({
  tasks,
  selectedTaskId,
  activeIrb,
  showInteractionControls = true,
  modelOptions,
  onSelectTask,
  onChangeTaskModel,
  onIrbAction,
}: TaskBoardProps) {
  if (tasks.length === 0) {
    return null;
  }

  const selectedTask = tasks.find((item) => item.work_item_id === selectedTaskId) ?? tasks[0];
  const selectedTaskPayload = selectedTask.task;
  const selectedTimeline = [...(selectedTaskPayload?.delegation_timeline ?? [])];

  return (
    <section className="workspace-task-board">
      <div className="workspace-task-board__header">
        <div>
          <div className="workspace-task-board__eyebrow">Forge tasks</div>
          <h3 className="workspace-task-board__title">Live task board</h3>
        </div>
        <div className="workspace-task-board__meta tabular-nums">
          {tasks.length} active task{tasks.length === 1 ? "" : "s"}
        </div>
      </div>

      <div className="workspace-task-board__grid">
        {tasks.map((taskItem) => {
          const task = taskItem.task;
          const selected = taskItem.work_item_id === selectedTask.work_item_id;
          const delegatedSteps = countDelegatedSteps(task);
          return (
            <button
              key={taskItem.work_item_id}
              type="button"
              aria-pressed={selected}
              className={`workspace-task-card${selected ? " workspace-task-card--selected" : ""}`}
              onClick={() => onSelectTask(taskItem.work_item_id)}
            >
              <div className="workspace-task-card__status">
                <span className={`workspace-task-card__pill workspace-task-card__pill--${task?.task_status || "pending"}`}>
                  {formatTaskStatus(task?.task_status || taskItem.status)}
                </span>
                <span className="workspace-task-card__time tabular-nums">{formatTaskTime(taskItem.updated_at || taskItem.created_at)}</span>
              </div>
              <div className="workspace-task-card__title">
                {sanitizeVisibleText(taskItem.title || taskItem.query_text || "Untitled task")}
              </div>
              <div className="workspace-task-card__heading">
                {sanitizeVisibleText(task?.task_heading || "Unclassified")}
              </div>
              <div className="workspace-task-card__model">
                {formatModelLabel(task?.selected_model_token || "")}
              </div>
              <div className="workspace-task-card__summary">
                {delegatedSteps > 0
                  ? `${delegatedSteps} delegated step${delegatedSteps === 1 ? "" : "s"}`
                  : "Direct orchestration"}
              </div>
            </button>
          );
        })}
      </div>

      <div className="workspace-task-detail">
        <div className="workspace-task-detail__header">
          <div className="workspace-task-detail__copy">
            <div className="workspace-task-detail__heading">
              {sanitizeVisibleText(selectedTask.task?.task_heading || "Unclassified")}
            </div>
            <h4 className="workspace-task-detail__title">
              {sanitizeVisibleText(selectedTask.title || selectedTask.query_text || "Selected task")}
            </h4>
            {selectedTask.query_text ? (
              <p className="workspace-task-detail__query">{sanitizeVisibleText(selectedTask.query_text)}</p>
            ) : null}
          </div>
          <label className="workspace-task-detail__model-field">
            <span className="workspace-task-detail__label">Task model</span>
            <select
              className="workspace-task-detail__model-select"
              onChange={(event) => onChangeTaskModel(selectedTask.work_item_id, event.target.value)}
              value={selectedTask.task?.selected_model_token || ""}
            >
              {(modelOptions.length > 0 ? modelOptions : [selectedTask.task?.selected_model_token || ""]).filter(Boolean).map((option) => (
                <option key={option} value={option}>
                  {formatModelLabel(option)}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="workspace-task-detail__grid">
          <div className="workspace-task-detail__panel">
            <div className="workspace-task-detail__panel-title">Delegation timeline</div>
            {selectedTimeline.length === 0 ? (
              <p className="workspace-task-detail__empty">Forge has not recorded child-step activity on this task yet.</p>
            ) : (
              <ol className="workspace-task-timeline">
                {selectedTimeline.map((entry) => (
                  <li key={entry.event_id || `${entry.event_type}-${entry.timestamp}`} className="workspace-task-timeline__item">
                    <div className="workspace-task-timeline__top">
                      <span className="workspace-task-timeline__title">{sanitizeVisibleText(entry.title || entry.event_type)}</span>
                      <span className="workspace-task-timeline__status">{formatTimelineStatus(entry.status)}</span>
                    </div>
                    {entry.detail ? (
                      <div className="workspace-task-timeline__detail">{sanitizeVisibleText(entry.detail)}</div>
                    ) : null}
                    <div className="workspace-task-timeline__meta">
                      {entry.agent_id ? <span className="font-mono">{sanitizeVisibleText(entry.agent_id)}</span> : null}
                      {entry.timestamp ? <span className="tabular-nums">{formatTaskTime(entry.timestamp)}</span> : null}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>

          {showInteractionControls ? (
            <div className="workspace-task-detail__panel">
              <div className="workspace-task-detail__panel-title">Task controls</div>
              {activeIrb ? (
                <ForgeIrb canvas={activeIrb} onAction={onIrbAction} />
              ) : (
                <p className="workspace-task-detail__empty">
                  No active controls on this task. Use the composer below to continue it.
                </p>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
