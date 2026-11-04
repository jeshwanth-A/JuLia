/**
 * Dev vs Publish surface differences.
 *
 * Dev always shows the full builder shell. Publish only shows surfaces
 * enabled in this list — so maintainers pick what ships, instead of
 * hardcoding each hide/show by hand.
 */

import {
  getActiveForgeRuntimeMode,
  type ForgeRuntimeMode,
} from "./forgeRuntimeMode";

export type PublishSurfaceId =
  | "store"
  | "seller"
  | "admin"
  | "packages"
  | "plugins"
  | "billing"
  | "account_cloud";

export interface PublishSurfaceDefinition {
  id: PublishSurfaceId;
  label: string;
  description: string;
  /** Default when no saved Difference config exists. */
  defaultInPublish: boolean;
}

export const PUBLISH_SURFACE_CATALOG: PublishSurfaceDefinition[] = [
  {
    id: "store",
    label: "Store",
    description: "Marketplace / store overlay and store entry points.",
    defaultInPublish: false,
  },
  {
    id: "packages",
    label: "Packages",
    description: "Package catalog and install surfaces.",
    defaultInPublish: false,
  },
  {
    id: "plugins",
    label: "Plugins",
    description: "Plugin browser and installer.",
    defaultInPublish: false,
  },
  {
    id: "seller",
    label: "Seller",
    description: "Seller console, listings, and payouts.",
    defaultInPublish: false,
  },
  {
    id: "admin",
    label: "Admin",
    description: "Admin console and platform ops.",
    defaultInPublish: false,
  },
  {
    id: "billing",
    label: "Billing",
    description: "Billing, plans, and usage entry points.",
    defaultInPublish: false,
  },
  {
    id: "account_cloud",
    label: "Cloud account",
    description: "Cloud identity/account menu extras beyond local owner.",
    defaultInPublish: false,
  },
];

export const PUBLISH_SURFACES_STORAGE_KEY = "fora.publishSurfaces.v1";
export const PUBLISH_SURFACES_CHANGED_EVENT = "fora:publish-surfaces-changed";

export type PublishSurfaceSelection = Record<PublishSurfaceId, boolean>;

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

export function defaultPublishSurfaceSelection(): PublishSurfaceSelection {
  return Object.fromEntries(
    PUBLISH_SURFACE_CATALOG.map((surface) => [surface.id, surface.defaultInPublish]),
  ) as PublishSurfaceSelection;
}

export function normalizePublishSurfaceSelection(value: unknown): PublishSurfaceSelection {
  const defaults = defaultPublishSurfaceSelection();
  if (!value || typeof value !== "object") {
    return defaults;
  }
  const source = value as Record<string, unknown>;
  const next = { ...defaults };
  for (const surface of PUBLISH_SURFACE_CATALOG) {
    if (typeof source[surface.id] === "boolean") {
      next[surface.id] = source[surface.id] as boolean;
    }
  }
  return next;
}

export function getPublishSurfaceSelection(): PublishSurfaceSelection {
  if (!isBrowser()) {
    return defaultPublishSurfaceSelection();
  }
  try {
    const raw = window.localStorage.getItem(PUBLISH_SURFACES_STORAGE_KEY);
    if (!raw) {
      return defaultPublishSurfaceSelection();
    }
    return normalizePublishSurfaceSelection(JSON.parse(raw));
  } catch {
    return defaultPublishSurfaceSelection();
  }
}

export function setPublishSurfaceSelection(selection: PublishSurfaceSelection): PublishSurfaceSelection {
  const normalized = normalizePublishSurfaceSelection(selection);
  if (!isBrowser()) {
    return normalized;
  }
  try {
    window.localStorage.setItem(PUBLISH_SURFACES_STORAGE_KEY, JSON.stringify(normalized));
  } catch {
    // UI still works even if storage is blocked.
  }
  window.dispatchEvent(
    new CustomEvent(PUBLISH_SURFACES_CHANGED_EVENT, {
      detail: { selection: normalized },
    }),
  );
  return normalized;
}

export function setPublishSurfaceEnabled(id: PublishSurfaceId, enabled: boolean): PublishSurfaceSelection {
  const current = getPublishSurfaceSelection();
  return setPublishSurfaceSelection({ ...current, [id]: enabled });
}

/**
 * Whether a surface should render for the active (or given) runtime mode.
 * Dev always shows everything. Publish only shows checked Difference items.
 */
/** Surfaces permanently removed from the product UI (not just publish-hidden). */
const REMOVED_SURFACES = new Set<PublishSurfaceId>([
  "store",
  "seller",
  "admin",
  "packages",
  "plugins",
  "billing",
]);

export function isSurfaceVisible(
  id: PublishSurfaceId,
  mode: ForgeRuntimeMode = getActiveForgeRuntimeMode(),
): boolean {
  if (REMOVED_SURFACES.has(id)) {
    return false;
  }
  if (mode === "dev") {
    return true;
  }
  return getPublishSurfaceSelection()[id] === true;
}

/** Compatibility helper: any cloud-style surface enabled in publish. */
export function shouldShowCloudSurfacesFromDifference(
  mode: ForgeRuntimeMode = getActiveForgeRuntimeMode(),
): boolean {
  if (mode === "dev") {
    return true;
  }
  const selection = getPublishSurfaceSelection();
  return PUBLISH_SURFACE_CATALOG.some((surface) => !REMOVED_SURFACES.has(surface.id) && selection[surface.id]);
}
