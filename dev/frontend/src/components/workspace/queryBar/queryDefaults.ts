"use client";

export const QUERY_DEFAULT_MODEL_STORAGE_KEY = "forge.workspace.defaultModelToken";
export const QUERY_DEFAULT_THINKING_STORAGE_KEY = "forge.workspace.defaultThinkingLevel";

function normalizeStoredValue(value: unknown): string | null {
  const token = String(value ?? "").trim();
  return token || null;
}

function readStorageValue(key: string): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return normalizeStoredValue(window.localStorage.getItem(key));
  } catch {
    return null;
  }
}

function writeStorageValue(key: string, value: string): void {
  if (typeof window === "undefined") {
    return;
  }
  const token = value.trim();
  try {
    if (token) {
      window.localStorage.setItem(key, token);
    } else {
      window.localStorage.removeItem(key);
    }
  } catch {
    // Ignore storage failures; the in-memory selection still updates.
  }
}

export function readQueryDefaultModel(): string | null {
  return readStorageValue(QUERY_DEFAULT_MODEL_STORAGE_KEY);
}

export function writeQueryDefaultModel(model: string): void {
  writeStorageValue(QUERY_DEFAULT_MODEL_STORAGE_KEY, model);
}

export function readQueryDefaultThinking(): string | null {
  return readStorageValue(QUERY_DEFAULT_THINKING_STORAGE_KEY);
}

export function writeQueryDefaultThinking(thinking: string): void {
  writeStorageValue(QUERY_DEFAULT_THINKING_STORAGE_KEY, thinking);
}

export function resolveAvailableDefault(
  options: string[],
  currentValue: string | null | undefined,
  persistedDefault: string | null | undefined,
): string | null {
  const available = options.map((option) => option.trim()).filter(Boolean);
  if (available.length === 0) {
    return null;
  }
  const persisted = normalizeStoredValue(persistedDefault);
  if (persisted && available.includes(persisted)) {
    return persisted;
  }
  const current = normalizeStoredValue(currentValue);
  if (current && available.includes(current)) {
    return current;
  }
  return available[0] ?? null;
}
