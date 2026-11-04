"use client";

export const QUERY_DEFAULT_MODEL_STORAGE_KEY = "forge.workspace.defaultModelToken";
export const QUERY_DEFAULT_THINKING_STORAGE_KEY = "forge.workspace.defaultThinkingLevel";
export const QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY = "fora.workspace.modelThinkingDefaults";
export const QUERY_FAVORITE_MODELS_STORAGE_KEY = "fora.workspace.favoriteModels";
export const QUERY_LAST_USED_MODEL_STORAGE_KEY = "fora.workspace.lastUsedModelToken";
export const QUERY_LAST_USED_THINKING_STORAGE_KEY = "fora.workspace.lastUsedThinkingLevel";
export const FORA_MICBUTTON_SETTINGS_STORAGE_KEY = "fora.workspace.micbuttonSettings";

export interface MicButtonSettings {
  targetMode: "fixed_session" | "current_session";
  fixedProjectTitle?: string;
  fixedSessionTitle: string;
  voiceModel: string;
  voiceThinking: string;
  autoSend: boolean;
  voiceReply: boolean;
  captureMode: "direct_audio" | "stt";
}

export const DEFAULT_MICBUTTON_SETTINGS: MicButtonSettings = {
  targetMode: "fixed_session",
  fixedProjectTitle: "Dev",
  fixedSessionTitle: "Voice Assistant",
  voiceModel: "cp/gemini-3.7-flash-high",
  voiceThinking: "high",
  autoSend: true,
  voiceReply: true,
  captureMode: "direct_audio",
};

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

function readJsonStorage(key: string): unknown {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) {
      return null;
    }
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function writeJsonStorage(key: string, value: unknown): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage failures; the in-memory selection still updates.
  }
}

export function readModelThinkingDefaults(): Record<string, string> {
  const parsed = readJsonStorage(QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return {};
  }
  const next: Record<string, string> = {};
  for (const [model, thinking] of Object.entries(parsed as Record<string, unknown>)) {
    const token = model.trim();
    const level = normalizeStoredValue(thinking);
    if (token && level) {
      next[token] = level;
    }
  }
  return next;
}

export function writeQueryDefaultThinkingForModel(model: string, thinking: string): Record<string, string> {
  const token = model.trim();
  const level = thinking.trim();
  const current = readModelThinkingDefaults();
  if (!token || !level) {
    return current;
  }
  const next = { ...current, [token]: level };
  writeJsonStorage(QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY, next);
  writeQueryDefaultThinking(level);
  return next;
}

export function thinkingDefaultForModel(
  model: string,
  map: Record<string, string> = readModelThinkingDefaults(),
  globalFallback: string | null | undefined = readQueryDefaultThinking(),
): string | null {
  const token = normalizeStoredValue(model);
  if (!token) {
    return null;
  }
  const perModel = normalizeStoredValue(map[token]);
  if (perModel) {
    return perModel;
  }
  if (Object.keys(map).length === 0) {
    return normalizeStoredValue(globalFallback);
  }
  return null;
}

export function readQueryDefaultThinkingForModel(model: string): string | null {
  return thinkingDefaultForModel(model);
}

export function readFavoriteModels(): string[] {
  const parsed = readJsonStorage(QUERY_FAVORITE_MODELS_STORAGE_KEY);
  if (!Array.isArray(parsed)) {
    return [];
  }
  const seen = new Set<string>();
  const next: string[] = [];
  for (const item of parsed) {
    const token = String(item ?? "").trim();
    if (!token || seen.has(token)) {
      continue;
    }
    seen.add(token);
    next.push(token);
  }
  return next;
}

export function writeFavoriteModels(models: string[]): string[] {
  const seen = new Set<string>();
  const sanitized: string[] = [];
  for (const item of models) {
    const token = String(item ?? "").trim();
    if (!token || seen.has(token)) {
      continue;
    }
    seen.add(token);
    sanitized.push(token);
  }
  writeJsonStorage(QUERY_FAVORITE_MODELS_STORAGE_KEY, sanitized);
  return sanitized;
}

export function toggleFavoriteModel(model: string, current: string[] = readFavoriteModels()): string[] {
  const token = model.trim();
  if (!token) {
    return writeFavoriteModels(current);
  }
  const next = current.includes(token)
    ? current.filter((item) => item !== token)
    : [...current, token];
  return writeFavoriteModels(next);
}

export function orderModelsWithFavorites(models: string[], favorites: string[]): string[] {
  const available = models.map((item) => item.trim()).filter(Boolean);
  const availableSet = new Set(available);
  const favoriteOrder = favorites.map((item) => item.trim()).filter((item) => availableSet.has(item));
  const favoriteSet = new Set(favoriteOrder);
  return [...favoriteOrder, ...available.filter((item) => !favoriteSet.has(item))];
}

export function nextFavoriteModel(
  current: string,
  favorites: string[],
  available: string[],
): string | null {
  const availableSet = new Set(available.map((item) => item.trim()).filter(Boolean));
  const cycle = favorites.map((item) => item.trim()).filter((item) => availableSet.has(item));
  if (cycle.length === 0) {
    return null;
  }
  const token = current.trim();
  const currentIndex = cycle.indexOf(token);
  const next = currentIndex >= 0 ? cycle[(currentIndex + 1) % cycle.length] : cycle[0];
  if (!next || next === token) {
    return null;
  }
  return next;
}

export function readQueryLastUsedModel(): string | null {
  return readStorageValue(QUERY_LAST_USED_MODEL_STORAGE_KEY);
}

export function writeQueryLastUsedModel(model: string): void {
  writeStorageValue(QUERY_LAST_USED_MODEL_STORAGE_KEY, model);
}

export function readQueryLastUsedThinking(): string | null {
  return readStorageValue(QUERY_LAST_USED_THINKING_STORAGE_KEY);
}

export function writeQueryLastUsedThinking(thinking: string): void {
  writeStorageValue(QUERY_LAST_USED_THINKING_STORAGE_KEY, thinking);
}

export function sessionModelStorageKey(sessionId: string): string {
  return `fora.session.${sessionId}.model`;
}

export function sessionThinkingStorageKey(sessionId: string): string {
  return `fora.session.${sessionId}.thinking`;
}

export function sessionVoiceReplyStorageKey(sessionId: string): string {
  return `fora.session.${sessionId}.voiceReply`;
}

export function readSessionModel(sessionId?: string | null): string | null {
  if (!sessionId) return null;
  return readStorageValue(sessionModelStorageKey(sessionId));
}

export function writeSessionModel(sessionId: string | null | undefined, model: string): void {
  if (!sessionId) return;
  writeStorageValue(sessionModelStorageKey(sessionId), model);
}

export function readSessionThinking(sessionId?: string | null): string | null {
  if (!sessionId) return null;
  return readStorageValue(sessionThinkingStorageKey(sessionId));
}

export function writeSessionThinking(sessionId: string | null | undefined, thinking: string): void {
  if (!sessionId) return;
  writeStorageValue(sessionThinkingStorageKey(sessionId), thinking);
}

export function readSessionVoiceReply(sessionId?: string | null): boolean | null {
  if (!sessionId) return null;
  const raw = readStorageValue(sessionVoiceReplyStorageKey(sessionId));
  if (raw === "true") return true;
  if (raw === "false") return false;
  return null;
}

export function writeSessionVoiceReply(sessionId: string | null | undefined, voiceReply: boolean): void {
  if (!sessionId) return;
  writeStorageValue(sessionVoiceReplyStorageKey(sessionId), String(voiceReply));
}

export function readMicButtonSettings(): MicButtonSettings {
  if (typeof window === "undefined") return { ...DEFAULT_MICBUTTON_SETTINGS };
  try {
    const raw = window.localStorage.getItem(FORA_MICBUTTON_SETTINGS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_MICBUTTON_SETTINGS };
    const parsed = JSON.parse(raw);
    return {
      targetMode: parsed.targetMode === "current_session" ? "current_session" : "fixed_session",
      fixedProjectTitle: typeof parsed.fixedProjectTitle === "string" ? parsed.fixedProjectTitle : DEFAULT_MICBUTTON_SETTINGS.fixedProjectTitle,
      fixedSessionTitle: typeof parsed.fixedSessionTitle === "string" && parsed.fixedSessionTitle.trim() ? parsed.fixedSessionTitle.trim() : DEFAULT_MICBUTTON_SETTINGS.fixedSessionTitle,
      voiceModel: typeof parsed.voiceModel === "string" && parsed.voiceModel.trim() ? parsed.voiceModel.trim() : DEFAULT_MICBUTTON_SETTINGS.voiceModel,
      voiceThinking: typeof parsed.voiceThinking === "string" && parsed.voiceThinking.trim() ? parsed.voiceThinking.trim() : DEFAULT_MICBUTTON_SETTINGS.voiceThinking,
      autoSend: parsed.autoSend !== false,
      voiceReply: parsed.voiceReply !== false,
      captureMode: parsed.captureMode === "stt" ? "stt" : "direct_audio",
    };
  } catch {
    return { ...DEFAULT_MICBUTTON_SETTINGS };
  }
}

export function writeMicButtonSettings(settings: Partial<MicButtonSettings>): void {
  if (typeof window === "undefined") return;
  try {
    const current = readMicButtonSettings();
    const merged: MicButtonSettings = { ...current, ...settings };
    window.localStorage.setItem(FORA_MICBUTTON_SETTINGS_STORAGE_KEY, JSON.stringify(merged));
  } catch {
    // Ignore localStorage write failures.
  }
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
