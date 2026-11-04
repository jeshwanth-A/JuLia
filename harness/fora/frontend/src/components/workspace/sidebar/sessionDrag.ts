export const SESSION_DRAG_MIME = "application/x-fora-session";
export const SESSION_ORDER_STORAGE_KEY = "julia.sidebar.sessionOrder.v1";

export interface SessionDragPayload {
  sessionId: string;
  title?: string;
}

export function encodeSessionDrag(payload: SessionDragPayload): string {
  return JSON.stringify(payload);
}

export function decodeSessionDrag(raw: string): SessionDragPayload | null {
  const token = String(raw ?? "").trim();
  if (!token) {
    return null;
  }
  try {
    const parsed = JSON.parse(token) as Partial<SessionDragPayload> | null;
    if (typeof parsed !== "object" || parsed === null) {
      return null;
    }
    const sessionId = String(parsed.sessionId ?? "").trim();
    if (!sessionId) {
      return null;
    }
    const title = String(parsed.title ?? "").trim();
    return { sessionId, title: title || undefined };
  } catch {
    const sessionId = token.includes("{") ? "" : token;
    return sessionId ? { sessionId } : null;
  }
}

export function writeSessionDrag(dataTransfer: DataTransfer, payload: SessionDragPayload) {
  const encoded = encodeSessionDrag(payload);
  dataTransfer.setData(SESSION_DRAG_MIME, encoded);
  dataTransfer.setData("text/plain", encoded);
  dataTransfer.effectAllowed = "move";
}

export function hasSessionDrag(dataTransfer: DataTransfer | null): boolean {
  if (!dataTransfer) {
    return false;
  }
  const types = Array.from(dataTransfer.types ?? []);
  return types.includes(SESSION_DRAG_MIME) || types.includes("text/plain");
}

export function readSessionDrag(dataTransfer: DataTransfer | null): SessionDragPayload | null {
  if (!dataTransfer) {
    return null;
  }
  const preferred = dataTransfer.getData(SESSION_DRAG_MIME);
  if (preferred) {
    return decodeSessionDrag(preferred);
  }
  if (Array.from(dataTransfer.types ?? []).includes(SESSION_DRAG_MIME)) {
    return decodeSessionDrag(dataTransfer.getData("text/plain"));
  }
  return decodeSessionDrag(dataTransfer.getData("text/plain"));
}

function readOrderStore(): Record<string, string[]> {
  if (typeof window === "undefined") {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(SESSION_ORDER_STORAGE_KEY);
    if (!raw) {
      return {};
    }
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    return Object.fromEntries(
      Object.entries(parsed).map(([projectId, ids]) => [
        projectId,
        Array.isArray(ids) ? ids.filter((item): item is string => typeof item === "string" && item.trim() !== "") : [],
      ]),
    );
  } catch {
    return {};
  }
}

export function readSessionOrder(projectId: string): string[] {
  const token = String(projectId ?? "").trim();
  if (!token) {
    return [];
  }
  const store = readOrderStore();
  return Object.prototype.hasOwnProperty.call(store, token) ? store[token] : [];
}

export function writeSessionOrder(projectId: string, ids: string[]) {
  const token = String(projectId ?? "").trim();
  if (typeof window === "undefined" || !token) {
    return;
  }
  const store = readOrderStore();
  store[token] = Array.from(new Set(ids.filter(Boolean)));
  try {
    window.localStorage.setItem(SESSION_ORDER_STORAGE_KEY, JSON.stringify(store));
  } catch {
    return;
  }
}

export function commitSessionOrder(projectId: string, visibleIds: string[]) {
  const previous = readSessionOrder(projectId);
  const seen = new Set(visibleIds);
  writeSessionOrder(projectId, [...visibleIds, ...previous.filter((id) => !seen.has(id))]);
}

export function placeSessionInOrder(
  order: string[],
  sessionId: string,
  targetId: string | null,
  placement: "before" | "after" | "end",
): string[] {
  if (targetId !== null && targetId === sessionId) {
    return [...order];
  }
  const next = order.filter((id) => id !== sessionId);
  if (!targetId || placement === "end") {
    next.push(sessionId);
    return next;
  }
  const index = next.indexOf(targetId);
  if (index < 0) {
    next.push(sessionId);
    return next;
  }
  next.splice(placement === "after" ? index + 1 : index, 0, sessionId);
  return next;
}

export function dropPlacementFromPoint(clientY: number, element: HTMLElement): "before" | "after" {
  const rect = element.getBoundingClientRect();
  return clientY < rect.top + rect.height / 2 ? "before" : "after";
}
