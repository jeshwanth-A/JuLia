"use client";

import React, { useState } from "react";
import type { Message, Part } from "@/types/opencode";
import { ProposalCard } from "./ProposalCard";
import { HighlightedCode } from "@/components/common/HighlightedCode";
import { isHiddenSyntheticTextPart, sanitizeVisibleText } from "@/lib/publicText";
import { normalizeCodeLanguage } from "@/lib/syntax";
import type { ForgeIrbActionHandler } from "@/types/forgeIrb";
import { normalizeForgeIrbCanvas } from "@/types/forgeIrb";
import { normalizeHierarchyRun } from "@/types/hierarchyAgent";
import { normalizeMultiAgentRunGraph } from "@/types/multiAgentGraph";
import { normalizeSuperMultiAgentRunGraph } from "@/types/superMultiAgentGraph";
import { CheckCircle2 } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { WorkspaceSigil } from "./WorkspaceSigil";
import { ThinkingDisplay } from "./ThinkingDisplay";
import { ToolExecutionDisplay } from "./ToolExecutionDisplay";
import { ForgeIrbInline } from "./irb/ForgeIrbInline";
import { HierarchyEventLoopAttachment } from "./HierarchyEventLoopAttachment";
import { MultiAgentGraphView } from "./MultiAgentGraphView";
import { SuperMultiAgentGraphView } from "./SuperMultiAgentGraphView";

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const CODE_BLOCK_PATTERN = /```([\w+-]*)\n?([\s\S]*?)```/g;

type LegacyToolCallSummary = {
  count: number;
  names: string[];
};

function getLegacyToolCallSummary(text: string): LegacyToolCallSummary | null {
  const sanitized = sanitizeVisibleText(text);
  if (!sanitized || !sanitized.startsWith("[") || !sanitized.endsWith("]")) {
    return null;
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(sanitized);
  } catch {
    return null;
  }

  if (!Array.isArray(parsed) || parsed.length === 0) {
    return null;
  }

  const names: string[] = [];
  for (const item of parsed) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      return null;
    }
    const record = item as Record<string, unknown>;
    const name = typeof record.name === "string" ? record.name.trim() : "";
    const args = record.arguments;
    if (!name || (args !== undefined && (typeof args !== "object" || args === null || Array.isArray(args)))) {
      return null;
    }
    names.push(name);
  }

  return { count: names.length, names: names.slice(0, 3) };
}

function LegacyToolCallNotice({ summary }: { summary: LegacyToolCallSummary }) {
  const overflowCount = summary.count - summary.names.length;
  const toolList = summary.names.join(", ");
  const detail = toolList
    ? `Requested ${toolList}${overflowCount > 0 ? ` and ${overflowCount} more` : ""}.`
    : "Requested workspace tools.";

  return (
    <div className="chat-msg__legacy-tool-call" role="note" aria-label="Legacy tool request captured">
      <WorkspaceSigil kind="tool" size={16} tone="accent" />
      <span className="chat-msg__legacy-tool-call-copy">
        <strong>Tool request captured</strong>
        <span>{detail} This older transcript entry was an internal tool call, not a user-facing reply.</span>
      </span>
    </div>
  );
}

function dedupeIrbAnnotations(
  annotations?: Record<string, unknown>[],
): Record<string, unknown>[] | undefined {
  if (!Array.isArray(annotations) || annotations.length === 0) {
    return undefined;
  }
  const seenIrbIds = new Set<string>();
  const rows = annotations.filter((annotation) => {
    const canvas = normalizeForgeIrbCanvas(annotation);
    if (!canvas) {
      return true;
    }
    const key = canvas.irb_id || `${canvas.session_id}:${canvas.turn_id || canvas.title}`;
    if (seenIrbIds.has(key)) {
      return false;
    }
    seenIrbIds.add(key);
    return true;
  });
  return rows.length > 0 ? rows : undefined;
}

function renderTextWithCodeBlocks(text: string, options?: { collapseLegacyToolJson?: boolean }) {
  const sanitized = sanitizeVisibleText(text);
  if (!sanitized) return [];

  if (options?.collapseLegacyToolJson) {
    const legacyToolCall = getLegacyToolCallSummary(sanitized);
    if (legacyToolCall) {
      return [<LegacyToolCallNotice key="legacy-tool-call" summary={legacyToolCall} />];
    }
  }

  const segments: Array<{ kind: "text"; value: string } | { kind: "code"; value: string; language: string }> = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  CODE_BLOCK_PATTERN.lastIndex = 0;

  while ((match = CODE_BLOCK_PATTERN.exec(sanitized)) !== null) {
    if (match.index > lastIndex) {
      segments.push({ kind: "text", value: sanitized.slice(lastIndex, match.index) });
    }
    const language = normalizeCodeLanguage(match[1] ?? "text");
    segments.push({ kind: "code", value: (match[2] ?? "").replace(/\n$/, ""), language });
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < sanitized.length) {
    segments.push({ kind: "text", value: sanitized.slice(lastIndex) });
  }
  if (!segments.length) {
    segments.push({ kind: "text", value: sanitized });
  }

  return segments.map((segment, index) =>
    segment.kind === "text" ? (
      <div className="chat-msg__text whitespace-pre-wrap leading-[1.6] text-[15px] my-1" key={`text-${index}`}>
        {segment.value}
      </div>
    ) : (
      <div className="chat-msg__code my-3 rounded-xl overflow-hidden shadow-soft border-none" key={`code-${index}`}>
        <div className="flex items-center justify-between px-4 py-1.5 bg-black/80 text-white/70 text-[12px] font-mono tracking-wide">
          <span>{segment.language}</span>
        </div>
        <HighlightedCode
          className="chat-msg__code-pre chat-msg__code-pre--highlighted text-[13px]"
          code={segment.value}
          language={segment.language}
        />
      </div>
    )
  );
}

export interface MessageRendererProps {
  message: Message;
  parts: Part[];
  defaultIrbExpanded?: boolean;
  showReasoning?: boolean;
  thinkingDisplay?: "collapsible" | "expanded" | "hidden";
  showTokenUsage?: boolean;
  showToolDetails?: boolean;
  showGovernedProgress?: boolean;
  annotations?: Record<string, unknown>[];
  onProposalApproved?: () => void;
  onIrbAction?: ForgeIrbActionHandler;
}

export function MessageRenderer({
  message,
  parts,
  defaultIrbExpanded,
  showReasoning = true,
  thinkingDisplay = "collapsible",
  showTokenUsage = true,
  showToolDetails = true,
  showGovernedProgress = false,
  annotations,
  onProposalApproved,
  onIrbAction,
}: MessageRendererProps) {
  const [reasoningExpanded, setReasoningExpanded] = useState<Record<string, boolean>>({});
  const visibleAnnotations = dedupeIrbAnnotations(annotations);
  const hasPendingProposal = Boolean(
    visibleAnnotations?.some((anno) => {
      const proposal =
        typeof anno.proposal_selection === "object" &&
        anno.proposal_selection !== null &&
        !Array.isArray(anno.proposal_selection)
          ? (anno.proposal_selection as Record<string, unknown>)
          : null;
      return String(proposal?.state || "").trim().toLowerCase() === "propose";
    }),
  );

  const hasInteractionCanvas = Boolean(
    visibleAnnotations?.some((anno) => normalizeForgeIrbCanvas(anno) !== null),
  );

  const toggleReasoning = (id: string) => {
    setReasoningExpanded((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="flex flex-col gap-2 relative z-10">
      {visibleAnnotations && visibleAnnotations.length > 0 && (
        <div className={cn("flex flex-col gap-2", parts.length > 0 ? "mb-2" : "mb-0")}>
          {visibleAnnotations.map((anno, idx) => {
            /* ─ Proposal / scope card ─ */
            if (
              anno._type === "selection_state" ||
              "proposal_selection" in anno ||
              "execution_scope" in anno
            ) {
              // If this message also contains an interaction canvas, skip the proposal card
              // to avoid showing duplicate tool lists
              if (hasInteractionCanvas) return null;
              return (
                <ProposalCard
                  key={`anno-${idx}`}
                  state={anno}
                  onApprove={onProposalApproved}
                  showGovernedProgress={showGovernedProgress}
                />
              );
            }

            /* ─ Governed progress annotation ─ */
            if (anno._type === "task_graph_progress" || "graph_id" in anno) {
              if (!showGovernedProgress) {
                return null;
              }
              if (hasPendingProposal) {
                return null;
              }
              return <GovernedProgressView key={`anno-${idx}`} state={anno} />;
            }

            /* - Hierarchy run (Child / Parent / God) as clickable event-loop attachment - */
            const hierarchyRun = normalizeHierarchyRun(anno);
            if (hierarchyRun) {
              const live =
                ["running", "idle", "queued", "waiting_user", "waiting"].includes(
                  hierarchyRun.status.toLowerCase(),
                ) ||
                hierarchyRun.nodes.some((n) =>
                  ["running", "queued"].includes(n.status.toLowerCase()),
                );
              return (
                <HierarchyEventLoopAttachment
                  key={`anno-${idx}`}
                  live={live}
                  run={hierarchyRun}
                />
              );
            }

            /* - Multi Agent run graph (legacy) - */
            const multiAgentGraph = normalizeMultiAgentRunGraph(anno);
            if (multiAgentGraph) {
              return (
                <MultiAgentGraphView
                  graph={multiAgentGraph}
                  key={`anno-${idx}`}
                />
              );
            }

            /* - Super Multi Agent recursive run graph (legacy) - */
            const superMultiAgentGraph = normalizeSuperMultiAgentRunGraph(anno);
            if (superMultiAgentGraph) {
              return (
                <SuperMultiAgentGraphView
                  graph={superMultiAgentGraph}
                  key={`anno-${idx}`}
                />
              );
            }

            /* ─ Canonical interaction canvas ─ */
            const canvas = normalizeForgeIrbCanvas(anno);
            if (canvas) {
              return (
                <ForgeIrbInline
                  canvas={canvas}
                  defaultExpanded={defaultIrbExpanded}
                  key={`anno-${idx}`}
                  onAction={onIrbAction}
                />
              );
            }

            /* ─ Unknown annotation — skip ─ */
            return null;
          })}
        </div>
      )}
      {parts.length === 0 && (!visibleAnnotations || visibleAnnotations.length === 0) && <div className="chat-msg__body opacity-50 italic">Empty message.</div>}
      {parts.map((part) => {
        if (isHiddenSyntheticTextPart(part)) {
          return null;
        }
        switch (part.type) {
          case "text":
            return (
              <div key={part.id} className="part-text text-app-text">
                {renderTextWithCodeBlocks(part.text, { collapseLegacyToolJson: message.role === "assistant" })}
              </div>
            );
          case "reasoning":
            if (!showReasoning || thinkingDisplay === "hidden") {
              return null;
            }
            const isCollapsible = thinkingDisplay === "collapsible";
            const isExpanded = thinkingDisplay === "expanded" || Boolean(reasoningExpanded[part.id]);
            return (
              <ThinkingDisplay
                key={part.id}
                collapsible={isCollapsible}
                expanded={isExpanded}
                text={part.text}
                onToggle={() => toggleReasoning(part.id)}
              />
            );
          case "tool":
            if (!showToolDetails) {
              return null;
            }
            return <ToolExecutionDisplay key={part.id} part={part} />;
          case "step-start":
            return <div key={part.id} className="my-4 h-px w-full bg-gradient-to-r from-transparent via-app-border to-transparent opacity-60"></div>;
          case "step-finish":
            return (
              <div key={part.id} className="flex justify-between items-center text-[12px] text-app-text-muted bg-app-surface-muted/30 px-3 py-1.5 rounded-md border-none-subtle">
                <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-app-success" /> Step finished</span>
                <span className="font-mono">
                  ${part.cost?.toFixed(4) || "0.0000"}
                  {showTokenUsage ? (
                    <>
                      {" "}
                      <span className="opacity-40">|</span> {part.tokens?.input || 0} in{" "}
                      <span className="opacity-40">·</span> {part.tokens?.output || 0} out
                    </>
                  ) : null}
                </span>
              </div>
            );
          case "patch":
            return (
              <div key={part.id} className="flex items-center gap-2 p-2.5 border border-dashed border-app-accent/40 bg-app-accent/5 rounded-lg text-[13px] font-mono text-app-accent">
                <WorkspaceSigil kind="tool" size={16} tone="accent" />
                <span>Patch applied to {part.files?.join(", ") || "files"}</span>
              </div>
            );
          case "file":
            return (
              <div key={part.id} className="flex items-center gap-2 p-2 border-none bg-app-surface rounded-lg w-fit text-[13px] shadow-sm transition-transform hover:-translate-y-0.5">
                <WorkspaceSigil kind="file" size={16} tone="muted" />
                <span className="font-medium text-app-text">{part.filename || "File"}</span>
              </div>
            );
          default:
            return <div key={part.id} className="hidden">Unknown part</div>;
        }
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Governed Progress View                                             */
/* ------------------------------------------------------------------ */

function GovernedProgressView({ state }: { state: Record<string, unknown> }) {
  const graphId = String(state.graph_id || "");
  const totalNodes = typeof state.total_nodes === "number" ? state.total_nodes : 0;
  const completedNodes = typeof state.completed_nodes === "number" ? state.completed_nodes : 0;
  const activeNode = typeof state.active_node === "string" ? state.active_node : "";
  const nodes = Array.isArray(state.nodes) ? (state.nodes as Array<{ node_id: string; status: string }>) : [];
  const progress = totalNodes > 0 ? Math.round((completedNodes / totalNodes) * 100) : 0;

  if (!graphId && nodes.length === 0 && totalNodes === 0) return null;

  return (
    <div className="governed-progress">
      <div className="governed-progress__header">
        ⚡ Governed Execution{graphId ? ` — ${graphId}` : ""}
      </div>
      {totalNodes > 0 && (
        <div className="governed-progress__bar-track">
          <div className="governed-progress__bar-fill" style={{ width: `${progress}%` }} />
        </div>
      )}
      {nodes.length > 0 && (
        <div className="governed-progress__nodes">
          {nodes.map((node) => {
            const isActive = node.node_id === activeNode || node.status === "running";
            const isDone = node.status === "completed" || node.status === "done";
            const cls = [
              "governed-progress__node",
              isActive ? "governed-progress__node--active" : "",
              isDone ? "governed-progress__node--done" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return (
              <span key={node.node_id} className={cls}>
                {node.node_id}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}
