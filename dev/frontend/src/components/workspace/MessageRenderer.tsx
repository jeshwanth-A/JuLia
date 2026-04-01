"use client";

import React, { useState } from "react";
import type { Message, Part } from "@/types/opencode";
import { ToolPartCard } from "./ToolPartCard";
import { ProposalCard } from "./ProposalCard";
import { HighlightedCode } from "@/components/common/HighlightedCode";
import { normalizeCodeLanguage } from "@/lib/syntax";
import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";
import { Brain, ChevronRight, CheckCircle2 } from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { WorkspaceSigil } from "./WorkspaceSigil";

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const CODE_BLOCK_PATTERN = /```([\w+-]*)\n?([\s\S]*?)```/g;

/**
 * Patterns that must never appear in public responses.
 * Matches the visibility firewall from response_envelope_v1.py.
 */
const HIDDEN_BLOCK_PATTERNS = [
  /<system-reminder>[\s\S]*?<\/system-reminder>/gi,
  /<internal-planner>[\s\S]*?<\/internal-planner>/gi,
];

const FORBIDDEN_PATTERNS = [
  "<system-reminder>",
  "</system-reminder>",
  "SYSTEM REMINDER:",
  "<internal-planner>",
  "</internal-planner>",
];

function sanitizePublicText(text: string): string {
  let cleaned = text;
  for (const pattern of HIDDEN_BLOCK_PATTERNS) {
    cleaned = cleaned.replace(pattern, "");
  }
  for (const pattern of FORBIDDEN_PATTERNS) {
    while (cleaned.includes(pattern)) {
      cleaned = cleaned.replace(pattern, "");
    }
  }
  return cleaned.trim();
}

function renderTextWithCodeBlocks(text: string) {
  const sanitized = sanitizePublicText(text);
  if (!sanitized) return [];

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
      <div className="chat-msg__code my-3 rounded-xl overflow-hidden shadow-soft border border-app-border" key={`code-${index}`}>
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
  showReasoning?: boolean;
  thinkingDisplay?: "collapsible" | "expanded" | "hidden";
  showToolDetails?: boolean;
  showGovernedProgress?: boolean;
  annotations?: Record<string, unknown>[];
  onProposalApproved?: () => void;
  onInteractionSubmit?: (
    canvas: ResponseInteractionCanvas,
    action: InteractionAction,
    state: Record<string, unknown>,
  ) => void;
}

export function MessageRenderer({
  parts,
  showReasoning = true,
  thinkingDisplay = "collapsible",
  showToolDetails = true,
  showGovernedProgress = false,
  annotations,
  onProposalApproved,
  onInteractionSubmit,
}: MessageRendererProps) {
  void onInteractionSubmit;
  const [reasoningExpanded, setReasoningExpanded] = useState<Record<string, boolean>>({});
  const hasPendingProposal = Boolean(
    annotations?.some((anno) => {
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
    annotations?.some((anno) => anno.schema === "response_interaction_v1"),
  );

  const toggleReasoning = (id: string) => {
    setReasoningExpanded((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="flex flex-col gap-2 relative z-10">
      {annotations && annotations.length > 0 && (
        <div className={cn("flex flex-col gap-2", parts.length > 0 ? "mb-2" : "mb-0")}>
          {annotations.map((anno, idx) => {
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

            /* ─ Canonical interaction canvas ─ */
            if (anno.schema === "response_interaction_v1") {
              return null;
            }

            /* ─ Unknown annotation — skip ─ */
            return null;
          })}
        </div>
      )}
      {parts.length === 0 && (!annotations || annotations.length === 0) && <div className="chat-msg__body opacity-50 italic">Empty message.</div>}
      {parts.map((part) => {
        switch (part.type) {
          case "text":
            return <div key={part.id} className="part-text text-app-text">{renderTextWithCodeBlocks(part.text)}</div>;
          case "reasoning":
            if (!showReasoning || thinkingDisplay === "hidden") {
              return null;
            }
            const isCollapsible = thinkingDisplay === "collapsible";
            const isExpanded = thinkingDisplay === "expanded" || Boolean(reasoningExpanded[part.id]);
            return (
              <div key={part.id} className="my-3 rounded-r-xl border-l-[3px] border-app-accent bg-gradient-to-r from-app-surface-muted/60 to-transparent transition-all duration-300">
                <button
                  className={cn(
                    "flex items-center gap-2.5 w-full text-left p-3 outline-none transition-colors",
                    isCollapsible ? "cursor-pointer hover:bg-app-surface-muted/40" : "cursor-default",
                    isExpanded ? "pb-2" : ""
                  )}
                  onClick={isCollapsible ? () => toggleReasoning(part.id) : undefined}
                >
                  {isCollapsible ? (
                    <ChevronRight className={cn("w-4 h-4 text-app-accent transition-transform duration-300", isExpanded ? "rotate-90" : "")} />
                  ) : (
                    <div className="w-1.5 h-1.5 rounded-full bg-app-accent ml-1" />
                  )}
                  <Brain className="w-5 h-5 text-app-accent opacity-90" />
                  <span className="font-semibold text-app-accent text-[13.5px] tracking-wide">Thinking Process</span>
                </button>
                
                <div 
                  className={cn(
                    "grid transition-all duration-300 ease-in-out",
                    isExpanded ? "grid-rows-[1fr] opacity-100 mb-3" : "grid-rows-[0fr] opacity-0"
                  )}
                >
                  <div className="overflow-hidden">
                    <div className="px-10 pb-2 text-[13.5px] text-app-text-muted whitespace-pre-wrap leading-[1.65]">
                      {part.text}
                    </div>
                  </div>
                </div>
              </div>
            );
          case "tool":
            if (!showToolDetails) {
              return null;
            }
            return <ToolPartCard key={part.id} part={part} />;
          case "step-start":
            return <div key={part.id} className="my-4 h-px w-full bg-gradient-to-r from-transparent via-app-border to-transparent opacity-60"></div>;
          case "step-finish":
            return (
              <div key={part.id} className="flex justify-between items-center text-[12px] text-app-text-muted bg-app-surface-muted/30 px-3 py-1.5 rounded-md border border-app-border-subtle">
                <span className="flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-app-success" /> Step finished</span>
                <span className="font-mono">${part.cost?.toFixed(4) || "0.0000"} <span className="opacity-40">|</span> {part.tokens?.input || 0} in <span className="opacity-40">·</span> {part.tokens?.output || 0} out</span>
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
              <div key={part.id} className="flex items-center gap-2 p-2 border border-app-border bg-app-surface rounded-lg w-fit text-[13px] shadow-sm transition-transform hover:-translate-y-0.5">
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
