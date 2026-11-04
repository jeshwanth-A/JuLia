"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";

import { listProjects } from "@/lib/api";
import {
  getActiveForgeRuntimeMode,
  getRuntimeScopedStorageKey,
  type ForgeRuntimeMode,
} from "@/lib/forgeRuntimeMode";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";

export const WORKSPACE_STATE_STORAGE_KEY = "julia-workspace-state-v1";
const ACTIVE_PROJECT_STORAGE_KEY = "julia-active-project-id";
const LEGACY_CONTEXT_TAB_STORAGE_KEY = "julia-context-active-tab-v1";

function workspaceStateStorageKey(mode: ForgeRuntimeMode = getActiveForgeRuntimeMode()): string {
  return getRuntimeScopedStorageKey(WORKSPACE_STATE_STORAGE_KEY, mode);
}

function activeProjectStorageKey(mode: ForgeRuntimeMode = getActiveForgeRuntimeMode()): string {
  return getRuntimeScopedStorageKey(ACTIVE_PROJECT_STORAGE_KEY, mode);
}

function safeGetStorageItem(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function readScopedOrLegacy(scopedKey: string, legacyKey: string, mode: ForgeRuntimeMode): string | null {
  const scoped = safeGetStorageItem(scopedKey);
  if (scoped) {
    return scoped;
  }
  // Legacy unscoped keys only migrate into Dev so Publish stays a blank slate.
  if (mode !== "dev") {
    return null;
  }
  return safeGetStorageItem(legacyKey);
}
export const DEFAULT_SPLIT_RATIO = 0.5;
export const MIN_SIDEBAR_WIDTH = 220;
export const MAX_SIDEBAR_WIDTH = 420;
export const DEFAULT_SIDEBAR_WIDTH = 260;
export const SAVED_WORKSPACE_VIEW_STORAGE_KEY = "julia-saved-workspace-view-v1";

export type ContextPanelTab = "files" | "tools" | "settings" | "store" | "views";
export type ResourceSubTab = "files" | "programs" | "models" | "project-hub" | "tools" | "plugins" | "agent" | "skills" | "views" | "focus";
export type SidebarTab = "projects" | "sessions";
/** Full-screen shell views — ordered chrome tabs, not overlays. */
export type ShellView = "workspace" | "difference" | "monitor";
export type WorkspaceThemePreference = "dark";

export interface SavedWorkspaceView {
  version: 1;
  saved_at: string;
  theme_preference: WorkspaceThemePreference;
  appearance: {
    core_theme: string;
    font_family: string;
    font_family_content?: string;
    font_family_code?: string;
    font_size: number;
    font_size_query?: number;
    font_size_response?: number;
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
  return value === "files" || value === "programs" || value === "models" || value === "project-hub" || value === "tools" || value === "plugins" || value === "agent" || value === "skills" || value === "views" || value === "focus";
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
  if (value === "focus") return "files";
  return isResourceSubTab(value) ? value : "files";
}

function resourceSubTabToContextTab(value: ResourceSubTab): ContextPanelTab {
  if (value === "tools" || value === "plugins") return "tools";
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

async function resolveHydratedProjectId(
  projectId: string | null,
  mode: ForgeRuntimeMode,
  signal: AbortSignal,
): Promise<string | null> {
  try {
    const response = await listProjects(signal);
    const projects = response.projects ?? [];
    if (projectId && projects.some((project) => project.id === projectId)) {
      return projectId;
    }
    if (mode === "dev" && projects.length > 0) {
      const creatorProject = projects.find(
        (project) =>
          project.name?.toLowerCase() === "julia" ||
          project.state?.creator_home === true ||
          project.state?.locked_home === true ||
          project.state?.project_role === "creator_home",
      );
      return creatorProject?.id ?? projects[0]?.id ?? null;
    }
    return null;
  } catch (cause) {
    if (cause instanceof Error && cause.name === "AbortError") {
      throw cause;
    }
    return mode === "publish" ? null : projectId;
  }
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
  shellView: ShellView;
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
  setShellView: Dispatch<SetStateAction<ShellView>>;
  setInteractionFileRequest: Dispatch<SetStateAction<InteractionFileRequest | null>>;
  setInteractionProgramRequest: Dispatch<SetStateAction<InteractionProgramRequest | null>>;
  applyOptimistic: <T>(apply: () => Promise<T>, rollback: () => void) => Promise<T>;
}

const WorkspaceStateContext = createContext<WorkspaceStateContextValue | null>(null);

export function WorkspaceStateProvider({ children }: { children: React.ReactNode }) {
  const runtimeMode = useForgeRuntimeMode();
  const [isHydrated, setIsHydrated] = useState(false);
  const [hydratedMode, setHydratedMode] = useState<ForgeRuntimeMode | null>(null);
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
  const [shellView, setShellView] = useState<ShellView>("workspace");
  const [interactionFileRequest, setInteractionFileRequest] = useState<InteractionFileRequest | null>(null);
  const [interactionProgramRequest, setInteractionProgramRequest] = useState<InteractionProgramRequest | null>(null);
  const hydrationResourceSubTabChangedRef = useRef(false);

  // Re-hydrate whenever Dev/Publish mode changes so project selection cannot leak.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const controller = new AbortController();
    let cancelled = false;
    setIsHydrated(false);
    // Clear selection immediately so Publish never flashes Dev JuLia.
    setCurrentProjectId(null);
    hydrationResourceSubTabChangedRef.current = false;

    const mode = runtimeMode;
    const fallbackRaw = readScopedOrLegacy(
      activeProjectStorageKey(mode),
      ACTIVE_PROJECT_STORAGE_KEY,
      mode,
    );
    const normalizedFallbackProjectId = fallbackRaw && fallbackRaw.trim() ? fallbackRaw.trim() : null;
    const legacyContextTab = safeGetStorageItem(LEGACY_CONTEXT_TAB_STORAGE_KEY);
    let candidateProjectId = normalizedFallbackProjectId;
    let preferredResourceSubTab: unknown = legacyContextTab;
    try {
      const raw = readScopedOrLegacy(
        workspaceStateStorageKey(mode),
        WORKSPACE_STATE_STORAGE_KEY,
        mode,
      );
      if (!raw) {
        setSplitRatio(DEFAULT_SPLIT_RATIO);
        setChatOpen(true);
        setContextOpen(true);
        setSidebarOpen(true);
        setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
        setSidebarTab("projects");
        setCurrentProjectId(null);
        setContextTab(normalizeLegacyContextTab(legacyContextTab));
        setResourceSubTab(resolveInitialResourceSubTab(candidateProjectId, legacyContextTab));
        setAutoScrollEnabled(true);
      } else {
        const payload = JSON.parse(raw) as Partial<DurableWorkspaceState>;
        candidateProjectId =
          typeof payload.currentProjectId === "string" && payload.currentProjectId.trim()
            ? payload.currentProjectId
            : normalizedFallbackProjectId;
        preferredResourceSubTab = payload.resourceSubTab ?? payload.contextTab ?? legacyContextTab;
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
        setCurrentProjectId(null);
        setAutoScrollEnabled(payload.autoScrollEnabled !== false);
        setContextTab(
          isContextPanelTab(payload.contextTab)
            ? payload.contextTab
            : normalizeLegacyContextTab(legacyContextTab),
        );
        setResourceSubTab(resolveInitialResourceSubTab(candidateProjectId, preferredResourceSubTab));
      }
    } catch {
      candidateProjectId = normalizedFallbackProjectId;
      preferredResourceSubTab = legacyContextTab;
      setSplitRatio(DEFAULT_SPLIT_RATIO);
      setChatOpen(true);
      setContextOpen(true);
      setSidebarOpen(true);
      setSidebarWidth(DEFAULT_SIDEBAR_WIDTH);
      setSidebarTab("projects");
      setCurrentProjectId(null);
      setContextTab(normalizeLegacyContextTab(legacyContextTab));
      setResourceSubTab(resolveInitialResourceSubTab(candidateProjectId, legacyContextTab));
      setAutoScrollEnabled(true);
    }

    // Publish blank slate: never restore a Dev project id into end-user view.
    if (mode === "publish" && candidateProjectId) {
      // Still validate against publish API; resolveHydratedProjectId clears missing ids.
    }

    void resolveHydratedProjectId(candidateProjectId, mode, controller.signal)
      .then((resolvedProjectId) => {
        if (cancelled || controller.signal.aborted) {
          return;
        }
        setCurrentProjectId((current) => (current === null ? resolvedProjectId : current));
        if (!hydrationResourceSubTabChangedRef.current) {
          setResourceSubTab(resolveInitialResourceSubTab(resolvedProjectId, preferredResourceSubTab));
        }
        setHydratedMode(mode);
        setIsHydrated(true);
      })
      .catch((cause) => {
        if (cancelled || controller.signal.aborted || (cause instanceof Error && cause.name === "AbortError")) {
          return;
        }
        // Fail closed for publish: do not keep a candidate the API could not confirm.
        const safeId = mode === "publish" ? null : candidateProjectId;
        setCurrentProjectId((current) => (current === null ? safeId : current));
        if (!hydrationResourceSubTabChangedRef.current) {
          setResourceSubTab(resolveInitialResourceSubTab(safeId, preferredResourceSubTab));
        }
        setHydratedMode(mode);
        setIsHydrated(true);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [runtimeMode]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!isHydrated || hydratedMode !== runtimeMode) return;
    const mode = runtimeMode;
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
    const stateKey = workspaceStateStorageKey(mode);
    const projectKey = activeProjectStorageKey(mode);
    try {
      window.localStorage.setItem(stateKey, JSON.stringify(payload));
      if (currentProjectId) {
        window.localStorage.setItem(projectKey, currentProjectId);
      } else {
        window.localStorage.removeItem(projectKey);
      }
      // Keep legacy keys aligned only for Dev so older code paths still work.
      if (mode === "dev") {
        window.localStorage.setItem(WORKSPACE_STATE_STORAGE_KEY, JSON.stringify(payload));
        if (currentProjectId) {
          window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, currentProjectId);
        } else {
          window.localStorage.removeItem(ACTIVE_PROJECT_STORAGE_KEY);
        }
        window.localStorage.setItem(LEGACY_CONTEXT_TAB_STORAGE_KEY, contextTab);
      }
    } catch {
      // Storage is best-effort; disabled or full storage must not break the workspace.
    }
  }, [chatOpen, contextOpen, contextTab, currentProjectId, hydratedMode, isHydrated, resourceSubTab, runtimeMode, sidebarOpen, sidebarTab, sidebarWidth, splitRatio, autoScrollEnabled]);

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
      shellView,
      interactionFileRequest,
      interactionProgramRequest,
    }),
    [aboutOverlayOpen, actionLogsOverlayOpen, autoScrollEnabled, chatOpen, contextOpen, contextTab, currentProjectId, error, interactionFileRequest, interactionProgramRequest, isHydrated, isLoading, memoryOverlayOpen, resourceSubTab, sessionsOverlayOpen, settingsOverlayOpen, shellView, sidebarOpen, sidebarTab, sidebarWidth, splitRatio, storeOverlayOpen, viewsOverlayOpen],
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
      setResourceSubTab: (action) => {
        hydrationResourceSubTabChangedRef.current = true;
        setResourceSubTab(action);
      },
      setSidebarWidth,
      setAutoScrollEnabled,
      setAboutOverlayOpen,
      setSettingsOverlayOpen,
      setStoreOverlayOpen,
      setMemoryOverlayOpen,
      setSessionsOverlayOpen,
      setViewsOverlayOpen,
      setActionLogsOverlayOpen,
      setShellView,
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
