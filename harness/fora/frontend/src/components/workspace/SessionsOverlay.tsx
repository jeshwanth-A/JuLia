"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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
import { compareSessionsByUpdated } from "@/lib/sessionOrder";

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
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bindingsVersion, setBindingsVersion] = useState(0);
  const sessionStatuses = opencode.sessionStatuses ?? {};

  const containerRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const rowRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const isSelectingRef = useRef(false);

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
      .sort(compareSessionsByUpdated);
  }, [bindingsVersion, currentProjectId, filter, opencode.sessions]);

  const runningCount = visibleSessions.filter((session) => isRunningStatus(sessionStatuses[session.id])).length;

  const close = useCallback(() => {
    setSessionsOverlayOpen(false);
    setError(null);
    isSelectingRef.current = false;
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
    if (isSelectingRef.current) return;
    isSelectingRef.current = true;
    setError(null);
    try {
      await selectSession(sessionId);
      bindToCurrentProject(sessionId);
      close();
    } catch (cause) {
      setError(getErrorMessage(cause, "Failed to open session."));
    } finally {
      isSelectingRef.current = false;
    }
  }, [bindToCurrentProject, close, selectSession]);

  // Focus search input & reset navigation state when overlay opens
  useEffect(() => {
    if (!sessionsOverlayOpen) return;
    setFilter("");
    setSelectedIndex(0);
    setError(null);
    const frame = requestAnimationFrame(() => {
      searchInputRef.current?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [sessionsOverlayOpen]);

  // Keep selected index within bounds if list shrinks
  useEffect(() => {
    setSelectedIndex((current) => {
      if (visibleSessions.length === 0) return 0;
      if (current >= visibleSessions.length) return visibleSessions.length - 1;
      return current;
    });
  }, [visibleSessions.length]);

  // Scroll active item into view
  useEffect(() => {
    if (sessionsOverlayOpen && selectedIndex >= 0 && rowRefs.current[selectedIndex]) {
      rowRefs.current[selectedIndex]?.scrollIntoView({
        block: "nearest",
      });
    }
  }, [selectedIndex, sessionsOverlayOpen]);

  // Keyboard navigation: ArrowDown, ArrowUp, Enter
  useEffect(() => {
    if (!sessionsOverlayOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing) return;

      const target = event.target as Element | null;
      // Ignore keystrokes originating from inputs/textareas outside this overlay,
      // or from outside the overlay panel altogether (such as the QueryBar).
      if (
        target instanceof HTMLTextAreaElement ||
        (target instanceof HTMLInputElement && target !== searchInputRef.current) ||
        (typeof target?.closest === "function" && target.closest(".query-bar"))
      ) {
        return;
      }

      if (event.key === "ArrowDown") {
        if (visibleSessions.length === 0) return;
        event.preventDefault();
        setSelectedIndex((current) => (current + 1) % visibleSessions.length);
        return;
      }

      if (event.key === "ArrowUp") {
        if (visibleSessions.length === 0) return;
        event.preventDefault();
        setSelectedIndex((current) => (current - 1 + visibleSessions.length) % visibleSessions.length);
        return;
      }

      if (event.key === "Enter") {
        if (event.repeat) {
          return;
        }

        if (typeof target?.closest === "function" && target.closest(".sessions-overview__actions")) {
          return;
        }

        if (visibleSessions.length > 0) {
          event.preventDefault();
          const targetIndex = selectedIndex >= 0 && selectedIndex < visibleSessions.length ? selectedIndex : 0;
          const targetSession = visibleSessions[targetIndex];
          if (targetSession) {
            void handleSelect(targetSession.id);
          }
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleSelect, selectedIndex, sessionsOverlayOpen, visibleSessions]);

  return (
    <OverviewOverlay
      open={sessionsOverlayOpen}
      onClose={close}
      title="Sessions"
      subtitle={runningCount > 0 ? `${runningCount} running` : undefined}
    >
      <div className="sessions-overview" ref={containerRef}>
        <div className="sessions-overview__toolbar">
          <label className="sessions-overview__search">
            <Search aria-hidden="true" size={15} strokeWidth={2} />
            <input
              aria-label="Search sessions"
              onChange={(event) => {
                setFilter(event.target.value);
                setSelectedIndex(0);
              }}
              placeholder="Search sessions"
              ref={searchInputRef}
              type="search"
              value={filter}
            />
          </label>
          <div className="sessions-overview__actions">
            <button
              aria-label="Refresh sessions"
              className="sessions-overview__icon-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              disabled={isRefreshing}
              onClick={() => void handleRefresh()}
              title="Refresh sessions"
              type="button"
            >
              <RefreshCw aria-hidden="true" size={15} strokeWidth={2} />
            </button>
            <button
              aria-label="New session"
              className="sessions-overview__icon-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              onClick={() => void handleCreate()}
              title="New session"
              type="button"
            >
              <Plus aria-hidden="true" size={16} strokeWidth={2} />
            </button>
          </div>
        </div>

        {error ? <div className="sessions-overview__error" role="alert">{error}</div> : null}

        <div className="sessions-overview__list" role="listbox" aria-label="Sessions list">
          {visibleSessions.length === 0 ? (
            <div className="sessions-overview__empty">
              {filter ? "No matching sessions. Clear the search to see all." : currentProjectId ? "No sessions for this project yet. Start one from the query bar." : "No sessions yet. Start one from the query bar."}
            </div>
          ) : (
            visibleSessions.map((session, index) => {
              const isCurrent = session.id === opencode.session?.id;
              const isSelected = index === selectedIndex;
              const isRunning = isRunningStatus(sessionStatuses[session.id]);
              return (
                <button
                  aria-current={isCurrent ? "true" : undefined}
                  aria-label={`Open session ${session.title || session.id}`}
                  aria-selected={isSelected}
                  className={`sessions-overview__row focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]${isCurrent ? " sessions-overview__row--current" : ""}${isSelected ? " sessions-overview__row--selected" : ""}`}
                  key={session.id}
                  onClick={() => void handleSelect(session.id)}
                  onMouseEnter={() => setSelectedIndex(index)}
                  ref={(node) => {
                    rowRefs.current[index] = node;
                  }}
                  role="option"
                  type="button"
                >
                  <span className="sessions-overview__row-main">
                    <span className="sessions-overview__title min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">{session.title || "Untitled session"}</span>
                    <span className="sessions-overview__meta tabular-nums">
                      {formatSessionAge(session)}
                      <span className="sessions-overview__id">{session.id}</span>
                    </span>
                  </span>
                  <span className="sessions-overview__badges">
                    {isRunning ? <span className="sessions-overview__badge sessions-overview__badge--running inline-flex items-center gap-1"><span aria-hidden="true" className="inline-block size-1.5 rounded-full bg-[var(--primary)] motion-safe:animate-pulse" />Running</span> : null}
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
