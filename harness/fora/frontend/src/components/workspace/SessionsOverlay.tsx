"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight, Plus, RefreshCw, Search } from "lucide-react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import type { SessionStatusInfo } from "@/hooks/useOpenCode";
import type { Session } from "@/types/opencode";
import {
  bindSessionToProject,
  getProjectForSession,
  getSessionIdsForProject,
  PROJECT_SESSION_BINDINGS_EVENT,
  setLastSessionForProject,
} from "@/lib/projectSessionBindings";
import { getErrorMessage } from "@/lib/utils";

import { OverviewOverlay } from "./OverviewOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";

function formatSessionAge(session: Session): string {
  const raw =
    (session as { time?: { updated?: number; created?: number } }).time?.updated ??
    (session as { time?: { updated?: number; created?: number } }).time?.created ??
    (session as Record<string, unknown>).updatedAt ??
    (session as Record<string, unknown>).createdAt;
  const value = typeof raw === "number" ? raw : typeof raw === "string" ? Date.parse(raw) : Number.NaN;
  if (!Number.isFinite(value)) {
    return "";
  }
  const diffMinutes = Math.max(0, Math.floor((Date.now() - value) / 60000));
  if (diffMinutes < 1) return "now";
  if (diffMinutes < 60) return `${diffMinutes}m`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d`;
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function isRunningStatus(status: SessionStatusInfo | undefined): boolean {
  return Boolean(status && status.type !== "idle");
}

function sessionMatchesFilter(session: Session, filter: string): boolean {
  const token = filter.trim().toLowerCase();
  if (!token) {
    return true;
  }
  return (
    String(session.title ?? "").toLowerCase().includes(token) ||
    String(session.id ?? "").toLowerCase().includes(token)
  );
}

export function SessionsOverlay() {
  const {
    state: {
      currentProjectId,
      sessionsOverlayOpen,
    },
    setSessionsOverlayOpen,
  } = useWorkspaceState();
  const {
    state: opencode,
    createSession,
    refreshSessions,
    refreshSessionStatuses,
    selectSession,
  } = useOpenCodeContext();
  const [filter, setFilter] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bindingsVersion, setBindingsVersion] = useState(0);
  const sessionStatuses = opencode.sessionStatuses ?? {};

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  const visibleSessions = useMemo(() => {
    void bindingsVersion;
    const projectSessionIds = currentProjectId ? new Set(getSessionIdsForProject(currentProjectId)) : null;
    return opencode.sessions
      .filter((session) => {
        if (!projectSessionIds) {
          return true;
        }
        return projectSessionIds.has(session.id) || getProjectForSession(session.id) === currentProjectId;
      })
      .filter((session) => sessionMatchesFilter(session, filter))
      .sort((left, right) => {
        const leftRunning = isRunningStatus(sessionStatuses[left.id]) ? 1 : 0;
        const rightRunning = isRunningStatus(sessionStatuses[right.id]) ? 1 : 0;
        if (leftRunning !== rightRunning) {
          return rightRunning - leftRunning;
        }
        const leftAge = (left as { time?: { updated?: number; created?: number } }).time?.updated ?? 0;
        const rightAge = (right as { time?: { updated?: number; created?: number } }).time?.updated ?? 0;
        return rightAge - leftAge;
      });
  }, [bindingsVersion, currentProjectId, filter, opencode.sessions, sessionStatuses]);

  const runningCount = visibleSessions.filter((session) => isRunningStatus(sessionStatuses[session.id])).length;

  const close = useCallback(() => {
    setSessionsOverlayOpen(false);
    setError(null);
  }, [setSessionsOverlayOpen]);

  const handleRefresh = useCallback(async () => {
    if (isRefreshing) {
      return;
    }
    setIsRefreshing(true);
    setError(null);
    try {
      await refreshSessions();
      await refreshSessionStatuses();
    } catch (cause) {
      setError(getErrorMessage(cause, "Failed to refresh sessions."));
    } finally {
      setIsRefreshing(false);
    }
  }, [isRefreshing, refreshSessionStatuses, refreshSessions]);

  const bindToCurrentProject = useCallback((sessionId: string) => {
    if (!currentProjectId) {
      return;
    }
    bindSessionToProject(currentProjectId, sessionId);
    setLastSessionForProject(currentProjectId, sessionId);
  }, [currentProjectId]);

  const handleCreate = useCallback(async () => {
    setError(null);
    try {
      const created = await createSession();
      bindToCurrentProject(created.id);
      close();
    } catch (cause) {
      setError(getErrorMessage(cause, "Failed to create session."));
    }
  }, [bindToCurrentProject, close, createSession]);

  const handleSelect = useCallback(async (sessionId: string) => {
    setError(null);
    try {
      await selectSession(sessionId);
      bindToCurrentProject(sessionId);
      close();
    } catch (cause) {
      setError(getErrorMessage(cause, "Failed to open session."));
    }
  }, [bindToCurrentProject, close, selectSession]);

  return (
    <OverviewOverlay
      open={sessionsOverlayOpen}
      onClose={close}
      title="Sessions"
      subtitle={runningCount > 0 ? `${runningCount} running` : undefined}
    >
      <div className="sessions-overview">
        <div className="sessions-overview__toolbar">
          <label className="sessions-overview__search">
            <Search aria-hidden="true" size={15} strokeWidth={2} />
            <input
              aria-label="Search sessions"
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Search sessions"
              type="search"
              value={filter}
            />
          </label>
          <div className="sessions-overview__actions">
            <button
              aria-label="Refresh sessions"
              className="sessions-overview__icon-btn"
              disabled={isRefreshing}
              onClick={() => void handleRefresh()}
              title="Refresh sessions"
              type="button"
            >
              <RefreshCw aria-hidden="true" size={15} strokeWidth={2} />
            </button>
            <button
              aria-label="New session"
              className="sessions-overview__icon-btn"
              onClick={() => void handleCreate()}
              title="New session"
              type="button"
            >
              <Plus aria-hidden="true" size={16} strokeWidth={2} />
            </button>
          </div>
        </div>

        {error ? <div className="sessions-overview__error" role="alert">{error}</div> : null}

        <div className="sessions-overview__list">
          {visibleSessions.length === 0 ? (
            <div className="sessions-overview__empty">
              {filter ? "No matching sessions" : currentProjectId ? "No sessions for this project yet" : "No sessions yet"}
            </div>
          ) : (
            visibleSessions.map((session) => {
              const isCurrent = session.id === opencode.session?.id;
              const isRunning = isRunningStatus(sessionStatuses[session.id]);
              return (
                <button
                  aria-label={`Open session ${session.title || session.id}`}
                  className={`sessions-overview__row${isCurrent ? " sessions-overview__row--current" : ""}`}
                  key={session.id}
                  onClick={() => void handleSelect(session.id)}
                  type="button"
                >
                  <span className="sessions-overview__row-main">
                    <span className="sessions-overview__title">{session.title || "Untitled session"}</span>
                    <span className="sessions-overview__meta">
                      {formatSessionAge(session)}
                      <span className="sessions-overview__id">{session.id}</span>
                    </span>
                  </span>
                  <span className="sessions-overview__badges">
                    {isRunning ? <span className="sessions-overview__badge sessions-overview__badge--running">Running</span> : null}
                    {isCurrent ? <span className="sessions-overview__badge">Current</span> : null}
                    <ArrowRight aria-hidden="true" size={15} strokeWidth={2} />
                  </span>
                </button>
              );
            })
          )}
        </div>
      </div>
    </OverviewOverlay>
  );
}
