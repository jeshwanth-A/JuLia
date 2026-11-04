import type { SettingsPayload } from "@/lib/api";

import { loadCachedSettings } from "@/lib/utils";

export const WORKSPACE_APPEARANCE_CACHE_KEY = "julia-settings-cache-v1";
export const FONT_SIZE_MIN = 12;
export const FONT_SIZE_MAX = 24;

export const WORKSPACE_APPEARANCE_DEFAULTS = {
  theme: "julia",
  fontFamily: "Sono",
  fontFamilyContent: "Roboto Mono",
  fontFamilyCode: "Roboto Mono",
  fontSize: 18,
  queryFontSize: 18,
  responseFontSize: 18,
  accentColor: "#4e9ec7",
} as const;

const SYSTEM_FONT_VALUE = "system";

type FontFamilyOption = {
  value: string;
  label: string;
  fontFamily: string;
};

export const FONT_FAMILY_OPTIONS: Array<FontFamilyOption> = [
  {
    value: SYSTEM_FONT_VALUE,
    label: "System default",
    fontFamily:
      "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Helvetica Neue', Arial, sans-serif",
  },
  {
    value: "Sono",
    label: "Sono",
    fontFamily: 'var(--font-sono), Sono, monospace',
  },
  {
    value: "Cerebri Sans",
    label: "Cerebri Sans",
    fontFamily: 'var(--font-cerebri-sans), "Cerebri Sans", "Cerebras Sans", sans-serif',
  },
  {
    value: "Roboto Mono",
    label: "Roboto Mono",
    fontFamily: 'var(--font-roboto-mono), "Roboto Mono", monospace',
  },
  {
    value: "JetBrains Mono",
    label: "JetBrains Mono",
    fontFamily: 'var(--font-jetbrains-mono), "JetBrains Mono", monospace',
  },
  {
    value: "Inter",
    label: "Inter",
    fontFamily: 'var(--font-inter), Inter, sans-serif',
  },
  {
    value: "Roboto",
    label: "Roboto",
    fontFamily: 'var(--font-roboto), Roboto, sans-serif',
  },
  {
    value: "Outfit",
    label: "Outfit",
    fontFamily: 'var(--font-outfit), Outfit, sans-serif',
  },
  {
    value: "Cascadia Mono",
    label: "Cascadia Mono",
    fontFamily: '"Cascadia Mono", "Consolas", "Liberation Mono", "Courier New", monospace',
  },
  {
    value: "Manrope",
    label: "Manrope",
    fontFamily: 'var(--font-manrope), Manrope, sans-serif',
  },
  {
    value: "Poppins",
    label: "Poppins",
    fontFamily: 'var(--font-poppins), Poppins, sans-serif',
  },
  {
    value: "DM Sans",
    label: "DM Sans",
    fontFamily: 'var(--font-dm-sans), "DM Sans", sans-serif',
  },
  {
    value: "Nunito",
    label: "Nunito",
    fontFamily: 'var(--font-nunito), Nunito, sans-serif',
  },
  {
    value: "Plus Jakarta Sans",
    label: "Plus Jakarta Sans",
    fontFamily: 'var(--font-plus-jakarta-sans), "Plus Jakarta Sans", sans-serif',
  },
  {
    value: "Space Grotesk",
    label: "Space Grotesk",
    fontFamily: 'var(--font-space-grotesk), "Space Grotesk", sans-serif',
  },
  {
    value: "IBM Plex Mono",
    label: "IBM Plex Mono",
    fontFamily: 'var(--font-ibm-plex-mono), "IBM Plex Mono", monospace',
  },
  {
    value: "Fira Code",
    label: "Fira Code",
    fontFamily: 'var(--font-fira-code), "Fira Code", monospace',
  },
  {
    value: "Source Code Pro",
    label: "Source Code Pro",
    fontFamily: 'var(--font-source-code-pro), "Source Code Pro", monospace',
  },
] as const;

export const CORE_THEME_OPTIONS = [
  {
    value: "julia",
    label: "Dev",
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

const FONT_FAMILY_BY_VALUE = new Map(
  FONT_FAMILY_OPTIONS.map((option) => [option.value.toLowerCase(), option.value]),
);

const FONT_STACK_BY_VALUE = new Map(
  FONT_FAMILY_OPTIONS.map((option) => [option.value.toLowerCase(), option.fontFamily]),
);

const FONT_FAMILY_ALIASES = new Map<string, string>([
  ["", WORKSPACE_APPEARANCE_DEFAULTS.fontFamily],
  [SYSTEM_FONT_VALUE, SYSTEM_FONT_VALUE],
  ["system default", SYSTEM_FONT_VALUE],
  ["default", SYSTEM_FONT_VALUE],
  ["cerebri sans book", "Cerebri Sans"],
  ["cerebrisans-book", "Cerebri Sans"],
  ["cerebrisans", "Cerebri Sans"],
  ["cerebras sans", "Cerebri Sans"],
  ["cerebras", "Cerebri Sans"],
  ["cerebri", "Cerebri Sans"],
  ["cerebri sans", "Cerebri Sans"],
  ["roboto mono", "Roboto Mono"],
  ["robotomono", "Roboto Mono"],
  ["roboto-mono", "Roboto Mono"],
  ["jetbrains mono", "JetBrains Mono"],
  ["jetbrainsmono", "JetBrains Mono"],
  ["jetbrains-mono", "JetBrains Mono"],
]);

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

export function normalizeFontFamily(
  value: unknown,
  fallback: string = WORKSPACE_APPEARANCE_DEFAULTS.fontFamily,
): string {
  const token = String(value ?? "").trim();
  const baseToken = token.split(",")[0]?.trim() ?? "";
  const cleanedToken = baseToken.replace(/^"(.*)"$/, "$1").trim();

  if (!cleanedToken) {
    return fallback;
  }

  const alias = FONT_FAMILY_ALIASES.get(cleanedToken.toLowerCase());
  if (alias) {
    return alias;
  }

  return FONT_FAMILY_BY_VALUE.get(cleanedToken.toLowerCase()) || fallback;
}

function resolveFontFamily(
  value: unknown,
  fallback: string = WORKSPACE_APPEARANCE_DEFAULTS.fontFamily,
): string {
  const normalized = normalizeFontFamily(value, fallback);
  return FONT_STACK_BY_VALUE.get(normalized.toLowerCase()) || normalized;
}

export function normalizeFontSize(value: unknown, fallback: number = WORKSPACE_APPEARANCE_DEFAULTS.fontSize): number {
  const numeric = Math.round(Number(value));
  if (!Number.isFinite(numeric)) {
    return fallback;
  }
  return Math.min(FONT_SIZE_MAX, Math.max(FONT_SIZE_MIN, numeric));
}

function readFontSize(settings: unknown, path: string, fallback: number): number {
  const raw = getPathValue(settings, path);
  if (raw === undefined || raw === null || String(raw).trim() === "") {
    return fallback;
  }
  return normalizeFontSize(raw, fallback);
}

export function normalizeAccentColor(value: unknown): string {
  const token = String(value ?? "").trim();
  return /^#[0-9a-fA-F]{6}$/.test(token)
    ? token.toLowerCase()
    : WORKSPACE_APPEARANCE_DEFAULTS.accentColor;
}

export function extractWorkspaceAppearance(settings: unknown) {
  const fontSize = readFontSize(settings, "core.font_size", WORKSPACE_APPEARANCE_DEFAULTS.fontSize);
  return {
    coreTheme: normalizeCoreTheme(getPathValue(settings, "core.theme")),
    fontFamily: normalizeFontFamily(
      getPathValue(settings, "core.font_family"),
      WORKSPACE_APPEARANCE_DEFAULTS.fontFamily,
    ),
    fontFamilyContent: normalizeFontFamily(
      getPathValue(settings, "core.font_family_content"),
      WORKSPACE_APPEARANCE_DEFAULTS.fontFamilyContent,
    ),
    fontFamilyCode: normalizeFontFamily(
      getPathValue(settings, "core.font_family_code"),
      WORKSPACE_APPEARANCE_DEFAULTS.fontFamilyCode,
    ),
    fontSize,
    queryFontSize: readFontSize(settings, "core.font_size_query", fontSize),
    responseFontSize: readFontSize(settings, "core.font_size_response", fontSize),
    accentColor: normalizeAccentColor(getPathValue(settings, "core.accent_color")),
  };
}

export function applyWorkspaceAppearance(settings: unknown): void {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  const appearance = extractWorkspaceAppearance(settings);
  const uiFontStack = resolveFontFamily(appearance.fontFamily, WORKSPACE_APPEARANCE_DEFAULTS.fontFamily);
  const contentFontStack = resolveFontFamily(
    appearance.fontFamilyContent,
    WORKSPACE_APPEARANCE_DEFAULTS.fontFamilyContent,
  );
  const codeFontStack = resolveFontFamily(
    appearance.fontFamilyCode,
    WORKSPACE_APPEARANCE_DEFAULTS.fontFamilyCode,
  );

  root.dataset.coreTheme = appearance.coreTheme;
  root.style.setProperty("--workspace-font-family", uiFontStack);
  root.style.setProperty("--content-font-family", contentFontStack);
  root.style.setProperty("--code-font-family", codeFontStack);
  root.style.setProperty("--font-mono", codeFontStack);
  root.style.setProperty("--workspace-font-mono", codeFontStack);
  root.style.setProperty("--workspace-font-size", `${appearance.fontSize}px`);
  root.style.setProperty("--query-bar-font-size", `${appearance.queryFontSize}px`);
  root.style.setProperty("--response-font-size", `${appearance.responseFontSize}px`);
  root.style.fontSize = `${appearance.fontSize}px`;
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
