import { useState, useRef, useCallback, useEffect } from "react";
import {
  createDrawing,
  createRuntimeFile,
  deleteDrawing,
  listDrawings,
  listFocuses,
  listProjects,
  updateDrawing,
  type FocusRecord,
  type ProjectRecord,
} from "@/lib/api";
import { getSessionIdsForProject } from "@/lib/projectSessionBindings";
import {
  DRAW_FILTER_ALL,
  drawingMatchesFilter,
  drawingToTab,
  inferDrawScope,
  mentionDrawing,
  renderShapesToCanvas,
  shapesToPngFile,
  type DrawFilterState,
  type DrawScope,
  type DrawShape,
  type DrawTool,
} from "@/lib/drawings";
import { toast } from "@/lib/toast";
import type { DrawTarget } from "../WorkspaceEventContexts";
import {
  DRAWINGS_CHANGED_EVENT,
  QUERY_ATTACH_TOKEN_EVENT,
  RUNTIME_FILES_CHANGED_EVENT,
} from "../WorkspaceEventContexts";
import { dataUrlToBase64 } from "./agentChatHelpers";

export type { DrawTool, DrawShape, DrawScope } from "@/lib/drawings";

export interface DrawTab {
  id: string;
  name: string;
  imageDataUrl: string | null;
  isPinned: boolean;
  scope?: DrawScope;
  project_id?: string | null;
  focus_id?: string | null;
  session_id?: string | null;
  shapes?: DrawShape[];
  selected?: boolean;
  persisted?: boolean;
  createdLocally?: boolean;
}

export interface DrawSessionOption {
  id: string;
  title?: string;
}

export interface UseDrawModalOptions {
  projectId?: string | null;
  sessionId?: string | null;
  focusId?: string | null;
  sessions?: DrawSessionOption[];
}

const DEFAULT_TAB: DrawTab = {
  id: "tab-1",
  name: "Tab 1",
  imageDataUrl: null,
  isPinned: false,
  scope: "workspace",
  project_id: null,
  focus_id: null,
  session_id: null,
  shapes: [],
  selected: false,
  persisted: false,
};

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => !element.hasAttribute("disabled") && element.getAttribute("aria-hidden") !== "true",
  );
}

function shapesOf(tab: DrawTab | undefined): DrawShape[] {
  return Array.isArray(tab?.shapes) ? tab.shapes : [];
}

function emitDrawingsChanged() {
  window.dispatchEvent(new CustomEvent(DRAWINGS_CHANGED_EVENT));
}

export function useDrawModal(options: UseDrawModalOptions = {}) {
  const { projectId = null, sessionId = null, focusId = null, sessions = [] } = options;
  const [showDrawModal, setShowDrawModal] = useState(false);
  const [drawTarget, setDrawTarget] = useState<DrawTarget>("query");

  const [tabs, setTabs] = useState<DrawTab[]>([DEFAULT_TAB]);
  const [activeTabId, setActiveTabId] = useState<string>("tab-1");
  const tabsRef = useRef<DrawTab[]>([DEFAULT_TAB]);
  tabsRef.current = tabs;
  const activeTabIdRef = useRef<string>("tab-1");
  activeTabIdRef.current = activeTabId;

  const [filter, setFilter] = useState<DrawFilterState>({
    projectId: DRAW_FILTER_ALL,
    focusId: DRAW_FILTER_ALL,
    sessionId: DRAW_FILTER_ALL,
  });
  const filterRef = useRef(filter);
  filterRef.current = filter;

  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [focuses, setFocuses] = useState<FocusRecord[]>([]);

  const [activeTool, setActiveTool] = useState<DrawTool>("pen");
  const [strokeColor, setStrokeColor] = useState<string>("#ffffff");
  const [strokeWidth, setStrokeWidth] = useState<number>(3);

  const [history, setHistory] = useState<DrawShape[][]>([]);
  const [historyIndex, setHistoryIndex] = useState<number>(-1);

  const drawCanvasRef = useRef<HTMLCanvasElement>(null);
  const drawModalRef = useRef<HTMLDivElement>(null);
  const drawCloseButtonRef = useRef<HTMLButtonElement>(null);
  const drawRestoreFocusRef = useRef<HTMLElement | null>(null);
  const drawingRef = useRef(false);
  const drawLastPointRef = useRef<{ x: number; y: number } | null>(null);
  const drawStartPointRef = useRef<{ x: number; y: number } | null>(null);
  const snapshotRef = useRef<ImageData | null>(null);
  const persistTimerRef = useRef<number | null>(null);

  const focusSessionIds = focuses.find((item) => item.id === filter.focusId)?.session_ids ?? [];

  const visibleTabs = tabs.filter((tab) =>
    drawingMatchesFilter(
      {
        project_id: tab.project_id ?? null,
        focus_id: tab.focus_id ?? null,
        session_id: tab.session_id ?? null,
      },
      filter,
      focusSessionIds,
    ),
  );

  const loadTabCanvas = useCallback((tab: DrawTab | undefined) => {
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    renderShapesToCanvas(canvas, shapesOf(tab));
  }, []);

  const persistTab = useCallback(async (tab: DrawTab) => {
    const payload = {
      name: tab.name,
      pinned: tab.isPinned,
      scope: tab.scope,
      project_id: tab.project_id,
      focus_id: tab.focus_id,
      session_id: tab.session_id,
      shapes: (tab.shapes ?? []) as unknown as Array<Record<string, unknown>>,
    };
    const isLocal = !tab.persisted || tab.id.startsWith("tab-") || tab.id.startsWith("local-");
    if (isLocal && !tab.createdLocally && shapesOf(tab).length === 0) {
      return tab;
    }
    try {
      const saved = isLocal
        ? await createDrawing(payload)
        : await updateDrawing(tab.id, payload);
      const next = {
        ...tab,
        id: saved.id,
        name: saved.name,
        isPinned: saved.pinned,
        scope: saved.scope,
        project_id: saved.project_id,
        focus_id: saved.focus_id,
        session_id: saved.session_id,
        shapes: (saved.shapes ?? []) as unknown as DrawShape[],
        persisted: true,
      };
      setTabs((prev) => prev.map((item) => (item.id === tab.id ? next : item)));
      if (activeTabIdRef.current === tab.id) {
        setActiveTabId(next.id);
      }
      emitDrawingsChanged();
      return next;
    } catch {
      return tab;
    }
  }, []);

  const schedulePersist = useCallback(
    (tabId: string) => {
      if (persistTimerRef.current) {
        window.clearTimeout(persistTimerRef.current);
      }
      persistTimerRef.current = window.setTimeout(() => {
        const tab = tabsRef.current.find((item) => item.id === tabId);
        if (!tab) return;
        void persistTab(tab);
      }, 350);
    },
    [persistTab],
  );

  const refreshDrawings = useCallback(async () => {
    try {
      const payload = await listDrawings();
      const nextTabs = payload.drawings.map((record) => {
        const existing = tabsRef.current.find((tab) => tab.id === record.id);
        return {
          ...drawingToTab({
            ...record,
            shapes: (record.shapes ?? []) as unknown as DrawShape[],
          }),
          selected: existing?.selected ?? false,
        };
      });
      if (nextTabs.length === 0) {
        return;
      }
      setTabs(nextTabs);
      const stillActive = nextTabs.some((tab) => tab.id === activeTabIdRef.current);
      const nextActive = stillActive
        ? activeTabIdRef.current
        : nextTabs[0].id;
      setActiveTabId(nextActive);
      const active = nextTabs.find((tab) => tab.id === nextActive);
      loadTabCanvas(active);
      setHistory([shapesOf(active)]);
      setHistoryIndex(0);
    } catch {
      // Keep local tabs when the API is unavailable (tests / offline).
    }
  }, [loadTabCanvas]);

  const applyDefaultFilter = useCallback(() => {
    setFilter({
      projectId: projectId || DRAW_FILTER_ALL,
      focusId: focusId || DRAW_FILTER_ALL,
      sessionId: sessionId || DRAW_FILTER_ALL,
    });
  }, [focusId, projectId, sessionId]);

  const openDrawModal = useCallback(
    (target: DrawTarget = "query") => {
      setDrawTarget(target);
      applyDefaultFilter();
      setShowDrawModal(true);
      void (async () => {
        try {
          const projectPayload = await listProjects();
          setProjects(projectPayload.projects ?? []);
        } catch {
          setProjects([]);
        }
        await refreshDrawings();
        setTimeout(() => {
          const currentTab = tabsRef.current.find((t) => t.id === activeTabIdRef.current);
          loadTabCanvas(currentTab);
        }, 0);
      })();
    },
    [applyDefaultFilter, loadTabCanvas, refreshDrawings],
  );

  const closeDrawModal = useCallback(() => {
    const current = tabsRef.current.find((tab) => tab.id === activeTabIdRef.current);
    if (current) {
      void persistTab(current);
    }
    setShowDrawModal(false);
  }, [persistTab]);

  useEffect(() => {
    if (!showDrawModal) return;
    if (!filter.projectId || filter.projectId === DRAW_FILTER_ALL) {
      setFocuses([]);
      return;
    }
    let cancelled = false;
    void listFocuses(filter.projectId)
      .then((payload) => {
        if (!cancelled) setFocuses(payload.focuses ?? []);
      })
      .catch(() => {
        if (!cancelled) setFocuses([]);
      });
    return () => {
      cancelled = true;
    };
  }, [filter.projectId, showDrawModal]);

  const setFilterProject = useCallback((projectValue: string) => {
    setFilter({
      projectId: projectValue || DRAW_FILTER_ALL,
      focusId: DRAW_FILTER_ALL,
      sessionId: DRAW_FILTER_ALL,
    });
  }, []);

  const setFilterFocus = useCallback((focusValue: string) => {
    setFilter((current) => ({
      ...current,
      focusId: focusValue || DRAW_FILTER_ALL,
      sessionId: DRAW_FILTER_ALL,
    }));
  }, []);

  const setFilterSession = useCallback((sessionValue: string) => {
    setFilter((current) => ({
      ...current,
      sessionId: sessionValue || DRAW_FILTER_ALL,
    }));
  }, []);

  const selectTab = useCallback(
    (tabId: string) => {
      if (tabId === activeTabIdRef.current) return;
      const previous = tabsRef.current.find((tab) => tab.id === activeTabIdRef.current);
      if (previous) void persistTab(previous);
      setActiveTabId(tabId);
      const targetTab = tabsRef.current.find((t) => t.id === tabId);
      loadTabCanvas(targetTab);
      setHistory([shapesOf(targetTab)]);
      setHistoryIndex(0);
    },
    [loadTabCanvas, persistTab],
  );

  const addTab = useCallback(() => {
    const currentFilter = filterRef.current;
    const scope = inferDrawScope(currentFilter);
    const project_id = currentFilter.projectId !== DRAW_FILTER_ALL ? currentFilter.projectId : null;
    const focus_id = currentFilter.focusId !== DRAW_FILTER_ALL ? currentFilter.focusId : null;
    const session_id = currentFilter.sessionId !== DRAW_FILTER_ALL ? currentFilter.sessionId : null;
    const localName = `Tab ${tabsRef.current.length + 1}`;
    const localTab: DrawTab = {
      id: `local-${Date.now()}`,
      name: localName,
      imageDataUrl: null,
      isPinned: false,
      scope,
      project_id,
      focus_id,
      session_id,
      shapes: [],
      selected: false,
      persisted: false,
      createdLocally: true,
    };
    setTabs((prev) => [...prev, localTab]);
    setActiveTabId(localTab.id);
    loadTabCanvas(localTab);
    setHistory([[]]);
    setHistoryIndex(0);
  }, [loadTabCanvas]);

  const closeTab = useCallback(
    (tabId: string) => {
      const targetTab = tabsRef.current.find((t) => t.id === tabId);
      if (targetTab?.isPinned) {
        return;
      }
      if (targetTab?.persisted && !tabId.startsWith("tab-") && !tabId.startsWith("local-")) {
        void deleteDrawing(tabId)
          .then(() => emitDrawingsChanged())
          .catch(() => undefined);
      }
      const remainingTabs = tabsRef.current.filter((t) => t.id !== tabId);
      if (remainingTabs.length === 0) {
        const freshTab: DrawTab = {
          ...DEFAULT_TAB,
          id: `local-${Date.now()}`,
          scope: inferDrawScope(filterRef.current),
          project_id: filterRef.current.projectId !== DRAW_FILTER_ALL ? filterRef.current.projectId : null,
          focus_id: filterRef.current.focusId !== DRAW_FILTER_ALL ? filterRef.current.focusId : null,
          session_id: filterRef.current.sessionId !== DRAW_FILTER_ALL ? filterRef.current.sessionId : null,
        };
        setTabs([freshTab]);
        setActiveTabId(freshTab.id);
        loadTabCanvas(freshTab);
        setHistory([[]]);
        setHistoryIndex(0);
        void (async () => {
          try {
            const saved = await createDrawing({
              name: freshTab.name,
              scope: freshTab.scope,
              project_id: freshTab.project_id,
              focus_id: freshTab.focus_id,
              session_id: freshTab.session_id,
            });
            const next = drawingToTab({ ...saved, shapes: (saved.shapes ?? []) as unknown as DrawShape[] });
            setTabs([next]);
            setActiveTabId(next.id);
            emitDrawingsChanged();
          } catch {
            // keep local blank tab
          }
        })();
        return;
      }
      setTabs(remainingTabs);
      if (activeTabIdRef.current === tabId) {
        const nextActive = remainingTabs[remainingTabs.length - 1];
        setActiveTabId(nextActive.id);
        loadTabCanvas(nextActive);
        setHistory([shapesOf(nextActive)]);
        setHistoryIndex(0);
      }
    },
    [loadTabCanvas],
  );

  const togglePinTab = useCallback(
    (tabId: string) => {
      setTabs((prev) => {
        const next = prev.map((tab) => (tab.id === tabId ? { ...tab, isPinned: !tab.isPinned } : tab));
        const updated = next.find((tab) => tab.id === tabId);
        if (updated) schedulePersist(updated.id);
        return next;
      });
    },
    [schedulePersist],
  );

  const renameTab = useCallback(
    (tabId: string, name: string) => {
      const trimmed = name.trim();
      if (!trimmed) return;
      setTabs((prev) => prev.map((tab) => (tab.id === tabId ? { ...tab, name: trimmed } : tab)));
      schedulePersist(tabId);
    },
    [schedulePersist],
  );

  const toggleSelectTab = useCallback((tabId: string) => {
    setTabs((prev) => prev.map((tab) => (tab.id === tabId ? { ...tab, selected: !tab.selected } : tab)));
  }, []);

  const commitShapes = useCallback(
    (nextShapes: DrawShape[]) => {
      const currentId = activeTabIdRef.current;
      setTabs((prev) => prev.map((tab) => (tab.id === currentId ? { ...tab, shapes: nextShapes } : tab)));
      const canvas = drawCanvasRef.current;
      if (canvas) renderShapesToCanvas(canvas, nextShapes);
      setHistory((prev) => {
        const clipped = prev.slice(0, historyIndex + 1);
        clipped.push(nextShapes);
        return clipped;
      });
      setHistoryIndex((prev) => prev + 1);
      schedulePersist(currentId);
    },
    [historyIndex, schedulePersist],
  );

  const commitShape = useCallback(
    (shape: DrawShape) => {
      const current = tabsRef.current.find((tab) => tab.id === activeTabIdRef.current);
      commitShapes([...shapesOf(current), shape]);
    },
    [commitShapes],
  );

  const clearDrawCanvas = useCallback(() => {
    commitShapes([]);
  }, [commitShapes]);

  const handleUndo = useCallback(() => {
    if (historyIndex <= 0) {
      commitShapes([]);
      setHistoryIndex(-1);
      return;
    }
    const prevIndex = historyIndex - 1;
    const target = history[prevIndex] ?? [];
    const currentId = activeTabIdRef.current;
    setTabs((prev) => prev.map((tab) => (tab.id === currentId ? { ...tab, shapes: target } : tab)));
    const canvas = drawCanvasRef.current;
    if (canvas) renderShapesToCanvas(canvas, target);
    setHistoryIndex(prevIndex);
    schedulePersist(currentId);
  }, [history, historyIndex, schedulePersist]);

  const handleRedo = useCallback(() => {
    if (historyIndex >= history.length - 1) return;
    const nextIndex = historyIndex + 1;
    const target = history[nextIndex] ?? [];
    const currentId = activeTabIdRef.current;
    setTabs((prev) => prev.map((tab) => (tab.id === currentId ? { ...tab, shapes: target } : tab)));
    const canvas = drawCanvasRef.current;
    if (canvas) renderShapesToCanvas(canvas, target);
    setHistoryIndex(nextIndex);
    schedulePersist(currentId);
  }, [history, historyIndex, schedulePersist]);

  const attachDrawToQuery = useCallback(() => {
    const selected = tabsRef.current.filter((tab) => tab.selected);
    const targets = selected.length > 0
      ? selected
      : tabsRef.current.filter((tab) => tab.id === activeTabIdRef.current);
    void (async () => {
      for (const tab of targets) {
        const filename = `${tab.name.replace(/\s+/g, "-").toLowerCase() || "drawing"}.png`;
        const file = await shapesToPngFile(shapesOf(tab), filename);
        if (!file) continue;
        window.dispatchEvent(
          new CustomEvent(QUERY_ATTACH_TOKEN_EVENT, {
            detail: {
              token: mentionDrawing(tab.id),
              fileName: filename,
              file,
              kind: "drawing",
              label: tab.name,
              detail: `${tab.scope ?? "workspace"} drawing`,
            },
          }),
        );
      }
      setShowDrawModal(false);
    })();
  }, []);

  const saveDrawToFiles = useCallback(
    async (targetProjectId?: string | null) => {
      const projectToken = String(targetProjectId ?? projectId ?? "").trim();
      if (!projectToken) {
        toast.error("Select a project before saving a drawing.");
        return;
      }
      const current = tabsRef.current.find((tab) => tab.id === activeTabIdRef.current);
      const canvas = drawCanvasRef.current;
      if (!canvas) return;
      renderShapesToCanvas(canvas, shapesOf(current));
      try {
        const fileName = `${(current?.name || "drawing").replace(/\s+/g, "-")}-${Date.now()}.png`;
        const encoded = dataUrlToBase64(canvas.toDataURL("image/png"));
        await createRuntimeFile({
          project_id: projectToken,
          filename: fileName,
          title: fileName,
          content_base64: encoded.base64,
          media_type: encoded.mediaType,
          source: "draw",
          source_tool_name: "draw_canvas",
        });
        window.dispatchEvent(
          new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: projectToken } }),
        );
        toast.success("Saved drawing to files.");
        setShowDrawModal(false);
      } catch (cause) {
        toast.error(cause instanceof Error ? cause.message : "Failed to save drawing.");
      }
    },
    [projectId],
  );

  const drawLine = useCallback((x0: number, y0: number, x1: number, y1: number) => {
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.stroke();
  }, []);

  useEffect(() => {
    if (!showDrawModal) return;
    const visible = tabsRef.current.filter((tab) =>
      drawingMatchesFilter(
        {
          project_id: tab.project_id ?? null,
          focus_id: tab.focus_id ?? null,
          session_id: tab.session_id ?? null,
        },
        filter,
        focuses.find((item) => item.id === filter.focusId)?.session_ids ?? [],
      ),
    );
    if (visible.length === 0) return;
    if (!visible.some((tab) => tab.id === activeTabIdRef.current)) {
      setActiveTabId(visible[0].id);
      loadTabCanvas(visible[0]);
      setHistory([shapesOf(visible[0])]);
      setHistoryIndex(0);
    }
  }, [filter, focuses, loadTabCanvas, showDrawModal, tabs]);

  useEffect(() => {
    if (!showDrawModal) return;
    const modal = drawModalRef.current;
    if (!modal) return;

    drawRestoreFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const initialFocus = drawCloseButtonRef.current ?? getFocusableElements(modal)[0] ?? modal;
    requestAnimationFrame(() => initialFocus.focus());

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeDrawModal();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = getFocusableElements(modal);
      if (!focusable.length) {
        event.preventDefault();
        modal.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const activeElement = document.activeElement;
      if (event.shiftKey && (activeElement === first || activeElement === modal)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      drawRestoreFocusRef.current?.focus();
      drawRestoreFocusRef.current = null;
    };
  }, [showDrawModal, closeDrawModal]);

  const sessionOptions = sessions.filter((session) => {
    if (filter.projectId !== DRAW_FILTER_ALL) {
      const projectSessionIds = new Set(getSessionIdsForProject(filter.projectId));
      if (projectSessionIds.size > 0 && !projectSessionIds.has(session.id)) {
        return false;
      }
    }
    if (filter.focusId !== DRAW_FILTER_ALL) {
      return (focuses.find((item) => item.id === filter.focusId)?.session_ids ?? []).includes(session.id);
    }
    return true;
  });

  return {
    showDrawModal,
    drawTarget,
    openDrawModal,
    closeDrawModal,
    drawCanvasRef,
    drawModalRef,
    drawCloseButtonRef,
    drawingRef,
    drawLastPointRef,
    drawStartPointRef,
    snapshotRef,
    clearDrawCanvas,
    attachDrawToQuery,
    saveDrawToFiles,
    drawLine,
    tabs,
    visibleTabs,
    activeTabId,
    selectTab,
    addTab,
    closeTab,
    togglePinTab,
    renameTab,
    toggleSelectTab,
    commitShape,
    handleUndo,
    handleRedo,
    filter,
    setFilterProject,
    setFilterFocus,
    setFilterSession,
    projects,
    focuses,
    sessions: sessionOptions,
    activeTool,
    setActiveTool,
    strokeColor,
    setStrokeColor,
    strokeWidth,
    setStrokeWidth,
    history,
    historyIndex,
    setHistory,
    setHistoryIndex,
  };
}
