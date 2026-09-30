import React, { useState, useEffect, useCallback } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import { useBrainStatus } from "@/hooks/useBrainStatus";
import { JULIA_RUNTIME_COPY, formatModelLabelWithToolCapability } from "@/lib/juliaRuntime";
import { useWorkspaceState } from "../WorkspaceStateContext";

const BRAIN_STATE_STYLES: Record<string, { dot: string; label: string }> = {
  connected: { dot: "bg-green-500", label: "Connected" },
  degraded: { dot: "bg-amber-500", label: "Degraded" },
  misconfigured: { dot: "bg-red-500", label: "Misconfigured" },
  unauthorized: { dot: "bg-red-500", label: "Unauthorized" },
  disconnected: { dot: "bg-slate-400", label: "Disconnected" },
};

export function AgentStatusBar() {
  const {
    state: opencode,
    selectSession,
    createSession,
    updateSessionTitle,
    setCurrentAgent,
    setCurrentModel,
    setCurrentVariant,
    abortSession,
  } = useOpenCodeContext();

  const [sessionTitleDraft, setSessionTitleDraft] = useState("");
  const { brainStatus, loading: brainStatusLoading } = useBrainStatus();
  const { setActionLogsOverlayOpen } = useWorkspaceState();
  const connectionState = (brainStatus?.connection_state || "").toLowerCase().trim();
  const brainStyle = BRAIN_STATE_STYLES[connectionState] ?? {
    dot: "bg-slate-400",
    label: connectionState || "Unknown",
  };
  const brainLabel = brainStatus?.label || brainStatus?.brain_id || (brainStatusLoading ? "Loading…" : "No active brain");
  const brainTooltip = brainStatus
    ? [
        `Active brain: ${brainStatus.brain_id || "none"}`,
        `Mode: ${brainStatus.mode || "embedded"}`,
        `State: ${brainStatus.connection_state || "unknown"}`,
        brainStatus.fallback_target ? `Fallback target: ${brainStatus.fallback_target}` : "",
        brainStatus.delegation_active ? "Delegation is active." : "",
      ]
        .filter(Boolean)
        .join("\n")
    : "No orchestration kernel connected";

  useEffect(() => {
    setSessionTitleDraft(opencode.session?.title ?? "");
  }, [opencode.session?.id, opencode.session?.title]);

  const commitSessionTitle = useCallback(async () => {
    const sessionID = opencode.session?.id;
    if (!sessionID) return;
    const nextTitle = sessionTitleDraft.trim();
    const currentTitle = (opencode.session?.title ?? "").trim();
    if (!nextTitle || nextTitle === currentTitle) {
      setSessionTitleDraft(opencode.session?.title ?? "");
      return;
    }
    await updateSessionTitle(sessionID, nextTitle);
  }, [opencode.session?.id, opencode.session?.title, sessionTitleDraft, updateSessionTitle]);

  const modelOptions = opencode.supportedModels.map((model) => ({
    value: `${model.providerID}/${model.id}`,
    label: formatModelLabelWithToolCapability(model),
  }));
  const selectedModel = opencode.supportedModels.find(
    (model) => `${model.providerID}/${model.id}` === opencode.currentModel,
  ) as ({ variants?: Record<string, unknown> } & (typeof opencode.supportedModels)[number]) | undefined;
  const variantOptions = Object.keys(selectedModel?.variants ?? {});
  const preferredAgents = opencode.agents.filter((agent) => agent.name === "build" || agent.name === "plan");

  // Session input / output tokens (message.tokens preferred, else step-finish)
  const sessionTokens = opencode.messages.reduce(
    (acc, msg) => {
      const msgTokens = (msg as { tokens?: { input?: number; output?: number } }).tokens;
      if (msgTokens && ((msgTokens.input || 0) > 0 || (msgTokens.output || 0) > 0)) {
        acc.input += msgTokens.input || 0;
        acc.output += msgTokens.output || 0;
        return acc;
      }
      const parts = opencode.parts.get(msg.id) || [];
      parts.forEach((p) => {
        if (p.type === "step-finish" && p.tokens) {
          acc.input += p.tokens.input || 0;
          acc.output += p.tokens.output || 0;
        }
      });
      return acc;
    },
    { input: 0, output: 0 },
  );

  return (
    <div className="flex items-center justify-between shrink-0 px-4 py-2 text-sm text-[var(--app-foreground-muted)] bg-[var(--app-surface-subtle)] border-b border-[var(--app-border)]">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex items-center gap-2 font-medium">
          <span
            aria-hidden="true"
            className={`w-2 h-2 rounded-full ${opencode.connected ? "bg-green-500" : "bg-red-500"}`}
          />
          {opencode.connected ? JULIA_RUNTIME_COPY.runtimeConnected : JULIA_RUNTIME_COPY.runtimeDisconnected}
        </span>

        <span
          className="flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-full border border-[var(--app-border)]"
          title={brainTooltip}
        >
          <span
            aria-hidden="true"
            className={`w-1.5 h-1.5 rounded-full ${brainStyle.dot}`}
          />
          {brainLabel}
          {brainStatus && (
            <span className="text-[10px] opacity-70">
              {brainStyle.label}
            </span>
          )}
        </span>

        <button
          type="button"
          onClick={() => setActionLogsOverlayOpen(true)}
          className="flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border border-[var(--app-border)] bg-[var(--app-surface-hover)] hover:bg-[var(--app-surface-active)] transition-colors"
          title="View Action Logs"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-3 h-3">
            <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
            <line x1="16" y1="2" x2="16" y2="6" />
            <line x1="8" y1="2" x2="8" y2="6" />
            <line x1="3" y1="10" x2="21" y2="10" />
          </svg>
          Action Logs
        </button>

        <select
          aria-label="Session"
          value={opencode.session?.id || ""}
          onChange={(e) => (e.target.value ? selectSession(e.target.value) : createSession())}
          className="px-2 py-1 bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium cursor-pointer outline-none focus:ring-1 focus:ring-[var(--app-accent)]"
        >
          {opencode.sessions.map((sessionItem) => (
            <option key={sessionItem.id} value={sessionItem.id}>
              {sessionItem.title || "Untitled Session"}
            </option>
          ))}
          <option value="">+ New Session</option>
        </select>

        <input
          aria-label="Session title"
          value={sessionTitleDraft}
          onChange={(event) => setSessionTitleDraft(event.target.value)}
          onBlur={() => {
            void commitSessionTitle();
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              void commitSessionTitle();
            } else if (event.key === "Escape") {
              event.preventDefault();
              setSessionTitleDraft(opencode.session?.title ?? "");
            }
          }}
          placeholder="Session title"
          className="px-2 py-1 min-w-[180px] max-w-[260px] bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium outline-none focus:ring-1 focus:ring-[var(--app-accent)]"
        />

        <select
          aria-label="Agent"
          value={opencode.currentAgent}
          onChange={(event) => setCurrentAgent(event.target.value)}
          className="px-2 py-1 bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium cursor-pointer outline-none focus:ring-1 focus:ring-[var(--app-accent)]"
        >
          {preferredAgents.length === 0 && <option value="">No agents</option>}
          {preferredAgents.map((agent) => (
            <option key={agent.name} value={agent.name}>
              {agent.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Model"
          value={opencode.currentModel}
          onChange={(event) => setCurrentModel(event.target.value)}
          className="px-2 py-1 max-w-[240px] bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium cursor-pointer outline-none focus:ring-1 focus:ring-[var(--app-accent)]"
        >
          {modelOptions.length === 0 && <option value="">No supported models</option>}
          {modelOptions.map((modelOption) => (
            <option key={modelOption.value} value={modelOption.value}>
              {modelOption.label}
            </option>
          ))}
        </select>

        {variantOptions.length > 0 && (
          <select
            aria-label="Reasoning effort"
            value={opencode.currentVariant}
            onChange={(event) => setCurrentVariant(event.target.value)}
            className="px-2 py-1 max-w-[140px] bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium cursor-pointer outline-none focus:ring-1 focus:ring-[var(--app-accent)]"
            title="Reasoning effort"
          >
            {variantOptions.map((variant) => (
              <option key={variant} value={variant}>
                {variant}
              </option>
            ))}
          </select>
        )}

        {(sessionTokens.input > 0 || sessionTokens.output > 0) && (
          <span
            className="font-mono text-xs tabular-nums opacity-70"
            title="Session input and output tokens"
          >
            {sessionTokens.input.toLocaleString()} in · {sessionTokens.output.toLocaleString()} out
          </span>
        )}
      </div>

      <div>
        {opencode.streaming && (
          <div className="flex items-center gap-2">
            <span className="text-[var(--app-accent)] font-medium">Running…</span>
            <button
              type="button"
              onClick={() => {
                void abortSession();
              }}
              className="px-2 py-1 bg-transparent border border-[var(--app-border)] rounded-[6px] text-inherit font-medium cursor-pointer hover:bg-[var(--app-surface-hover)] transition-colors"
            >
              Abort
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
