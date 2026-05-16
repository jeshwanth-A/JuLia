"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";

export const WORKSPACE_STATE_STORAGE_KEY = "julia-workspace-state-v1";
const ACTIVE_PROJECT_STORAGE_KEY = "julia-active-project-id";
const LEGACY_CONTEXT_TAB_STORAGE_KEY = "julia-context-active-tab-v1";
export const DEFAULT_SPLIT_RATIO = 0.5;
export const MIN_SIDEBAR_WIDTH = 200;
export const MAX_SIDEBAR_WIDTH = 400;
export const DEFAULT_SIDEBAR_WIDTH = 252;
export const SAVED_WORKSPACE_VIEW_STORAGE_KEY = "julia-saved-workspace-view-v1";

export type ContextPanelTab = "files" | "tools" | "settings" | "store" | "views";
export type ResourceSubTab = "files" | "programs" | "models" | "project-hub" | "tools" | "agent" | "views";
export type SidebarTab = "projects" | "sessions";
export type WorkspaceThemePreference = "dark";

export interface SavedWorkspaceView {
  version: 1;
  saved_at: string;
  theme_preference: WorkspaceThemePreference;
  appearance: {
    core_theme: string;
    font_family: string;
    font_size: number;
    accent_color: string;
  };
  layout: {
    split_ratio: number;
    sidebar_open: boolean;
    chat_open: boolean;
    context_open: boolean;
    sidebar_tab: SidebarTab;
    resource_sub_tab: ResourceSubTab;
    sidebar_width: number;
  };
}

function isContextPanelTab(value: unknown): value is ContextPanelTab {
  return value === "files" || value === "tools" || value === "settings" || value === "store" || value === "views";
}

function isSidebarTab(value: unknown): value is SidebarTab {
  return value === "projects" || value === "sessions";
}

function isResourceSubTab(value: unknown): value is ResourceSubTab {
  return value === "files" || value === "programs" || value === "models" || value === "project-hub" || value === "tools" || value === "agent" || value === "views";
}

function normalizeLegacyContextTab(value: unknown): ContextPanelTab {
  return isContextPanelTab(value) ? value : "files";
}

function normalizeLegacyResourceSubTab(value: unknown): ResourceSubTab {
  if (value === "agent" || value === "agents") return "agent";
  if (value === "project-hub" || value === "projects") return "models";
  if (value === "models") return "models";
  if (value === "settings") return "agent";
  if (value === "views") return "files";
  if (value === "store") return "files";
  return isResourceSubTab(value) ? value : "files";
}

function resourceSubTabToContextTab(value: ResourceSubTab): ContextPanelTab {
  if (value === "tools") return "tools";
  if (value === "agent" || value === "models") return "settings";
  return "files";
}

function normalizeSidebarTab(value: unknown): SidebarTab {
  if (value === "items" || value === "work-items") {
    return "sessions";
  }
  return isSidebarTab(value) ? value : "sessions";
}

function resolveInitialResourceSubTab(currentProjectId: string | null, preferred: unknown): ResourceSubTab {
  if (preferred === "views") {
    return currentProjectId ? "files" : "models";
  }
  if (preferred === "project-hub") {
    return "models";
  }
  if (isResourceSubTab(preferred)) {
    return preferred;
  }
  if (preferred !== undefined && preferred !== null && String(preferred).trim()) {
    return normalizeLegacyResourceSubTab(preferred);
  }
  return currentProjectId ? "files" : "models";
}

function normalizeSidebarWidth(value: unknown): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return DEFAULT_SIDEBAR_WIDTH;
  }
  return Math.max(MIN_SIDEBAR_WIDTH, Math.min(MAX_SIDEBAR_WIDTH, parsed));
}

export interface DurableWorkspaceState {
  splitRatio: number;
  chatOpen: boolean;
  contextOpen: boolean;
  sidebarOpen: boolean;
  sidebarTab: SidebarTab;
  currentProjectId: string | null;
  contextTab: ContextPanelTab;
  resourceSubTab: ResourceSubTab;
  sidebarWidth: number;
  autoScrollEnabled: boolean;
}

export interface InteractionFileRequest {
  path: string;
  requestId: number;
}

export interface InteractionProgramRequest {
  requestId: number;
  path?: string | null;
  programId?: string | null;
}

export interface WorkspaceState extends DurableWorkspaceState {
  isHydrated: boolean;
  isLoading: boolean;
  error: string | null;
  aboutOverlayOpen: boolean;
  settingsOverlayOpen: boolean;
  storeOverlayOpen: boolean;
  memoryOverlayOpen: boolean;
  sessionsOverlayOpen: boolean;
  viewsOverlayOpen: boolean;
  actionLogsOverlayOpen: boolean;
  interactionFileRequest: InteractionFileRequest | null;
  interactionProgramRequest: InteractionProgramRequest | null;
}

interface WorkspaceStateContextValue {
  state: WorkspaceState;
  setIsLoading: Dispatch<SetStateAction<boolean>>;
  setError: Dispatch<SetStateAction<string | null>>;
  setSplitRatio: Dispatch<SetStateAction<number>>;
  setChatOpen: Dispatch<SetStateAction<boolean>>;
  setContextOpen: Dispatch<SetStateAction<boolean>>;
  setSidebarOpen: Dispatch<SetStateAction<boolean>>;
  setSidebarTab: Dispatch<SetStateAction<SidebarTab>>;
  setCurrentProjectId: Dispatch<SetStateAction<string | null>>;
  setContextTab: Dispatch<SetStateAction<ContextPanelTab>>;
  setResourceSubTab: Dispatch<SetStateAction<ResourceSubTab>>;
  setSidebarWidth: Dispatch<SetStateAction<number>>;
  setAutoScrollEnabled: Dispatch<SetStateAction<boolean>>;
  setAboutOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setSettingsOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setStoreOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setMemoryOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setSessionsOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setViewsOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setActionLogsOverlayOpen: Dispatch<SetStateAction<boolean>>;
  setInteractionFileRequest: Dispatch<SetStateAction<InteractionFileRequest | null>>;
  setInteractionProgramRequest: Dispatch<SetStateAction<InteractionProgramRequest | null>>;
  applyOptimistic: <T>(apply: () => Promise<T>, rollback: () => void) => Promise<T>;
}

const WorkspaceStateContext = createContext<WorkspaceStateContextValue | null>(null);

export function WorkspaceStateProvider({ children }: { children: React.ReactNode }) {
  const [isHydrated, setIsHydrated] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [splitRatio, setSplitRatio] = useState(0.5);
  const [chatOpen, setChatOpen] = useState(true);
  const [contextOpen, setContextOpen] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sidebarWidth, setSidebarWidth] = useState(DEFAULT_SIDEBAR_WIDTH);
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>("projects");
  const [currentProjectId, setCurrentProjectId] = useState<string | null>(null);
  const [contextTab, setContextTab] = useState<ContextPanelTab>("files");
  const [resourceSubTab, setResourceSubTab] = useState<ResourceSubTab>("files");
  const [autoScrollEnabled, setAutoScrollEnabled] = useState(true);
  const [aboutOverlayOpen, setAboutOverlayOpen] = useState(false);
  const [settingsOverlayOpen, setSettingsOverlayOpen] = useState(false);
  const [storeOverlayOpen, setStoreOverlayOpen] = useState(false);
  const [memoryOverlayOpen, setMemoryOverlayOpen] = useState(false);
  const [sessionsOverlayOpen, setSessionsOverlayOpen] = useState(false);
  const [viewsOverlayOpen, setViewsOverlayOpen] = useState(false);
  const [actionLogsOverlayOpen, setActionLogsOverlayOpen] = useState(false);
  const [interactionFileRequest, setInteractionFileRequest] = useState<InteractionFileRequest | null>(null);
  const [interactionProgramRequest, setInteractionProgramRequest] = useState<InteractionProgramRequest | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const fallbackProjectId = window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY);
    const normalizedFallbackProjectId = fallbackProjectId && fallbackProjectId.trim() ? fallbackProjectId : null;
    const legacyContextTab = window.localStorage.getItem(LEGACY_CONTEXT_TAB_STORAGE_KEY);
    try {
      const raw = window.localStorage.getItem(WORKSPACE_STATE_STORAGE_KEY);
      if (!raw) {
        setSplitRatio(DEFAULT_SPLIT_RATIO);
        setChatOpen(true);
        setContextOpen(true);
        setSidebarOpen(true);
        setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
        setSidebarTab("projects");
        setCurrentProjectId(normalizedFallbackProjectId);
        setContextTab(normalizeLegacyContextTab(legacyContextTab));
        setResourceSubTab(resolveInitialResourceSubTab(normalizedFallbackProjectId, legacyContextTab));
        setAutoScrollEnabled(true);
        return;
      }
      const payload = JSON.parse(raw) as Partial<DurableWorkspaceState>;
      const nextProjectId =
        typeof payload.currentProjectId === "string" && payload.currentProjectId.trim()
          ? payload.currentProjectId
          : normalizedFallbackProjectId;
      setSplitRatio(
        typeof payload.splitRatio === "number" && payload.splitRatio > 0 && payload.splitRatio < 1
          ? payload.splitRatio
          : DEFAULT_SPLIT_RATIO,
      );
      setChatOpen(payload.chatOpen !== false);
      setContextOpen(payload.contextOpen !== false);
      setSidebarOpen(payload.sidebarOpen !== false);
      setSidebarWidth(normalizeSidebarWidth(payload.sidebarWidth));
      setSidebarTab(normalizeSidebarTab(payload.sidebarTab));
      setCurrentProjectId(nextProjectId);
      setAutoScrollEnabled(payload.autoScrollEnabled !== false);
      setContextTab(
        isContextPanelTab(payload.contextTab)
          ? payload.contextTab
          : normalizeLegacyContextTab(legacyContextTab),
      );
      setResourceSubTab(resolveInitialResourceSubTab(nextProjectId, payload.resourceSubTab ?? payload.contextTab ?? legacyContextTab));
    } catch {
      setSplitRatio(DEFAULT_SPLIT_RATIO);
      setChatOpen(true);
      setContextOpen(true);
      setSidebarOpen(true);
      setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
      setSidebarTab("projects");
      setCurrentProjectId(normalizedFallbackProjectId);
      setContextTab(normalizeLegacyContextTab(legacyContextTab));
      setResourceSubTab(resolveInitialResourceSubTab(normalizedFallbackProjectId, legacyContextTab));
      setAutoScrollEnabled(true);
    } finally {
      setIsHydrated(true);
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!isHydrated) return;
    const payload: DurableWorkspaceState = {
      splitRatio,
      chatOpen,
      contextOpen,
      sidebarOpen,
      sidebarTab,
      currentProjectId,
      contextTab,
      resourceSubTab,
      sidebarWidth,
      autoScrollEnabled,
    };
    window.localStorage.setItem(WORKSPACE_STATE_STORAGE_KEY, JSON.stringify(payload));
    if (currentProjectId) {
      window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, currentProjectId);
    } else {
      window.localStorage.removeItem(ACTIVE_PROJECT_STORAGE_KEY);
    }
    window.localStorage.setItem(LEGACY_CONTEXT_TAB_STORAGE_KEY, contextTab);
  }, [chatOpen, contextOpen, contextTab, currentProjectId, isHydrated, resourceSubTab, sidebarOpen, sidebarTab, sidebarWidth, splitRatio, autoScrollEnabled]);

  useEffect(() => {
    const nextContextTab = resourceSubTabToContextTab(resourceSubTab);
    setContextTab((current) => (current === nextContextTab ? current : nextContextTab));
  }, [resourceSubTab]);

  useEffect(() => {
    if (!currentProjectId) {
      return;
    }
    setResourceSubTab((current) => (current === "project-hub" ? "models" : current));
  }, [currentProjectId]);

  const applyOptimistic = useCallback(
    async <T,>(apply: () => Promise<T>, rollback: () => void) => {
      try {
        return await apply();
      } catch (error) {
        rollback();
        throw error;
      }
    },
    [],
  );

  const state = useMemo<WorkspaceState>(
    () => ({
      isHydrated,
      isLoading,
      error,
      splitRatio,
      chatOpen,
      contextOpen,
      sidebarOpen,
      sidebarWidth,
      sidebarTab,
      currentProjectId,
      contextTab,
      resourceSubTab,
      autoScrollEnabled,
      aboutOverlayOpen,
      settingsOverlayOpen,
      storeOverlayOpen,
      memoryOverlayOpen,
      sessionsOverlayOpen,
      viewsOverlayOpen,
      actionLogsOverlayOpen,
      interactionFileRequest,
      interactionProgramRequest,
    }),
    [aboutOverlayOpen, actionLogsOverlayOpen, autoScrollEnabled, chatOpen, contextOpen, contextTab, currentProjectId, error, interactionFileRequest, interactionProgramRequest, isHydrated, isLoading, memoryOverlayOpen, resourceSubTab, sessionsOverlayOpen, settingsOverlayOpen, sidebarOpen, sidebarTab, sidebarWidth, splitRatio, storeOverlayOpen, viewsOverlayOpen],
  );

  const value = useMemo<WorkspaceStateContextValue>(
    () => ({
      state,
      setIsLoading,
      setError,
      setSplitRatio,
      setChatOpen,
      setContextOpen,
      setSidebarOpen,
      setSidebarTab,
      setCurrentProjectId,
      setContextTab,
      setResourceSubTab,
      setSidebarWidth,
      setAutoScrollEnabled,
      setAboutOverlayOpen,
      setSettingsOverlayOpen,
      setStoreOverlayOpen,
      setMemoryOverlayOpen,
      setSessionsOverlayOpen,
      setViewsOverlayOpen,
      setActionLogsOverlayOpen,
      setInteractionFileRequest,
      setInteractionProgramRequest,
      applyOptimistic,
    }),
    [applyOptimistic, state],
  );

  return <WorkspaceStateContext.Provider value={value}>{children}</WorkspaceStateContext.Provider>;
}

export function useWorkspaceState() {
  const context = useContext(WorkspaceStateContext);
  if (!context) {
    throw new Error("useWorkspaceState must be used inside WorkspaceStateProvider.");
  }
  return context;
}
