"use client";

export type QueryKeyboardShortcutAction = "cycleThinking" | "cycleFavoriteModels";

export interface QueryKeyboardShortcuts {
  cycleThinking: string;
  cycleFavoriteModels: string;
}

export const QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY = "julia.workspace.queryKeyboardShortcuts.v1";

// Ctrl+E ("effort"): the old default Ctrl+T never reached the page in a browser tab, because Chrome keeps it
// for "new tab" (see BROWSER_RESERVED_SHORTCUTS).
export const DEFAULT_QUERY_KEYBOARD_SHORTCUTS: QueryKeyboardShortcuts = {
  cycleThinking: "Ctrl+E",
  cycleFavoriteModels: "Ctrl+M",
};

/** Chords a browser tab never receives: Chrome handles them before the page (new/close/reopen tab or window). */
export const BROWSER_RESERVED_SHORTCUTS = new Set([
  "Ctrl+N",
  "Ctrl+T",
  "Ctrl+W",
  "Ctrl+Tab",
  "Ctrl+Shift+N",
  "Ctrl+Shift+Q",
  "Ctrl+Shift+T",
  "Ctrl+Shift+W",
  "Ctrl+Shift+Tab",
]);

function runsInsideElectron(): boolean {
  return typeof navigator !== "undefined" && /electron/i.test(navigator.userAgent || "");
}

/** True when the page would never see this chord (a browser tab; the Electron shell gets every key). */
export function isBrowserReservedShortcut(shortcut: string): boolean {
  if (runsInsideElectron()) return false;
  return BROWSER_RESERVED_SHORTCUTS.has(normalizeKeyboardShortcut(shortcut));
}

type KeyboardShortcutEvent = Pick<KeyboardEvent, "altKey" | "ctrlKey" | "key" | "metaKey" | "shiftKey">;

const MODIFIER_LABELS = ["Ctrl", "Shift", "Alt", "Meta"] as const;

function normalizeKeyName(key: string): string {
  if (key === " ") return "Space";
  const value = key.trim();
  if (!value) return "";
  const lower = value.toLowerCase();
  if (lower === " ") return "Space";
  if (lower === "esc") return "Escape";
  if (lower === "del") return "Delete";
  if (lower === "cmd" || lower === "command" || lower === "win" || lower === "windows") return "Meta";
  if (lower.length === 1) return lower.toUpperCase();
  if (/^f\d{1,2}$/i.test(value)) return value.toUpperCase();
  if (lower.startsWith("arrow")) {
    return `Arrow${lower.slice("arrow".length, "arrow".length + 1).toUpperCase()}${lower.slice("arrow".length + 1)}`;
  }
  return `${lower.slice(0, 1).toUpperCase()}${lower.slice(1)}`;
}

export function shortcutFromKeyboardEvent(event: KeyboardShortcutEvent): string | null {
  const key = normalizeKeyName(event.key);
  if (!key || MODIFIER_LABELS.includes(key as (typeof MODIFIER_LABELS)[number])) return null;
  const parts: string[] = [];
  if (event.ctrlKey) parts.push("Ctrl");
  if (event.shiftKey) parts.push("Shift");
  if (event.altKey) parts.push("Alt");
  if (event.metaKey) parts.push("Meta");
  parts.push(key);
  return parts.join("+");
}

export function normalizeKeyboardShortcut(value: string): string {
  const rawParts = value
    .split("+")
    .map((part) => part.trim())
    .filter(Boolean);
  if (rawParts.length === 0) return "";

  const modifiers = new Set<string>();
  let key = "";
  for (const part of rawParts) {
    const lower = part.toLowerCase();
    if (lower === "ctrl" || lower === "control") {
      modifiers.add("Ctrl");
    } else if (lower === "shift") {
      modifiers.add("Shift");
    } else if (lower === "alt" || lower === "option") {
      modifiers.add("Alt");
    } else if (lower === "meta" || lower === "cmd" || lower === "command" || lower === "win") {
      modifiers.add("Meta");
    } else {
      key = normalizeKeyName(part);
    }
  }

  if (!key || MODIFIER_LABELS.includes(key as (typeof MODIFIER_LABELS)[number])) return "";
  return [...MODIFIER_LABELS.filter((modifier) => modifiers.has(modifier)), key].join("+");
}

export function keyboardEventMatchesShortcut(event: KeyboardShortcutEvent, shortcut: string): boolean {
  const normalized = normalizeKeyboardShortcut(shortcut);
  if (!normalized) return false;
  return shortcutFromKeyboardEvent(event) === normalized;
}

export function loadQueryKeyboardShortcuts(): QueryKeyboardShortcuts {
  if (typeof window === "undefined") return DEFAULT_QUERY_KEYBOARD_SHORTCUTS;
  try {
    const raw = window.localStorage.getItem(QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY);
    if (!raw) return DEFAULT_QUERY_KEYBOARD_SHORTCUTS;
    const parsed = JSON.parse(raw) as Partial<QueryKeyboardShortcuts>;
    const usable = (value: unknown, fallback: string) => {
      const normalized = normalizeKeyboardShortcut(String(value ?? ""));
      return normalized && !isBrowserReservedShortcut(normalized) ? normalized : fallback;
    };
    return {
      cycleThinking: usable(parsed.cycleThinking, DEFAULT_QUERY_KEYBOARD_SHORTCUTS.cycleThinking),
      cycleFavoriteModels: usable(parsed.cycleFavoriteModels, DEFAULT_QUERY_KEYBOARD_SHORTCUTS.cycleFavoriteModels),
    };
  } catch {
    return DEFAULT_QUERY_KEYBOARD_SHORTCUTS;
  }
}

export function saveQueryKeyboardShortcuts(shortcuts: QueryKeyboardShortcuts): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY, JSON.stringify(shortcuts));
}
