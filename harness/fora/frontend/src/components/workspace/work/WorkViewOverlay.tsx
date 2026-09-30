"use client";

import { useEffect, useState } from "react";
import { Activity, GitFork, PieChart, RefreshCw, Sparkles } from "lucide-react";

import { CenteredOverlay } from "../CenteredOverlay";
import { LetterEventsRail } from "./LetterEventsRail";
import { LetterNodePanel } from "./LetterNodePanel";
import { LetterTreeView } from "./LetterTreeView";
import { formatTokenCount, totalTokens, type LetterRuntime } from "./letterRuntime";
import { TokenUsagePanel } from "./TokenUsagePanel";

export type WorkViewPane = "tree" | "usage";

type Props = {
  open: boolean;
  runtime: LetterRuntime;
  runtimeId?: string | null;
  onClose: () => void;
  initialPane?: WorkViewPane;
  onRefresh?: () => void | Promise<void>;
  isStreaming?: boolean;
};

export function WorkViewOverlay({
  open,
  runtime,
  runtimeId,
  onClose,
  initialPane = "tree",
  onRefresh,
  isStreaming = false,
}: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pane, setPane] = useState<WorkViewPane>(initialPane);
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Node IDs are reused by different runs; only preserve selection within a run.
  const nodeIdsSignature = runtime.nodes.map((n) => n.id).join(",");
  useEffect(() => {
    setSelectedId(null);
  }, [runtimeId, nodeIdsSignature]);

  useEffect(() => {
    if (!open) {
      setSelectedId(null);
    }
  }, [open]);

  useEffect(() => {
    if (selectedId && !runtime.nodes.some((n) => n.id === selectedId)) {
      setSelectedId(null);
    }
  }, [runtime.nodes, selectedId]);

  useEffect(() => {
    if (open) {
      setPane(initialPane);
    }
  }, [initialPane, open]);

  useEffect(() => {
    if (!open || !selectedId) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      setSelectedId(null);
    };
    window.addEventListener("keydown", handleKey, true);
    return () => window.removeEventListener("keydown", handleKey, true);
  }, [open, selectedId]);

  const handleManualRefresh = async () => {
    if (!onRefresh || isRefreshing) return;
    setIsRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setTimeout(() => setIsRefreshing(false), 400);
    }
  };

  const empty = runtime.nodes.length === 0;
  const count = runtime.nodes.length;
  const used = totalTokens(runtime);
  const isRunning = isStreaming || runtime.status === "running" || runtime.status === "activating";

  const subtitle = empty
    ? undefined
    : `${runtime.mode} · ${count} node${count === 1 ? "" : "s"} · ${runtime.status}${
        used ? ` · ${formatTokenCount(used)} tokens` : ""
      }`;

  return (
    <CenteredOverlay
      ariaLabel="view work"
      closeLabel="Close view work"
      onClose={onClose}
      open={open}
      panelClassName="work-view-overlay"
      size="wide"
      subtitle={subtitle}
      title="view work"
    >
      {empty ? (
        <div className="work-view-overlay__empty">
          <div className="work-view-overlay__empty-icon">
            <Sparkles aria-hidden="true" size={32} className="work-view-overlay__sparkle-icon" />
          </div>
          <p className="work-view-overlay__empty-title">No work tree yet</p>
          <p className="work-view-overlay__empty-desc">Send a query in chat to spin up a hierarchy tree in real time.</p>
        </div>
      ) : (
        <>
          <div className="work-view-overlay__header-toolbar">
            <div className="work-view-overlay__tabs" role="tablist" aria-label="view work panes">
              <button
                aria-label="tree"
                aria-selected={pane === "tree"}
                className={`work-view-overlay__tab${pane === "tree" ? " work-view-overlay__tab--active" : ""} focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                onClick={() => setPane("tree")}
                role="tab"
                type="button"
              >
                <GitFork aria-hidden="true" size={13} className="work-view-overlay__tab-icon" />
                tree
                <span className="work-view-overlay__tab-badge tabular-nums">{count}</span>
              </button>
              <button
                aria-label="token usage"
                aria-selected={pane === "usage"}
                className={`work-view-overlay__tab${pane === "usage" ? " work-view-overlay__tab--active" : ""} focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                onClick={() => setPane("usage")}
                role="tab"
                type="button"
              >
                <PieChart aria-hidden="true" size={13} className="work-view-overlay__tab-icon" />
                token usage
                {used > 0 ? (
                  <span className="work-view-overlay__tab-badge tabular-nums">{formatTokenCount(used)}</span>
                ) : null}
              </button>
            </div>

            <div className="work-view-overlay__live-strip">
              {isRunning ? (
                <span className="work-view-overlay__live-pill work-view-overlay__live-pill--active">
                  <span aria-hidden="true" className="work-view-overlay__pulse-dot" />
                  LIVE
                </span>
              ) : (
                <span className="work-view-overlay__live-pill">
                  <span aria-hidden="true" className="work-view-overlay__idle-dot" />
                  {runtime.status || "idle"}
                </span>
              )}

              {onRefresh ? (
                <button
                  type="button"
                  className={`work-view-overlay__refresh-btn${isRefreshing ? " work-view-overlay__refresh-btn--spinning" : ""} focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                  onClick={handleManualRefresh}
                  title="Refresh letter runtime"
                  aria-label="Refresh runtime"
                >
                  <RefreshCw aria-hidden="true" size={13} />
                </button>
              ) : null}
            </div>
          </div>

          <div className={`work-view-overlay__body${pane === "usage" ? " work-view-overlay__body--usage" : ""}`}>
            {pane === "usage" ? (
              <TokenUsagePanel onSelect={setSelectedId} runtime={runtime} selectedId={selectedId} />
            ) : (
              <>
                <LetterTreeView onSelect={setSelectedId} runtime={runtime} selectedId={selectedId} />
                <LetterEventsRail runtime={runtime} />
              </>
            )}
            {selectedId ? (
              <div
                className="work-view-overlay__detail"
                onClick={() => setSelectedId(null)}
              >
                <div
                  className="work-view-overlay__detail-card"
                  onClick={(event) => event.stopPropagation()}
                  role="dialog"
                  aria-label="Node detail"
                >
                  <LetterNodePanel nodeId={selectedId} onClose={() => setSelectedId(null)} runtime={runtime} />
                </div>
              </div>
            ) : null}
          </div>
        </>
      )}
    </CenteredOverlay>
  );
}
