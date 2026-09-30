"use client";

import { useState } from "react";
import type { Part } from "@/types/opencode";
import { approveActionLog } from "@/lib/api";
import { toast } from "@/lib/toast";
import { sanitizeVisibleText } from "@/lib/publicText";
import {
  Terminal,
  Edit3,
  PenTool,
  Eye,
  Search,
  FolderSearch,
  Folder,
  FileText,
  ListTree,
  Code2,
  Settings,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  ChevronDown,
  Check,
  X,
} from "lucide-react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { WorkspaceSigil } from "./WorkspaceSigil";

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export interface ToolPartCardProps {
  part: Extract<Part, { type: "tool" }>;
}

export function ToolPartCard({ part }: ToolPartCardProps) {
  const [expanded, setExpanded] = useState(false);

  const status = part.state.status as string;
  const stateRec = part.state as Record<string, unknown>;
  const inputObj = "input" in stateRec ? (stateRec.input as Record<string, unknown>) : {};
  const actionId = "action_id" in stateRec ? (stateRec.action_id as string) : undefined;
  const [approving, setApproving] = useState(false);
  const [viewMode, setViewMode] = useState<"tree" | "list" | "raw">("tree");
  
  let output = "";
  let errorStr = "";
  const rawOutput = ("output" in stateRec ? stateRec.output : null);
  if (status === "completed") {
    output = typeof rawOutput === "string" ? rawOutput : JSON.stringify(rawOutput, null, 2);
  } else if (status === "error" || status === "permission_denied" || status === "unauthorized") {
    errorStr = ("error" in stateRec ? String(stateRec.error) : "Action was denied or failed.");
  }

  const isListDir =
    part.tool === "list_dir" &&
    status === "completed" &&
    typeof rawOutput === "object" &&
    rawOutput !== null &&
    Array.isArray((rawOutput as Record<string, unknown>).entries);

  const listDirData = isListDir
    ? (rawOutput as {
        path?: string;
        entries?: Array<{
          name: string;
          type: "dir" | "file";
          path: string;
          size_bytes?: number;
          size_formatted?: string;
          depth?: number;
        }>;
        tree?: string;
        count?: number;
        dirs_count?: number;
        files_count?: number;
        truncated?: boolean;
      })
    : null;

  const isPendingObj = status === "awaiting_confirmation" || status === "pending_confirmation";
  const isDenied = status === "permission_denied" || status === "unauthorized" || errorStr.toLowerCase().includes("permission") || errorStr.toLowerCase().includes("denied");
  const isRunning = status === "pending" || status === "running";
  const hasOutput = status === "completed" || status === "error" || isDenied || isPendingObj;

  const getToolTheme = (toolName: string) => {
    switch (toolName) {
      case "bash": return { icon: Terminal, color: "text-blue-500", bg: "bg-blue-500/10" };
      case "edit": return { icon: Edit3, color: "text-amber-500", bg: "bg-amber-500/10" };
      case "write": return { icon: PenTool, color: "text-purple-500", bg: "bg-purple-500/10" };
      case "read": return { icon: Eye, color: "text-emerald-500", bg: "bg-emerald-500/10" };
      case "grep": return { icon: Search, color: "text-cyan-500", bg: "bg-cyan-500/10" };
      case "glob": return { icon: FolderSearch, color: "text-indigo-500", bg: "bg-indigo-500/10" };
      case "list_dir": return { icon: Folder, color: "text-amber-400", bg: "bg-amber-400/10" };
      default: return { icon: Settings, color: "text-app-text-muted", bg: "bg-app-surface-muted" };
    }
  };

  const { icon: ToolIcon, color: toolColor } = getToolTheme(part.tool);

  let statusConfig = { icon: CheckCircle2, color: "text-app-success", text: "Done" };
  if (isRunning) statusConfig = { icon: Loader2, color: "text-app-accent motion-safe:animate-spin", text: "Running…" };
  else if (isDenied) statusConfig = { icon: XCircle, color: "text-app-error", text: "Denied" };
  else if (status === "error") statusConfig = { icon: XCircle, color: "text-app-error", text: "Failed" };
  else if (isPendingObj) statusConfig = { icon: AlertTriangle, color: "text-app-warning", text: "Needs approval" };

  const StatusIcon = statusConfig.icon;

  const summaryText = sanitizeVisibleText(
    part.tool === "bash" && typeof inputObj.command === "string"
      ? inputObj.command
      : part.tool === "read" && typeof inputObj.filePath === "string"
        ? inputObj.filePath
        : part.tool === "list_dir" && typeof inputObj.path === "string"
          ? `${inputObj.path}${inputObj.depth ? ` (depth ${inputObj.depth})` : ""}`
          : Object.entries(inputObj).map(([k, v]) => `${k}=${String(v)}`).join(", "),
  );
  const visibleOutput = sanitizeVisibleText(output);
  const visibleError = sanitizeVisibleText(errorStr);

  return (
    <div
      aria-label={expanded ? `Collapse ${part.tool} details` : `Expand ${part.tool} details`}
      className={cn(
        "flex flex-col gap-2 rounded-lg border bg-app-surface-muted/30 p-3 mb-2 font-mono text-[13px] motion-safe:transition-colors",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
        expanded ? "border-app-border bg-app-surface" : "border-app-border-subtle",
        hasOutput ? "cursor-pointer" : "cursor-default"
      )}
      onClick={() => hasOutput && setExpanded(!expanded)}
      onKeyDown={hasOutput ? (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          setExpanded((current) => !current);
        }
      } : undefined}
      role={hasOutput ? "button" : undefined}
      aria-expanded={hasOutput ? expanded : undefined}
      tabIndex={hasOutput ? 0 : undefined}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3 overflow-hidden pr-4">
          <div className="relative flex items-center justify-center">
            <WorkspaceSigil kind="tool" size={18} tone="accent" />
            <span className="tool-part-card__glyph" aria-hidden="true">
              <ToolIcon className={cn("w-3.5 h-3.5", toolColor)} />
            </span>
          </div>
          <div className="flex flex-col min-w-0">
            <span className="font-semibold text-app-text">{part.tool}</span>
            <span className="truncate text-app-text-muted text-[12px] opacity-80" title={summaryText}>
              {summaryText}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div aria-label={`${part.tool} status: ${statusConfig.text}`} className={cn("flex items-center gap-1.5 px-2 py-1 rounded-md bg-app-surface border border-app-border-subtle", statusConfig.color)}>
            <StatusIcon aria-hidden="true" className="w-3.5 h-3.5" />
            <span className="text-[11px] font-medium">{statusConfig.text}</span>
          </div>
          {hasOutput && (
            <ChevronDown aria-hidden="true" className={cn("w-4 h-4 text-app-text-muted motion-safe:transition-transform motion-safe:duration-200", expanded ? "rotate-180" : "rotate-0")} />
          )}
        </div>
      </div>

      {expanded && hasOutput && (
        <div 
          className="mt-2 flex flex-col gap-3 rounded-lg bg-black/5 dark:bg-white/5 p-3 shadow-inner"
          onClick={(e) => e.stopPropagation()}
        >
          {isDenied && (
            <div className="flex items-center gap-2 text-app-error font-medium">
              <AlertTriangle className="w-4 h-4" aria-hidden="true" /> This action was blocked by security policy.
            </div>
          )}
          
          {isPendingObj && (
            <div className="flex flex-col gap-3 p-3 rounded-lg border border-app-warning/30 bg-app-warning/10">
              <div className="flex items-center gap-2 font-medium text-app-warning">
                <AlertTriangle className="w-4 h-4" aria-hidden="true" /> Waiting for your approval
              </div>
              {actionId && (
                <div className="flex gap-2">
                  <button 
                    disabled={approving}
                    onClick={async (e) => { 
                      e.stopPropagation(); setApproving(true);
                      try {
                        await approveActionLog(actionId, true);
                        toast.success(`${part.tool} approved.`);
                      } catch(err) {
                        toast.error(err instanceof Error ? err.message : "Could not approve this action.");
                        setApproving(false);
                      }
                    }}
                    type="button"
                    className="flex items-center gap-2 px-3 py-1.5 bg-app-success text-white font-medium rounded-md motion-safe:transition-colors hover:bg-app-success/90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <Check className="w-4 h-4" aria-hidden="true" /> {approving ? "Working…" : "Approve"}
                  </button>
                  <button 
                    disabled={approving}
                    onClick={async (e) => { 
                      e.stopPropagation(); setApproving(true);
                      try {
                        await approveActionLog(actionId, false);
                        toast.success(`${part.tool} rejected.`);
                      } catch(err) {
                        toast.error(err instanceof Error ? err.message : "Could not reject this action.");
                        setApproving(false);
                      }
                    }}
                    type="button"
                    className="flex items-center gap-2 px-3 py-1.5 border border-app-error text-app-error font-medium rounded-md motion-safe:transition-colors hover:bg-app-error/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <X className="w-4 h-4" aria-hidden="true" /> Reject
                  </button>
                </div>
              )}
            </div>
          )}
          
          {Object.keys(inputObj).length > 0 && (
            <div className="flex flex-col gap-1 pb-2 border-b border-app-border-subtle">
              <span className="text-[11px] font-medium text-app-text-muted">Parameters</span>
              <div className="flex flex-col gap-1 mt-1">
                {Object.entries(inputObj).map(([k, v]) => (
                  <div key={k} className="flex gap-2 text-[12px]">
                    <span className="text-app-accent font-medium shrink-0">{k}:</span>
                    <span className="text-app-text break-all opacity-90">{String(v)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {isDenied || status === "error" ? (
            <div className="whitespace-pre-wrap break-all font-mono text-[11px] leading-relaxed max-h-[400px] overflow-y-auto text-app-error">
              {visibleError}
            </div>
          ) : listDirData ? (
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-app-border-subtle">
                <div className="flex items-center gap-1">
                  {listDirData.tree ? (
                    <button
                      type="button"
                      onClick={() => setViewMode("tree")}
                      aria-pressed={viewMode === "tree"}
                      className={cn(
                        "flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium motion-safe:transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
                        viewMode === "tree"
                          ? "bg-app-accent text-white"
                          : "text-app-text-muted hover:text-app-text hover:bg-app-surface-muted"
                      )}
                    >
                      <ListTree className="w-3 h-3" aria-hidden="true" /> Tree
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => setViewMode("list")}
                    aria-pressed={viewMode === "list"}
                    className={cn(
                      "flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium motion-safe:transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
                      viewMode === "list"
                        ? "bg-app-accent text-white"
                        : "text-app-text-muted hover:text-app-text hover:bg-app-surface-muted"
                    )}
                  >
                    <FileText className="w-3 h-3" aria-hidden="true" /> List ({listDirData.entries?.length ?? 0})
                  </button>
                  <button
                    type="button"
                    onClick={() => setViewMode("raw")}
                    aria-pressed={viewMode === "raw"}
                    className={cn(
                      "flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium motion-safe:transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]",
                      viewMode === "raw"
                        ? "bg-app-accent text-white"
                        : "text-app-text-muted hover:text-app-text hover:bg-app-surface-muted"
                    )}
                  >
                    <Code2 className="w-3 h-3" aria-hidden="true" /> JSON
                  </button>
                </div>
                <div className="text-[11px] text-app-text-muted tabular-nums">
                  {typeof listDirData.dirs_count === "number" && typeof listDirData.files_count === "number"
                    ? `${listDirData.dirs_count} dirs, ${listDirData.files_count} files`
                    : `${listDirData.count ?? 0} items`}
                </div>
              </div>

              {viewMode === "tree" && listDirData.tree ? (
                <div className="p-2.5 bg-black/20 dark:bg-black/40 rounded-md font-mono text-[12px] leading-relaxed overflow-x-auto whitespace-pre text-app-text select-text border border-app-border-subtle/40 max-h-[350px]">
                  {listDirData.tree}
                </div>
              ) : viewMode === "list" ? (
                <div className="flex flex-col gap-0.5 max-h-[350px] overflow-y-auto">
                  {listDirData.entries?.map((entry, idx) => (
                    <div
                      key={`${entry.name}-${idx}`}
                      className="flex items-center justify-between gap-2 px-2 py-1 rounded hover:bg-app-surface-muted/50 text-[12px]"
                      style={{ paddingLeft: entry.depth && entry.depth > 1 ? `${(entry.depth - 1) * 16 + 8}px` : undefined }}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        {entry.type === "dir" ? (
                          <Folder className="w-3.5 h-3.5 text-app-text-muted shrink-0" aria-hidden="true" />
                        ) : (
                          <FileText className="w-3.5 h-3.5 text-app-text-muted shrink-0" aria-hidden="true" />
                        )}
                        <span className={cn("truncate", entry.type === "dir" ? "font-semibold text-app-text" : "text-app-text")}>
                          {entry.name}{entry.type === "dir" ? "/" : ""}
                        </span>
                      </div>
                      {entry.size_formatted ? (
                        <span className="text-[11px] text-app-text-muted shrink-0 font-mono tabular-nums">
                          {entry.size_formatted}
                        </span>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed max-h-[400px] overflow-y-auto text-app-text-muted">
                  {visibleOutput}
                </div>
              )}
            </div>
          ) : (
            <div className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed max-h-[400px] overflow-y-auto text-app-text-muted">
              {visibleOutput || (isPendingObj ? "" : "No output")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
