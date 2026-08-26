import { getRuntimeScopedStorageKey } from "./forgeRuntimeMode";

const STORAGE_KEY_BASE = "julia.project-session-bindings.v1";
export const PROJECT_SESSION_BINDINGS_EVENT = "julia:project-session-bindings-changed";

function storageKey(): string {
  // Dev and Publish are different users/DBs — never share bindings.
  return getRuntimeScopedStorageKey(STORAGE_KEY_BASE);
}

interface ProjectSessionBindingsState {
  projectSessions: Record<string, string[]>;
  sessionProjects: Record<string, string>;
  lastSessionByProject: Record<string, string>;
}

function createEmptyState(): ProjectSessionBindingsState {
  return {
    projectSessions: {},
    sessionProjects: {},
    lastSessionByProject: {},
  };
}

function normalizeToken(value: string | null | undefined): string {
  return String(value ?? "").trim();
}

function normalizeState(value: unknown): ProjectSessionBindingsState {
  if (!value || typeof value !== "object") {
    return createEmptyState();
  }

  const record = value as Partial<ProjectSessionBindingsState>;
  const projectSessions = Object.fromEntries(
    Object.entries(record.projectSessions ?? {}).map(([projectId, sessionIds]) => [
      normalizeToken(projectId),
      Array.isArray(sessionIds)
        ? Array.from(new Set(sessionIds.map((sessionId) => normalizeToken(String(sessionId))).filter(Boolean)))
        : [],
    ]).filter(([projectId, sessionIds]) => projectId && sessionIds.length > 0),
  );

  const sessionProjects = Object.fromEntries(
    Object.entries(record.sessionProjects ?? {}).map(([sessionId, projectId]) => [
      normalizeToken(sessionId),
      normalizeToken(String(projectId ?? "")),
    ]).filter(([sessionId, projectId]) => sessionId && projectId),
  );

  const lastSessionByProject = Object.fromEntries(
    Object.entries(record.lastSessionByProject ?? {}).map(([projectId, sessionId]) => [
      normalizeToken(projectId),
      normalizeToken(String(sessionId ?? "")),
    ]).filter(([projectId, sessionId]) => projectId && sessionId),
  );

  return {
    projectSessions,
    sessionProjects,
    lastSessionByProject,
  };
}

function notifyBindingsChanged() {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent(PROJECT_SESSION_BINDINGS_EVENT));
}

function serializeState(state: ProjectSessionBindingsState): string {
  return JSON.stringify(normalizeState(state));
}

export function readProjectSessionBindings(): ProjectSessionBindingsState {
  if (typeof window === "undefined") {
    return createEmptyState();
  }

  try {
    const key = storageKey();
    let raw = window.localStorage.getItem(key);
    // One-time legacy migrate into Dev only (never into Publish blank slate).
    if (!raw && key.endsWith(":dev")) {
      raw = window.localStorage.getItem(STORAGE_KEY_BASE);
      if (raw) {
        window.localStorage.setItem(key, raw);
      }
    }
    if (!raw) {
      return createEmptyState();
    }
    return normalizeState(JSON.parse(raw));
  } catch {
    return createEmptyState();
  }
}

function writeProjectSessionBindings(state: ProjectSessionBindingsState) {
  if (typeof window === "undefined") {
    return;
  }

  const key = storageKey();
  const nextRaw = serializeState(state);
  const currentRaw = window.localStorage.getItem(key);
  if (currentRaw) {
    try {
      if (nextRaw === serializeState(JSON.parse(currentRaw))) {
        return;
      }
    } catch {
      if (nextRaw === currentRaw) {
        return;
      }
    }
  }

  window.localStorage.setItem(key, nextRaw);
  notifyBindingsChanged();
}

export function bindSessionToProject(projectId: string, sessionId: string) {
  const normalizedProjectId = normalizeToken(projectId);
  const normalizedSessionId = normalizeToken(sessionId);
  if (!normalizedProjectId || !normalizedSessionId) {
    return;
  }

  const state = readProjectSessionBindings();
  const previousProjectId = state.sessionProjects[normalizedSessionId];
  if (previousProjectId && state.projectSessions[previousProjectId]) {
    state.projectSessions[previousProjectId] = state.projectSessions[previousProjectId].filter(
      (candidate) => candidate !== normalizedSessionId,
    );
    if (state.projectSessions[previousProjectId].length === 0) {
      delete state.projectSessions[previousProjectId];
    }
  }

  const projectSessions = new Set(state.projectSessions[normalizedProjectId] ?? []);
  projectSessions.add(normalizedSessionId);
  state.projectSessions[normalizedProjectId] = Array.from(projectSessions);
  state.sessionProjects[normalizedSessionId] = normalizedProjectId;
  state.lastSessionByProject[normalizedProjectId] = normalizedSessionId;
  writeProjectSessionBindings(state);
}

export function unbindSession(sessionId: string) {
  const normalizedSessionId = normalizeToken(sessionId);
  if (!normalizedSessionId) {
    return;
  }

  const state = readProjectSessionBindings();
  const projectId = state.sessionProjects[normalizedSessionId];
  if (!projectId) {
    return;
  }

  delete state.sessionProjects[normalizedSessionId];
  state.projectSessions[projectId] = (state.projectSessions[projectId] ?? []).filter(
    (candidate) => candidate !== normalizedSessionId,
  );
  if (state.projectSessions[projectId].length === 0) {
    delete state.projectSessions[projectId];
  }
  if (state.lastSessionByProject[projectId] === normalizedSessionId) {
    const nextLast = state.projectSessions[projectId]?.[0];
    if (nextLast) {
      state.lastSessionByProject[projectId] = nextLast;
    } else {
      delete state.lastSessionByProject[projectId];
    }
  }

  writeProjectSessionBindings(state);
}

export function getProjectForSession(sessionId: string): string | null {
  const normalizedSessionId = normalizeToken(sessionId);
  if (!normalizedSessionId) {
    return null;
  }
  const state = readProjectSessionBindings();
  return state.sessionProjects[normalizedSessionId] ?? null;
}

export function getSessionIdsForProject(projectId: string): string[] {
  const normalizedProjectId = normalizeToken(projectId);
  if (!normalizedProjectId) {
    return [];
  }
  const state = readProjectSessionBindings();
  return state.projectSessions[normalizedProjectId] ?? [];
}

export function getLastSessionForProject(projectId: string): string | null {
  const normalizedProjectId = normalizeToken(projectId);
  if (!normalizedProjectId) {
    return null;
  }
  const state = readProjectSessionBindings();
  return state.lastSessionByProject[normalizedProjectId] ?? null;
}

export function setLastSessionForProject(projectId: string, sessionId: string) {
  const normalizedProjectId = normalizeToken(projectId);
  const normalizedSessionId = normalizeToken(sessionId);
  if (!normalizedProjectId || !normalizedSessionId) {
    return;
  }

  const state = readProjectSessionBindings();
  state.lastSessionByProject[normalizedProjectId] = normalizedSessionId;
  if (!state.sessionProjects[normalizedSessionId]) {
    state.sessionProjects[normalizedSessionId] = normalizedProjectId;
  }
  const projectSessions = new Set(state.projectSessions[normalizedProjectId] ?? []);
  projectSessions.add(normalizedSessionId);
  state.projectSessions[normalizedProjectId] = Array.from(projectSessions);
  writeProjectSessionBindings(state);
}

export function removeProjectSessionBindings(projectId: string) {
  const normalizedProjectId = normalizeToken(projectId);
  if (!normalizedProjectId) {
    return;
  }

  const state = readProjectSessionBindings();
  let changed = false;

  const boundSessionIds = new Set(state.projectSessions[normalizedProjectId] ?? []);
  if (normalizedProjectId in state.projectSessions) {
    delete state.projectSessions[normalizedProjectId];
    changed = true;
  }

  if (normalizedProjectId in state.lastSessionByProject) {
    delete state.lastSessionByProject[normalizedProjectId];
    changed = true;
  }

  for (const [sessionId, mappedProjectId] of Object.entries(state.sessionProjects)) {
    if (mappedProjectId !== normalizedProjectId && !boundSessionIds.has(sessionId)) {
      continue;
    }
    delete state.sessionProjects[sessionId];
    changed = true;
  }

  if (!changed) {
    return;
  }

  writeProjectSessionBindings(state);
}
