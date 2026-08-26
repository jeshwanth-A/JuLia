"use client";

import { useState } from "react";
import type { Part } from "@/types/opencode";
import { approveActionLog } from "@/lib/api";
import { sanitizeVisibleText } from "@/lib/publicText";
import { Terminal, Edit3, PenTool, Eye, Search, FolderSearch, Settings, Loader2, CheckCircle2, XCircle, AlertTriangle, ChevronDown, Check, X } from "lucide-react";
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
  
  let output = "";
  let errorStr = "";
  if (status === "completed") {
    const rawOutput = ("output" in stateRec ? stateRec.output : null);
    output = typeof rawOutput === "string" ? rawOutput : JSON.stringify(rawOutput, null, 2);
  } else if (status === "error" || status === "permission_denied" || status === "unauthorized") {
    errorStr = ("error" in stateRec ? String(stateRec.error) : "Action was denied or failed.");
  }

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
      default: return { icon: Settings, color: "text-app-text-muted", bg: "bg-app-surface-muted" };
    }
  };

  const { icon: ToolIcon, color: toolColor } = getToolTheme(part.tool);

  let statusConfig = { icon: CheckCircle2, color: "text-app-success", text: "Done" };
  if (isRunning) statusConfig = { icon: Loader2, color: "text-app-accent animate-spin", text: "Running..." };
  else if (isDenied) statusConfig = { icon: XCircle, color: "text-app-error", text: "Denied" };
  else if (status === "error") statusConfig = { icon: XCircle, color: "text-app-error", text: "Failed" };
  else if (isPendingObj) statusConfig = { icon: AlertTriangle, color: "text-app-warning", text: "Needs Approval" };

  const StatusIcon = statusConfig.icon;

  const summaryText = sanitizeVisibleText(
    part.tool === "bash" && typeof inputObj.command === "string"
      ? inputObj.command
      : part.tool === "read" && typeof inputObj.filePath === "string"
        ? inputObj.filePath
        : Object.entries(inputObj).map(([k, v]) => `${k}=${String(v)}`).join(", "),
  );
  const visibleOutput = sanitizeVisibleText(output);
  const visibleError = sanitizeVisibleText(errorStr);

  return (
    <div 
      className={cn(
        "flex flex-col gap-2 rounded-xl border bg-app-surface-muted/30 p-3 mb-2 font-mono text-[13px] transition-all duration-300",
        expanded ? "border-app-accent bg-app-surface shadow-float" : "border-app-border-subtle hover:border-app-border",
        hasOutput ? "cursor-pointer" : "cursor-default"
      )}
      onClick={() => hasOutput && setExpanded(!expanded)}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3 overflow-hidden pr-4">
          <div className="relative flex items-center justify-center">
            <WorkspaceSigil kind="tool" size={18} tone="accent" />
            <span className="tool-part-card__glyph">
              <ToolIcon className={cn("w-3.5 h-3.5", toolColor)} />
            </span>
          </div>
          <div className="flex flex-col min-w-0">
            <span className="font-semibold text-app-text capitalize tracking-wide">{part.tool}</span>
            <span className="truncate text-app-text-muted text-[12px] opacity-80" title={summaryText}>
              {summaryText}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div className={cn("flex items-center gap-1.5 px-2 py-1 rounded-md bg-app-surface border border-app-border-subtle", statusConfig.color)}>
            <StatusIcon className="w-3.5 h-3.5" />
            <span className="text-[11px] font-medium tracking-wide uppercase hidden sm:inline-block">{statusConfig.text}</span>
          </div>
          {hasOutput && (
            <ChevronDown className={cn("w-4 h-4 text-app-text-muted transition-transform duration-300", expanded ? "rotate-180" : "rotate-0")} />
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
              <AlertTriangle className="w-4 h-4" /> This action was blocked by security policies.
            </div>
          )}
          
          {isPendingObj && (
            <div className="flex flex-col gap-3 p-3 rounded-lg border border-app-warning/30 bg-app-warning/10">
              <div className="flex items-center gap-2 font-bold text-app-warning">
                <AlertTriangle className="w-4 h-4" /> Waiting for user approval to proceed
              </div>
              {actionId && (
                <div className="flex gap-2">
                  <button 
                    disabled={approving}
                    onClick={async (e) => { 
                      e.stopPropagation(); setApproving(true);
                      try { await approveActionLog(actionId, true); } catch(err) { console.error(err); setApproving(false); }
                    }}
                    className={cn("flex items-center gap-2 px-3 py-1.5 bg-app-success text-white font-bold rounded-md transition-all hover:bg-app-success/90", approving && "opacity-70 cursor-not-allowed")}
                  >
                    <Check className="w-4 h-4" /> {approving ? "Wait..." : "Approve"}
                  </button>
                  <button 
                    disabled={approving}
                    onClick={async (e) => { 
                      e.stopPropagation(); setApproving(true);
                      try { await approveActionLog(actionId, false); } catch(err) { console.error(err); setApproving(false); }
                    }}
                    className={cn("flex items-center gap-2 px-3 py-1.5 border border-app-error text-app-error font-bold rounded-md transition-all hover:bg-app-error/10", approving && "opacity-70 cursor-not-allowed")}
                  >
                    <X className="w-4 h-4" /> Reject
                  </button>
                </div>
              )}
            </div>
          )}
          
          {Object.keys(inputObj).length > 0 && (
            <div className="flex flex-col gap-1 pb-2 border-b border-app-border-subtle">
              <span className="text-[10px] uppercase tracking-wider text-app-text-muted font-bold opacity-70">Parameters</span>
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

          <div className={cn("whitespace-pre-wrap break-all font-mono text-[11px] leading-relaxed max-h-[400px] overflow-y-auto", isDenied || status === "error" ? "text-app-error" : "text-app-text-muted")}>
            {isDenied || status === "error"
              ? visibleError
              : visibleOutput || (isPendingObj ? "" : "No output")}
          </div>
        </div>
      )}
    </div>
  );
}
