"use client";

import {
  createContext,
  useContext,
  useMemo,
  useRef,
  type ReactNode,
} from "react";

type FileKind =
  | "image"
  | "video"
  | "design"
  | "document"
  | "code"
  | "audio"
  | "archive"
  | "spreadsheet"
  | "presentation"
  | "unknown";

export const TOOLS_STATE_CHANGE_EVENT = "julia:tools-state-change";
export const TOOLS_STATE_STORAGE_KEY = "julia-tools-enabled-map-v1";
export const QUERY_ATTACH_TOKEN_EVENT = "julia:query-attach-token";
export const SETTINGS_CHANGED_EVENT = "julia:settings-changed";
export const RUNTIME_FILES_CHANGED_EVENT = "julia:runtime-files-changed";
export const DRAWINGS_CHANGED_EVENT = "julia:drawings-changed";
export const WORK_ITEMS_CHANGED_EVENT = "julia:work-items-changed";
export const PROJECTS_CHANGED_EVENT = "julia:workspace-projects-changed";
export const RIC_OPEN_FILE_EVENT = "ric:open-file";
export const RIC_RUN_PROGRAM_EVENT = "ric:run-program";
export const RUNS_CHANGED_EVENT = "julia:runs-changed";

export interface ViewportFilePayload {
  id?: string;
  name?: string;
  kind?: FileKind;
  blob?: Blob;
  previewUrl?: string;
}

export interface SettingsChangedDetail {
  settings?: Record<string, unknown>;
}

export interface RuntimeFilesChangedDetail {
  projectId?: string | null;
}

export interface WorkItemsChangedDetail {
  projectId?: string | null;
}

export interface RicOpenFileDetail {
  path?: string;
  file_id?: string;
  block_id?: string;
}

export interface RicRunProgramDetail {
  program_id?: string;
  path?: string;
  file_id?: string;
  block_id?: string;
}

type SubmitHandler = (value: string) => void;
type AttachHandler = () => void;
export type DrawTarget = "query" | "files";
type DrawHandler = (target?: DrawTarget) => void;
type VaguenessFileHandler = (payload: ViewportFilePayload) => void;

interface WorkspaceContextValue {
  submitQuery: (value: string) => void;
  registerSubmitHandler: (handler: SubmitHandler) => () => void;
  requestAttachOpen: () => void;
  registerAttachHandler: (handler: AttachHandler) => () => void;
}

interface AgentContextValue {
  requestDrawOpen: (target?: DrawTarget) => void;
  registerDrawHandler: (handler: DrawHandler) => () => void;
}

interface ViewportContextValue {
  addVaguenessFile: (payload: ViewportFilePayload) => void;
  registerVaguenessFileHandler: (handler: VaguenessFileHandler) => () => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);
export const AgentContext = createContext<AgentContextValue | null>(null);
export const ViewportContext = createContext<ViewportContextValue | null>(null);

function registerHandler<T>(handlers: Set<T>, handler: T): () => void {
  handlers.add(handler);
  return () => {
    handlers.delete(handler);
  };
}

export function WorkspaceEventsProvider({ children }: { children: ReactNode }) {
  const submitHandlersRef = useRef<Set<SubmitHandler>>(new Set());
  const attachHandlersRef = useRef<Set<AttachHandler>>(new Set());
  const drawHandlersRef = useRef<Set<DrawHandler>>(new Set());
  const vaguenessHandlersRef = useRef<Set<VaguenessFileHandler>>(new Set());
  const pendingVaguenessPayloadsRef = useRef<ViewportFilePayload[]>([]);

  const workspaceValue = useMemo<WorkspaceContextValue>(
    () => ({
      submitQuery: (value: string) => {
        const token = value.trim();
        if (!token) return;
        for (const handler of submitHandlersRef.current) {
          handler(token);
        }
      },
      registerSubmitHandler: (handler: SubmitHandler) =>
        registerHandler(submitHandlersRef.current, handler),
      requestAttachOpen: () => {
        for (const handler of attachHandlersRef.current) {
          handler();
        }
      },
      registerAttachHandler: (handler: AttachHandler) =>
        registerHandler(attachHandlersRef.current, handler),
    }),
    [],
  );

  const agentValue = useMemo<AgentContextValue>(
    () => ({
      requestDrawOpen: (target) => {
        for (const handler of drawHandlersRef.current) {
          handler(target);
        }
      },
      registerDrawHandler: (handler: DrawHandler) =>
        registerHandler(drawHandlersRef.current, handler),
    }),
    [],
  );

  const viewportValue = useMemo<ViewportContextValue>(
    () => ({
      addVaguenessFile: (payload: ViewportFilePayload) => {
        if (vaguenessHandlersRef.current.size === 0) {
          pendingVaguenessPayloadsRef.current = [...pendingVaguenessPayloadsRef.current.slice(-49), payload];
          return;
        }
        for (const handler of vaguenessHandlersRef.current) {
          handler(payload);
        }
      },
      registerVaguenessFileHandler: (handler: VaguenessFileHandler) => {
        const unregister = registerHandler(vaguenessHandlersRef.current, handler);
        if (pendingVaguenessPayloadsRef.current.length > 0) {
          const pending = pendingVaguenessPayloadsRef.current;
          pendingVaguenessPayloadsRef.current = [];
          for (const payload of pending) {
            handler(payload);
          }
        }
        return unregister;
      },
    }),
    [],
  );

  return (
    <WorkspaceContext.Provider value={workspaceValue}>
      <AgentContext.Provider value={agentValue}>
        <ViewportContext.Provider value={viewportValue}>{children}</ViewportContext.Provider>
      </AgentContext.Provider>
    </WorkspaceContext.Provider>
  );
}

function useRequiredContext<T>(value: T | null, label: string): T {
  if (!value) {
    throw new Error(`${label} must be used inside WorkspaceEventsProvider.`);
  }
  return value;
}

export function useWorkspaceContext() {
  return useRequiredContext(useContext(WorkspaceContext), "WorkspaceContext");
}

export function useAgentContext() {
  return useRequiredContext(useContext(AgentContext), "AgentContext");
}

export function useViewportContext() {
  return useRequiredContext(useContext(ViewportContext), "ViewportContext");
}
