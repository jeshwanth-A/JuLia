/**
 * Composer IRB mode:
 * - simple = zero IRB (plain chat; no decision forms; no approval forms).
 *   Tool gates live in Options → Permissions (allow / ask / deny).
 * - irb = IRB on (decision forms + Decision Policy; may show approvals)
 */

export type ResponseSurfaceMode = "simple" | "irb";

export const RESPONSE_SURFACE_MODE_STORAGE_KEY = "julia-response-surface-mode";
export const RESPONSE_SURFACE_MODE_CHANGED_EVENT = "julia:response-surface-mode-changed";

function isBrowser(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  try {
    return typeof window.localStorage !== "undefined";
  } catch {
    return false;
  }
}

export function normalizeResponseSurfaceMode(value: unknown): ResponseSurfaceMode {
  const token = String(value ?? "").trim().toLowerCase();
  if (token === "irb" || token === "full" || token === "advanced") {
    return "irb";
  }
  return "simple";
}

/** Default Simple — IRB is opt-in. */
export function getResponseSurfaceMode(): ResponseSurfaceMode {
  if (!isBrowser()) {
    return "simple";
  }
  try {
    return normalizeResponseSurfaceMode(window.localStorage.getItem(RESPONSE_SURFACE_MODE_STORAGE_KEY));
  } catch {
    return "simple";
  }
}

export function setResponseSurfaceMode(mode: ResponseSurfaceMode): ResponseSurfaceMode {
  const next = normalizeResponseSurfaceMode(mode);
  if (!isBrowser()) {
    return next;
  }
  let persisted = false;
  try {
    window.localStorage.setItem(RESPONSE_SURFACE_MODE_STORAGE_KEY, next);
    persisted = true;
  } catch {
    // ignore
  }
  window.dispatchEvent(
    new CustomEvent(RESPONSE_SURFACE_MODE_CHANGED_EVENT, {
      detail: { mode: next, persisted },
    }),
  );
  return next;
}

export function isIrbSurfaceEnabled(): boolean {
  return getResponseSurfaceMode() === "irb";
}
