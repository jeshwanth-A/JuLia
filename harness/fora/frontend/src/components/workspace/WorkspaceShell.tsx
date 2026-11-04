"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { OpenCodeProvider } from "@/hooks/OpenCodeProvider";
import { loadProject, saveProject } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

import { AgentChatPanel } from "./AgentChatPanel";
import { ContextPanel } from "./ContextPanel";
import { Sidebar } from "./Sidebar";
import { SettingsOverlay } from "./SettingsOverlay";
import { StoreOverlay } from "./StoreOverlay";
import { MemoryOverlay } from "./MemoryOverlay";
import { SessionsOverlay } from "./SessionsOverlay";
import { ViewsOverlay } from "./ViewsOverlay";
import { AboutOverlay } from "./AboutOverlay";
import { DifferencePanel } from "./DifferencePanel";
import { MonitorPanel } from "./MonitorPanel";
import { WorkspaceModeSwitcher } from "./WorkspaceModeSwitcher";
import { WorkspaceEventsProvider } from "./WorkspaceEventContexts";
import {
  DEFAULT_SPLIT_RATIO,
  DEFAULT_SIDEBAR_WIDTH,
  MAX_SIDEBAR_WIDTH,
  MIN_SIDEBAR_WIDTH,
  WorkspaceStateProvider,
  useWorkspaceState,
} from "./WorkspaceStateContext";

const MIN_CONTEXT_PANEL = 280;
const MIN_CHAT_WIDTH = 380;
const COMPACT_BREAKPOINT = 1120;

type CompactPanel = "sidebar" | "chat" | "context";

function isMissingProjectLoadError(cause: unknown): boolean {
  const message = getErrorMessage(cause, "").toLowerCase();
  return message.includes("unknown project") || (message.includes("project") && message.includes("not found"));
}

function CompactWorkspaceIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M8 4v16" />
      <path d="M12 9h5" />
      <path d="M12 13h5" />
    </svg>
  );
}

function CompactChatIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      <path d="M7 18.5c-1.7 0-3-1.3-3-3V7.5c0-1.7 1.3-3 3-3h10c1.7 0 3 1.3 3 3v8c0 1.7-1.3 3-3 3H11l-4 3v-3H7z" />
    </svg>
  );
}

function CompactContextIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H10l2 2h5.5A2.5 2.5 0 0 1 20 7.5v9A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z" />
      <path d="M9 10h6" />
      <path d="M9 14h3.5" />
    </svg>
  );
}

function CollapseLeftIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 12H5" />
      <path d="M12 19l-7-7 7-7" />
    </svg>
  );
}

function CollapseRightIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 12h14" />
      <path d="M12 5l7 7-7 7" />
    </svg>
  );
}

export function WorkspaceShell() {
  return (
    <OpenCodeProvider>
      <WorkspaceStateProvider>
        <WorkspaceEventsProvider>
          <WorkspaceShellInner />
        </WorkspaceEventsProvider>
      </WorkspaceStateProvider>
    </OpenCodeProvider>
  );
}

function WorkspaceShellInner() {
  const [isMounted, setIsMounted] = useState(false);
  const {
    state: {
      splitRatio,
      chatOpen,
      contextOpen,
      sidebarOpen,
      sidebarWidth,
      currentProjectId,
      isLoading,
      error,
      shellView,
    },
    setIsLoading,
    setError,
    setSplitRatio,
    setChatOpen,
    setContextOpen,
    setResourceSubTab,
    setSidebarOpen,
    setSidebarTab,
    setSidebarWidth,
    setCurrentProjectId,
    setSettingsOverlayOpen,
    setMemoryOverlayOpen,
    setSessionsOverlayOpen,
  } = useWorkspaceState();
  const searchParams = useSearchParams();

  const [isResizingContext, setIsResizingContext] = useState(false);
  const [isResizingSidebar, setIsResizingSidebar] = useState(false);
  const [compactPanel, setCompactPanel] = useState<CompactPanel>("chat");
  const [isCompactLayout, setIsCompactLayout] = useState(false);
  const [containerWidth, setContainerWidth] = useState(1280);
  const containerRef = useRef<HTMLDivElement>(null);
  const loadedProjectIdRef = useRef<string | null>(null);
  const wasCompactLayoutRef = useRef(false);
  const contextResizeRef = useRef<{ pointerId: number; startX: number; startWidth: number; containerWidth: number } | null>(null);
  const sidebarResizeRef = useRef<{ pointerId: number; startX: number; startWidth: number } | null>(null);

  useEffect(() => {
    setIsMounted(true);
  }, []);

  useEffect(() => {
    const media = window.matchMedia(`(max-width: ${COMPACT_BREAKPOINT}px)`);
    const apply = () => setIsCompactLayout(media.matches);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    if (!isMounted) {
      return;
    }
    const element = containerRef.current;
    if (!element) {
      return;
    }
    const update = () => {
      setContainerWidth(Math.max(element.getBoundingClientRect().width, 1));
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, [isMounted, isCompactLayout]);

  useEffect(() => {
    if (!isCompactLayout) {
      wasCompactLayoutRef.current = false;
      return;
    }
    if (wasCompactLayoutRef.current) {
      return;
    }
    wasCompactLayoutRef.current = true;
    setCompactPanel(chatOpen ? "chat" : contextOpen ? "context" : "sidebar");
  }, [chatOpen, contextOpen, isCompactLayout]);

  useEffect(() => {
    const panel = String(searchParams?.get("panel") ?? "").trim().toLowerCase();
    if (!panel) {
      return;
    }

    if (panel === "projects" || panel === "project-hub") {
      setSidebarOpen(true);
      setSidebarTab("projects");
      setResourceSubTab((current) => (current === "project-hub" ? "models" : current));
      if (isCompactLayout) {
        setCompactPanel("sidebar");
      }
      return;
    }

    if (panel === "sessions") {
      setSessionsOverlayOpen(true);
      return;
    }

    if (panel === "items" || panel === "work-items") {
      setSidebarOpen(true);
      setSidebarTab("sessions");
      if (isCompactLayout) {
        setCompactPanel("sidebar");
      }
      return;
    }

    const resourcePanel = panel === "forge" || panel === "agent" || panel === "agents"
      ? "agent"
      : panel === "provider" || panel === "providers" || panel === "connect" || panel === "models"
        ? "models"
        : panel === "files" || panel === "programs" || panel === "tools"
          ? panel
          : null;
    if (panel === "focus") {
      setSessionsOverlayOpen(true);
      return;
    }
    if (resourcePanel) {
      setContextOpen(true);
      setResourceSubTab(resourcePanel);
      if (isCompactLayout) {
        setCompactPanel("context");
      }
      return;
    }

    if (panel === "settings") {
      setSettingsOverlayOpen(true);
      return;
    }

    if (panel === "memory" || panel === "memories") {
      setMemoryOverlayOpen(true);
    }
  }, [
    isCompactLayout,
    searchParams,
    setContextOpen,
    setResourceSubTab,
    setMemoryOverlayOpen,
    setSessionsOverlayOpen,
    setSettingsOverlayOpen,
    setSidebarOpen,
    setSidebarTab,
  ]);

  useEffect(() => {
    if (!currentProjectId) {
      loadedProjectIdRef.current = null;
      setError(null);
      setIsLoading(false);
      return;
    }
    if (loadedProjectIdRef.current === currentProjectId) {
      return;
    }

    const controller = new AbortController();
    let cancelled = false;

    (async () => {
      setIsLoading(true);
      try {
        await loadProject(currentProjectId);
        if (cancelled || controller.signal.aborted) {
          return;
        }
        loadedProjectIdRef.current = currentProjectId;
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) {
          if (isMissingProjectLoadError(cause)) {
            loadedProjectIdRef.current = null;
            setCurrentProjectId(null);
            setSidebarTab("projects");
            setError(null);
            return;
          }
          setError(getErrorMessage(cause, "Unable to load project into workspace."));
        }
      } finally {
        if (!cancelled && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [currentProjectId, setCurrentProjectId, setError, setIsLoading, setSidebarTab]);

  useEffect(() => {
    if (typeof document === "undefined" || !(isResizingContext || isResizingSidebar)) {
      return;
    }
    const previousCursor = document.body.style.cursor;
    const previousUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    return () => {
      document.body.style.cursor = previousCursor;
      document.body.style.userSelect = previousUserSelect;
    };
  }, [isResizingContext, isResizingSidebar]);

  const isChatVisible = chatOpen;
  const isContextVisible = contextOpen;
  const isSidebarVisible = sidebarOpen;

  const handleToggleSidebar = useCallback(() => {
    if (isCompactLayout) {
      setCompactPanel("sidebar");
      return;
    }
    setSidebarOpen((value) => !value);
  }, [isCompactLayout, setSidebarOpen]);

  const handleToggleChat = useCallback(() => {
    if (isCompactLayout) {
      setCompactPanel("chat");
      return;
    }
    if (chatOpen && !contextOpen) {
      setChatOpen(true);
      setContextOpen(true);
      return;
    }
    setChatOpen((value) => !value);
  }, [chatOpen, contextOpen, isCompactLayout, setChatOpen, setContextOpen]);

  const handleToggleContext = useCallback(() => {
    if (isCompactLayout) {
      setCompactPanel("context");
      return;
    }
    if (contextOpen && !chatOpen) {
      setContextOpen(true);
      setChatOpen(true);
      return;
    }
    setContextOpen((value) => !value);
  }, [chatOpen, contextOpen, isCompactLayout, setChatOpen, setContextOpen]);

  const contextPanelWidth = useMemo(() => {
    if (!isContextVisible) {
      return 0;
    }
    const maxContextPanelWidth = Math.max(MIN_CONTEXT_PANEL, containerWidth - (isSidebarVisible ? sidebarWidth : 0) - (isChatVisible ? MIN_CHAT_WIDTH : 0) - 20);
    return Math.max(MIN_CONTEXT_PANEL, Math.min(maxContextPanelWidth, containerWidth * splitRatio));
  }, [containerWidth, isContextVisible, isSidebarVisible, sidebarWidth, isChatVisible, splitRatio]);

  const handleContextResizePointerDown = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      event.preventDefault();
      const width = containerRef.current?.getBoundingClientRect().width ?? containerWidth;
      contextResizeRef.current = {
        pointerId: event.pointerId,
        startX: event.clientX,
        startWidth: contextPanelWidth,
        containerWidth: width,
      };
      event.currentTarget.setPointerCapture(event.pointerId);
      setIsResizingContext(true);
    },
    [containerWidth, contextPanelWidth],
  );

  const handleContextResizePointerMove = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      const active = contextResizeRef.current;
      if (!active || active.pointerId !== event.pointerId) {
        return;
      }
      const maxContextPanelWidth = Math.max(MIN_CONTEXT_PANEL, active.containerWidth - (isSidebarVisible ? sidebarWidth : 0) - (isChatVisible ? MIN_CHAT_WIDTH : 0) - 20);
      const deltaX = event.clientX - active.startX;
      const nextRight = Math.max(MIN_CONTEXT_PANEL, Math.min(maxContextPanelWidth, active.startWidth - deltaX));
      setSplitRatio(nextRight / active.containerWidth);
    },
    [isSidebarVisible, sidebarWidth, isChatVisible, setSplitRatio],
  );

  const finishContextResize = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    if (contextResizeRef.current?.pointerId !== event.pointerId) {
      return;
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    contextResizeRef.current = null;
    setIsResizingContext(false);
  }, []);

  const handleSidebarResizePointerDown = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      event.preventDefault();
      event.stopPropagation();
      sidebarResizeRef.current = {
        pointerId: event.pointerId,
        startX: event.clientX,
        startWidth: sidebarWidth,
      };
      event.currentTarget.setPointerCapture(event.pointerId);
      setIsResizingSidebar(true);
    },
    [sidebarWidth],
  );

  const handleSidebarResizePointerMove = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      const active = sidebarResizeRef.current;
      if (!active || active.pointerId !== event.pointerId) {
        return;
      }
      const deltaX = event.clientX - active.startX;
      setSidebarWidth(Math.max(MIN_SIDEBAR_WIDTH, Math.min(MAX_SIDEBAR_WIDTH, active.startWidth + deltaX)));
    },
    [setSidebarWidth],
  );

  const finishSidebarResize = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    if (sidebarResizeRef.current?.pointerId !== event.pointerId) {
      return;
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    sidebarResizeRef.current = null;
    setIsResizingSidebar(false);
  }, []);

  const handleDoubleClickSidebarEdge = useCallback(() => {
    setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
  }, [setSidebarWidth]);

  const handleDoubleClickDivider = useCallback(() => {
    setSplitRatio(DEFAULT_SPLIT_RATIO);
  }, [setSplitRatio]);

  const handleSaveCurrentProject = useCallback(async () => {
    if (!currentProjectId) {
      return;
    }
    try {
      await saveProject(currentProjectId);
    } catch {}
  }, [currentProjectId]);

  useGlobalShortcuts({
    queryInputId: "workspace-query-input",
    onSave: () => {
      void handleSaveCurrentProject();
    },
    onToggleChat: handleToggleChat,
  });

  if (!isMounted) {
    return <div className="app-shell" suppressHydrationWarning aria-busy="true" />;
  }

  const isResizing = isResizingContext || isResizingSidebar;
  const chatPanelStyle = {
    flex: isChatVisible ? "1 1 0" : "0 0 0",
    width: isChatVisible ? undefined : 0,
    minWidth: isChatVisible ? MIN_CHAT_WIDTH : 0,
    opacity: isChatVisible ? 1 : 0,
  } as const;
  // With the chat hidden, the context panel takes the free width instead of leaving an empty band.
  const contextFills = isContextVisible && !isChatVisible;
  const contextPanelStyle = {
    flex: contextFills ? "1 1 0" : isContextVisible ? `0 0 ${contextPanelWidth}px` : "0 0 0",
    width: contextFills ? undefined : isContextVisible ? contextPanelWidth : 0,
    minWidth: isContextVisible ? MIN_CONTEXT_PANEL : 0,
    opacity: isContextVisible ? 1 : 0,
    transition: isResizingContext ? "none" : "width 150ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity 150ms ease",
  } as const;

  const shellOverlays = (
    <>
      <AboutOverlay />
      <SettingsOverlay />
      <MemoryOverlay />
      <SessionsOverlay />
      <ViewsOverlay />
    </>
  );

  if (shellView === "difference" || shellView === "monitor") {
    return (
      <div className="app-shell" suppressHydrationWarning>
        <WorkspaceModeSwitcher />
        <main
          className="workspace-fullscreen-view"
          aria-label={shellView === "difference" ? "Difference" : "Monitor"}
        >
          <ErrorBoundary
            fallbackDescription={
              shellView === "difference"
                ? "Difference view crashed while rendering."
                : "Monitor view crashed while rendering."
            }
          >
            {shellView === "difference" ? <DifferencePanel /> : <MonitorPanel />}
          </ErrorBoundary>
        </main>
        {shellOverlays}
      </div>
    );
  }

  if (isCompactLayout) {
    return (
      <div className="app-shell" suppressHydrationWarning>
        <WorkspaceModeSwitcher />
        <div className="workspace-columns workspace-columns--compact" ref={containerRef}>
          <div className="workspace-compact-shell">
            <div className="workspace-compact-switcher" role="tablist" aria-label="Workspace panels">
              <button
                aria-selected={compactPanel === "sidebar"}
                aria-label="Workspace"
                className={`workspace-compact-switcher-btn${compactPanel === "sidebar" ? " workspace-compact-switcher-btn--active" : ""}`}
                onClick={() => setCompactPanel("sidebar")}
                role="tab"
                title="Workspace"
                type="button"
              >
                <CompactWorkspaceIcon />
                <span>Workspace</span>
              </button>
              <button
                aria-selected={compactPanel === "chat"}
                aria-label="Chat"
                className={`workspace-compact-switcher-btn${compactPanel === "chat" ? " workspace-compact-switcher-btn--active" : ""}`}
                onClick={() => setCompactPanel("chat")}
                role="tab"
                title="Chat"
                type="button"
              >
                <CompactChatIcon />
                <span>Chat</span>
              </button>
              <button
                aria-selected={compactPanel === "context"}
                aria-label="Context"
                className={`workspace-compact-switcher-btn${compactPanel === "context" ? " workspace-compact-switcher-btn--active" : ""}`}
                onClick={() => setCompactPanel("context")}
                role="tab"
                title="Context"
                type="button"
              >
                <CompactContextIcon />
                <span>Context</span>
              </button>
            </div>

            <section className="workspace-compact-panel" aria-label={`${compactPanel} panel`}>
              {compactPanel === "sidebar" && (
                <ErrorBoundary fallbackDescription="Sidebar crashed while rendering.">
                  <Sidebar onCollapse={() => setCompactPanel("chat")} />
                </ErrorBoundary>
              )}
              {compactPanel === "chat" && (
                <ErrorBoundary fallbackDescription="Chat panel crashed while rendering.">
                  <AgentChatPanel
                    isContextVisible={false}
                    isSidebarVisible={false}
                    onToggleContext={() => setCompactPanel("context")}
                    onToggleSidebar={() => setCompactPanel("sidebar")}
                    projectLoading={isLoading}
                    workspaceError={error}
                  />
                </ErrorBoundary>
              )}
              {compactPanel === "context" && (
                <ErrorBoundary fallbackDescription="Context panel crashed while rendering.">
                  <ContextPanel onCollapse={() => setCompactPanel("chat")} />
                </ErrorBoundary>
              )}
            </section>
          </div>
        </div>
        {shellOverlays}
      </div>
    );
  }

  return (
    <div className="app-shell" suppressHydrationWarning>
      <WorkspaceModeSwitcher />
      <div
        className={`workspace-columns${isResizing ? " workspace-columns--resizing" : ""}`}
        ref={containerRef}
      >
        <aside
          aria-label="Workspace navigation"
          className={`workspace-sidebar${!isSidebarVisible ? " workspace-sidebar--collapsed" : ""}`}
          id="workspace-sidebar"
          style={{
            width: isSidebarVisible ? sidebarWidth : 0,
            transition: isResizingSidebar ? "none" : "width 150ms cubic-bezier(0.2, 0.8, 0.2, 1), opacity 150ms ease",
          }}
        >
          <div className="workspace-sidebar__content">
            <ErrorBoundary fallbackDescription="Sidebar crashed while rendering.">
              <Sidebar />
            </ErrorBoundary>
          </div>
          {isSidebarVisible && (
            <button
              aria-label="Collapse workspace sidebar"
              className="sidebar-edge-toggle sidebar-edge-toggle--open"
              onClick={() => setSidebarOpen(false)}
              onPointerDown={(event) => {
                event.preventDefault();
                event.stopPropagation();
              }}
              title="Collapse workspace sidebar"
              type="button"
            >
              <CollapseLeftIcon />
            </button>
          )}
          {isSidebarVisible && (
            <div
              className="sidebar-resize-handle"
              onDoubleClick={handleDoubleClickSidebarEdge}
              onPointerCancel={finishSidebarResize}
              onPointerDown={handleSidebarResizePointerDown}
              onPointerMove={handleSidebarResizePointerMove}
              onPointerUp={finishSidebarResize}
              title="Drag to resize sidebar, double-click to reset"
            />
          )}
        </aside>

        <aside
          aria-label="Chat panel"
          className={`workspace-side workspace-side--chat-left${!isChatVisible ? " workspace-side--collapsed" : ""}`}
          id="workspace-chat"
          // Hidden chat: its query box must not take focus or swallow typing while nobody can see it.
          inert={!isChatVisible}
          style={chatPanelStyle}
          tabIndex={-1}
        >
          <div className="workspace-side__content">
            <ErrorBoundary fallbackDescription="Chat panel crashed while rendering.">
              <AgentChatPanel
                isContextVisible={isContextVisible}
                isSidebarVisible={isSidebarVisible}
                onToggleChat={handleToggleChat}
                onToggleContext={handleToggleContext}
                onToggleSidebar={handleToggleSidebar}
                projectLoading={isLoading}
                workspaceError={error}
              />
            </ErrorBoundary>
          </div>
        </aside>

        {isContextVisible && (
          <div
            aria-hidden="true"
            className={`workspace-divider${isResizingContext ? " workspace-divider--active" : ""}`}
            onDoubleClick={handleDoubleClickDivider}
            onPointerCancel={finishContextResize}
            onPointerDown={handleContextResizePointerDown}
            onPointerMove={handleContextResizePointerMove}
            onPointerUp={finishContextResize}
            title="Drag to resize context panel, double-click to reset"
          >
            <div className="workspace-divider-grip">
              <span className="workspace-divider-dot" />
              <span className="workspace-divider-dot" />
              <span className="workspace-divider-dot" />
            </div>
          </div>
        )}

        {!isSidebarVisible && (
          <button
            aria-label="Open workspace sidebar"
            aria-controls="workspace-sidebar"
            aria-expanded={false}
            className="panel-float-toggle panel-float-toggle--sidebar panel-float-toggle--visible"
            onClick={handleToggleSidebar}
            title="Open workspace sidebar"
            type="button"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14" />
              <path d="M12 5l7 7-7 7" />
            </svg>
            <span className="panel-float-toggle__label">Open sidebar</span>
          </button>
        )}

        <aside
          aria-label="Context panel"
          className={`workspace-side workspace-side--context-right${!isContextVisible ? " workspace-side--collapsed" : ""}`}
          id="workspace-context"
          style={contextPanelStyle}
        >
          {isContextVisible && (
            <button
              aria-label="Collapse context panel"
              className="context-edge-toggle context-edge-toggle--open"
              onClick={() => {
                // Never leave both main panels closed: collapsing the context with the chat hidden brings the chat back.
                if (!isChatVisible) setChatOpen(true);
                setContextOpen(false);
              }}
              onPointerDown={(event) => {
                event.preventDefault();
                event.stopPropagation();
              }}
              title="Collapse context panel"
              type="button"
            >
              <CollapseRightIcon />
            </button>
          )}
          {isContextVisible && !isChatVisible && (
            // The chat sat on this edge: its open button lives here too, under the collapse arrow,
            // instead of floating over the context panel's tab row.
            <button
              aria-controls="workspace-chat"
              aria-expanded={false}
              aria-label="Open chat panel"
              className="context-edge-toggle context-edge-toggle--open-chat"
              onClick={handleToggleChat}
              title="Open chat panel"
              type="button"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
            </button>
          )}
          <div className="workspace-side__content">
            <ErrorBoundary fallbackDescription="Context panel crashed while rendering.">
              <ContextPanel />
            </ErrorBoundary>
          </div>
        </aside>

        {!isChatVisible && !isContextVisible && (
          <button
            aria-label="Open chat panel"
            aria-controls="workspace-chat"
            aria-expanded={false}
            className="panel-float-toggle panel-float-toggle--left panel-float-toggle--visible"
            onClick={handleToggleChat}
            title="Open chat panel"
            type="button"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14" />
              <path d="M12 5l7 7-7 7" />
            </svg>
            <span className="panel-float-toggle__label">Open chat</span>
          </button>
        )}

        {!isContextVisible && (
          <button
            aria-label="Open context panel"
            aria-controls="workspace-context"
            aria-expanded={false}
            className="panel-float-toggle panel-float-toggle--right panel-float-toggle--visible"
            onClick={handleToggleContext}
            title="Open context panel"
            type="button"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M19 12H5" />
              <path d="M12 19l-7-7 7-7" />
            </svg>
            <span className="panel-float-toggle__label">Open context</span>
          </button>
        )}
      </div>

      {shellOverlays}
    </div>
  );
}
