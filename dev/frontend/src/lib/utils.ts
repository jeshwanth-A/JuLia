export function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return fallback;
}

export function buildPathPatch(path: string, value: unknown): Record<string, unknown> {
  const parts = path.split(".").filter(Boolean);
  if (!parts.length) {
    return {};
  }

  const root: Record<string, unknown> = {};
  let cursor: Record<string, unknown> = root;
  for (let index = 0; index < parts.length; index += 1) {
    const segment = parts[index];
    if (index === parts.length - 1) {
      cursor[segment] = value;
      break;
    }
    const next: Record<string, unknown> = {};
    cursor[segment] = next;
    cursor = next;
  }
  return root;
}

export function loadCachedSettings<T extends Record<string, unknown>>(key: string): T | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return null;
    }
    return parsed as T;
  } catch {
    return null;
  }
}

