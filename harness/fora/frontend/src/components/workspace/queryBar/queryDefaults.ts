"use client";

export const QUERY_DEFAULT_MODEL_STORAGE_KEY = "forge.workspace.defaultModelToken";
export const QUERY_DEFAULT_THINKING_STORAGE_KEY = "forge.workspace.defaultThinkingLevel";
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
