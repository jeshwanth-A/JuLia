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
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkBreaks from "remark-breaks";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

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

function sanitizeInsideTextCommands(mathStr: string): string {
  const cmdRegex = /\\(text(?:bf|it|sf|tt|rm|normal|sc|sl)?|mathrm|mathbf|mathit|mathsf|mathtt|operatorname)\s*\{/g;
  let result = "";
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = cmdRegex.exec(mathStr)) !== null) {
    const startIdx = match.index;
    const braceStart = startIdx + match[0].length;
    result += mathStr.slice(lastIndex, braceStart);

    let depth = 1;
    let i = braceStart;
    while (i < mathStr.length && depth > 0) {
      const ch = mathStr[i];
      if (ch === "\\" && i + 1 < mathStr.length) {
        i += 2;
        continue;
      }
      if (ch === "{") {
        depth++;
      } else if (ch === "}") {
        depth--;
      }
      if (depth > 0) {
        i++;
      }
    }

    const body = mathStr.slice(braceStart, i);
    const sanitizedBody = body
      .replace(/(?<!\\)&/g, "\\&")
      .replace(/(?<!\\)%/g, "\\%")
      .replace(/(?<!\\)#/g, "\\#")
      .replace(/(?<!\\)_/g, "\\_");

    result += sanitizeInsideTextCommands(sanitizedBody);
    result += "}";
    lastIndex = i + 1;
    cmdRegex.lastIndex = lastIndex;
  }

  result += mathStr.slice(lastIndex);
  return result;
}

function normalizeMathInMarkdown(text: string): string {
  if (!text) return "";

  // 1. Protect standalone currency from being treated as inline math delimiters:
  // e.g. "$100 and $200" -> "\$100 and \$200"
  let processed = text.replace(
    /(^|[\s(])\$(\d+(?:,\d{3})*(?:\.\d+)?)(?=[\s/\\).,;:!?]|$)/g,
    (m, g1, g2) => `${g1}\\$${g2}`,
  );

  // 2. Normalize display math \[ ... \] -> $$ ... $$
  processed = processed.replace(/\\\[([\s\S]*?)\\\]/g, (_, inner) => `\n\n$$\n${inner.trim()}\n$$\n\n`);

  // 3. Normalize inline math \( ... \) -> $ ... $
  processed = processed.replace(/\\\(([\s\S]*?)\\\)/g, (_, inner) => `$${inner.trim()}$`);

  // 4. Sanitize unescaped characters inside \text{...} in display math $$...$$
  // Format with block delimiters so remark-math and rehype-katex render .katex-display
  processed = processed.replace(/\$\$([\s\S]*?)\$\$/g, (_, inner) => {
    return `\n\n$$\n${sanitizeInsideTextCommands(inner.trim())}\n$$\n\n`;
  });

  // 5. Sanitize unescaped characters inside \text{...} in inline math $...$
  processed = processed.replace(/(?<!\$)\$([^\$\n]+?)\$(?!\$)/g, (_, inner) => {
    return `$${sanitizeInsideTextCommands(inner)}$`;
  });

  return processed;
}

function MarkdownText({ content }: { content: string }) {
  const normalizedContent = normalizeMathInMarkdown(content);
  return (
    <div className="chat-msg__text chat-msg__markdown my-1 w-full min-w-0 max-w-full">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          h1({ children }) {
            return <h1 className="text-xl font-bold mt-4 mb-2 text-app-text first:mt-0">{children}</h1>;
          },
          h2({ children }) {
            return <h2 className="text-lg font-semibold mt-3 mb-1.5 text-app-text first:mt-0">{children}</h2>;
          },
          h3({ children }) {
            return <h3 className="text-base font-semibold mt-2.5 mb-1 text-app-text first:mt-0">{children}</h3>;
          },
          h4({ children }) {
            return <h4 className="text-sm font-semibold mt-2 mb-1 text-app-text first:mt-0">{children}</h4>;
          },
          p({ children }) {
            return <p className="mb-2 leading-relaxed last:mb-0">{children}</p>;
          },
          ul({ children }) {
            return <ul className="list-disc pl-5 mb-2 space-y-1">{children}</ul>;
          },
          ol({ children }) {
            return <ol className="list-decimal pl-5 mb-2 space-y-1">{children}</ol>;
          },
          li({ children }) {
            return <li className="leading-relaxed">{children}</li>;
          },
          strong({ children }) {
            return <strong className="font-semibold text-app-text">{children}</strong>;
          },
          blockquote({ children }) {
            return (
              <blockquote className="border-l-2 border-app-accent/60 pl-3 my-2 italic text-app-text-muted">
                {children}
              </blockquote>
            );
          },
          table({ children }) {
            return (
              <div
                className="overflow-x-auto w-full max-w-full min-w-0 my-3 rounded-lg border border-app-border-subtle bg-app-surface/50"
                style={{ scrollbarWidth: "thin" }}
              >
                <table className="min-w-full divide-y divide-app-border-subtle text-[13px] text-left">
                  {children}
                </table>
              </div>
            );
          },
          thead({ children }) {
            return <thead className="bg-app-surface-muted/70 text-app-text font-semibold">{children}</thead>;
          },
          tbody({ children }) {
            return <tbody className="divide-y divide-app-border-subtle/50">{children}</tbody>;
          },
          tr({ children }) {
            return <tr className="hover:bg-app-surface-muted/30 motion-safe:transition-colors">{children}</tr>;
          },
          th({ children }) {
            return <th className="px-3 py-2 text-xs font-semibold text-app-text-muted">{children}</th>;
          },
          td({ children }) {
            return <td className="px-3 py-2 text-app-text">{children}</td>;
          },
          code({ className, children, ...props }) {
            const isInline = !className && !String(children).includes("\n");
            if (isInline) {
              return (
                <code
                  className="px-1.5 py-0.5 rounded bg-app-surface-muted border border-app-border-subtle text-app-text font-mono text-[13px] break-words [overflow-wrap:anywhere]"
                  {...props}
                >
                  {children}
                </code>
              );
            }
            const match = /language-(\w+)/.exec(className || "");
            const lang = match ? match[1] : "text";
            return (
              <div className="chat-msg__code my-3 rounded-lg overflow-hidden border border-app-border-subtle w-full max-w-full min-w-0">
                <div className="flex items-center justify-between px-4 py-1.5 bg-black/80 text-white/70 text-[12px] font-mono">
                  <span>{lang}</span>
                </div>
                <HighlightedCode
                  className="chat-msg__code-pre chat-msg__code-pre--highlighted text-[13px]"
                  code={String(children).replace(/\n$/, "")}
                  language={lang}
                />
              </div>
            );
          },
          hr() {
            return <hr className="my-4 border-app-border-subtle" />;
          },
          a({ href, children }) {
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="text-app-accent underline hover:opacity-80 motion-safe:transition-opacity rounded-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              >
                {children}
              </a>
            );
          },
        }}
      >
        {normalizedContent}
      </ReactMarkdown>
    </div>
  );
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
      <MarkdownText key={`text-${index}`} content={segment.value} />
    ) : (
      <div className="chat-msg__code my-3 rounded-lg overflow-hidden border border-app-border-subtle w-full max-w-full min-w-0" key={`code-${index}`}>
        <div className="flex items-center justify-between px-4 py-1.5 bg-black/80 text-white/70 text-[12px] font-mono">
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
    <div className="flex flex-col gap-2 relative z-10 w-full min-w-0 max-w-full">
      {visibleAnnotations && visibleAnnotations.length > 0 && (
        <div className={cn("flex flex-col gap-2 w-full min-w-0 max-w-full", parts.length > 0 ? "mb-2" : "mb-0")}>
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
              <div key={part.id} className="part-text text-app-text w-full min-w-0 max-w-full">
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
            return <div key={part.id} className="my-4 h-px w-full bg-app-border-subtle" aria-hidden="true"></div>;
          case "step-finish":
            return (
              <div key={part.id} className="flex justify-between items-center gap-2 text-[12px] text-app-text-muted bg-app-surface-muted/30 px-3 py-1.5 rounded-md border border-app-border-subtle">
                <span className="flex items-center gap-1.5 min-w-0"><CheckCircle2 className="w-3.5 h-3.5 text-app-success shrink-0" aria-hidden="true" /> Step finished</span>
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
              <div key={part.id} className="flex items-center gap-2 p-2.5 border border-dashed border-app-accent/40 bg-app-accent/5 rounded-md text-[13px] font-mono text-app-accent">
                <WorkspaceSigil kind="tool" size={16} tone="accent" />
                <span className="min-w-0 truncate" title={part.files?.join(", ") || "files"}>Patch applied to {part.files?.join(", ") || "files"}</span>
              </div>
            );
          case "file":
            return (
              <div key={part.id} className="flex items-center gap-2 p-2 border border-app-border-subtle bg-app-surface rounded-md w-fit text-[13px]">
                <WorkspaceSigil kind="file" size={16} tone="muted" />
                <span className="font-medium text-app-text max-w-full truncate" title={part.filename || "File"}>{part.filename || "File"}</span>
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
