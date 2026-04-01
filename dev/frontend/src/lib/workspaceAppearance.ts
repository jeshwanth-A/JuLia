import type { SettingsPayload } from "@/lib/api";

import { loadCachedSettings } from "@/lib/utils";

export const WORKSPACE_APPEARANCE_CACHE_KEY = "julia-settings-cache-v1";
export const FONT_SIZE_MIN = 12;
export const FONT_SIZE_MAX = 24;

export const WORKSPACE_APPEARANCE_DEFAULTS = {
  theme: "julia",
  fontFamily: "Cascadia Mono",
  fontSize: 15,
  accentColor: "#4e9ec7",
} as const;

export const CORE_THEME_OPTIONS = [
  {
    value: "julia",
    label: "JuLia",
    description: "Electric cyan with indigo lift for the signature workspace look.",
    swatches: ["#4e9ec7", "#4643ef", "#dcecf8"],
  },
  {
    value: "opencode",
    label: "Emerald",
    description: "Emerald and aqua contrast for a sharper engineering feel.",
    swatches: ["#10b981", "#06b6d4", "#d8fbf1"],
  },
  {
    value: "graphite",
    label: "Graphite",
    description: "Slate neutrals with restrained chrome for low-distraction work.",
    swatches: ["#64748b", "#1e293b", "#e2e8f0"],
  },
  {
    value: "forest",
    label: "Forest",
    description: "Moss green and deep teal for a calmer, denser workspace tone.",
    swatches: ["#22c55e", "#0f766e", "#def7e7"],
  },
  {
    value: "sunset",
    label: "Sunset",
    description: "Amber and rose warmth for a more editorial interface mood.",
    swatches: ["#f97316", "#ec4899", "#ffe7d6"],
  },
] as const;

export type CoreThemeId = (typeof CORE_THEME_OPTIONS)[number]["value"];

const CORE_THEME_IDS = new Set<string>(CORE_THEME_OPTIONS.map((option) => option.value));

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getPathValue(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function clampByte(value: number): number {
  return Math.max(0, Math.min(255, Math.round(value)));
}

function shiftHexColor(hex: string, delta: number): string {
  const value = hex.replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(value)) {
    return hex;
  }
  const next = [0, 2, 4]
    .map((offset) => clampByte(parseInt(value.slice(offset, offset + 2), 16) + delta))
    .map((channel) => channel.toString(16).padStart(2, "0"))
    .join("");
  return `#${next}`;
}

function hexToRgba(hex: string, alpha: number): string {
  const value = hex.replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(value)) {
    return `rgba(78, 158, 199, ${alpha})`;
  }
  const red = parseInt(value.slice(0, 2), 16);
  const green = parseInt(value.slice(2, 4), 16);
  const blue = parseInt(value.slice(4, 6), 16);
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}

export function normalizeCoreTheme(value: unknown): CoreThemeId {
  const token = String(value ?? "").trim().toLowerCase();
  return CORE_THEME_IDS.has(token) ? (token as CoreThemeId) : WORKSPACE_APPEARANCE_DEFAULTS.theme;
}

export function normalizeFontFamily(value: unknown): string {
  const token = String(value ?? "").trim();
  return token || WORKSPACE_APPEARANCE_DEFAULTS.fontFamily;
}

export function normalizeFontSize(value: unknown): number {
  const numeric = Math.round(Number(value));
  if (!Number.isFinite(numeric)) {
    return WORKSPACE_APPEARANCE_DEFAULTS.fontSize;
  }
  return Math.min(FONT_SIZE_MAX, Math.max(FONT_SIZE_MIN, numeric));
}

export function normalizeAccentColor(value: unknown): string {
  const token = String(value ?? "").trim();
  return /^#[0-9a-fA-F]{6}$/.test(token)
    ? token.toLowerCase()
    : WORKSPACE_APPEARANCE_DEFAULTS.accentColor;
}

export function extractWorkspaceAppearance(settings: unknown) {
  return {
    coreTheme: normalizeCoreTheme(getPathValue(settings, "core.theme")),
    fontFamily: normalizeFontFamily(getPathValue(settings, "core.font_family")),
    fontSize: normalizeFontSize(getPathValue(settings, "core.font_size")),
    accentColor: normalizeAccentColor(getPathValue(settings, "core.accent_color")),
  };
}

export function applyWorkspaceAppearance(settings: unknown): void {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  const appearance = extractWorkspaceAppearance(settings);
  root.dataset.coreTheme = appearance.coreTheme;
  root.style.setProperty("--workspace-font-family", appearance.fontFamily);
  root.style.setProperty("--workspace-font-size", `${appearance.fontSize}px`);
  root.style.setProperty("--workspace-accent-color", appearance.accentColor);
  root.style.setProperty("--accent", appearance.accentColor);
  root.style.setProperty("--app-accent", appearance.accentColor);
  root.style.setProperty("--primary", shiftHexColor(appearance.accentColor, -18));
  root.style.setProperty("--shadow-glow", `0 0 20px ${hexToRgba(appearance.accentColor, 0.22)}`);
}

export function cacheWorkspaceAppearance(settings: SettingsPayload | Record<string, unknown>): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(WORKSPACE_APPEARANCE_CACHE_KEY, JSON.stringify(settings));
}

export function loadCachedWorkspaceAppearance<T extends Record<string, unknown>>() {
  return loadCachedSettings<T>(WORKSPACE_APPEARANCE_CACHE_KEY);
}
