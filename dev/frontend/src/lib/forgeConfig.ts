/**
 * Forge Beta 0.1 — Frozen Product Configuration
 *
 * This file is the canonical frontend import point for all frozen Forge
 * product decisions established in Phase 0 of the launch plan.
 *
 * Source of truth:
 * - extra/docs/adr/forge-beta-0.1-identity-doctrine-v1.md
 * - extra/docs/adr/forge-beta-0.2-monetization-doctrine-v1.md
 *
 * Rules:
 * - This file declares frozen decisions. It does not implement features.
 * - Later phases import from this file to enforce the frozen rules.
 * - Do not modify without updating the doctrine ADR.
 */

// ---------------------------------------------------------------------------
// Public Identity
// ---------------------------------------------------------------------------

/** The sole public-facing product name. */
export const FORGE_PRODUCT_NAME = "Forge" as const;

/** The public domain for the Forge beta. */
export const FORGE_DOMAIN = "forgefora.com" as const;

/** The public URL for the Forge beta. */
export const FORGE_PUBLIC_URL = "https://forgefora.com" as const;

/** The assistant/system identity in public flows. */
export const FORGE_ASSISTANT_NAME = "Forge" as const;

// ---------------------------------------------------------------------------
// Beta Scope
// ---------------------------------------------------------------------------

/** Route groups included in beta 0.1. */
export const FORGE_BETA_INCLUDED_ROUTES = [
  "landing",
  "auth",
  "projects",
  "workspace",
  "settings",
  "account",
] as const;

/** Route groups excluded from beta 0.1. Render as "Coming soon" where needed. */
export const FORGE_BETA_EXCLUDED_ROUTES = [
  "store",
  "plugins",
  "packages",
  "seller",
  "admin",
] as const;

/** Helper: check if a route group is within beta 0.1 scope. */
export function isInBetaScope(routeGroup: string): boolean {
  return (FORGE_BETA_INCLUDED_ROUTES as readonly string[]).includes(routeGroup);
}

/** Helper: check if a route group is excluded from beta 0.1. */
export function isExcludedFromBeta(routeGroup: string): boolean {
  return (FORGE_BETA_EXCLUDED_ROUTES as readonly string[]).includes(routeGroup);
}

// ---------------------------------------------------------------------------
// Account Card Rules
// ---------------------------------------------------------------------------

/**
 * Account card title format.
 * Example: "Forge for j"
 */
export function formatCardTitle(username: string): string {
  return `${FORGE_PRODUCT_NAME} for ${username}`;
}

/** The visible label for the display-name field. */
export const FORGE_DISPLAY_NAME_LABEL = "My name" as const;

// ---------------------------------------------------------------------------
// Username Rules
// ---------------------------------------------------------------------------

/** Usernames are case-insensitive and stored in normalized lowercase. */
export const FORGE_USERNAME_CASE_INSENSITIVE = true as const;

/** Username change cooldown in days. */
export const FORGE_USERNAME_CHANGE_COOLDOWN_DAYS = 30 as const;

// ---------------------------------------------------------------------------
// Member Numbering
// ---------------------------------------------------------------------------

/**
 * Founding member numbers are simple integers, no zero padding.
 * Member numbers are never reused.
 */
export const FORGE_MEMBER_NUMBER_ZERO_PADDED = false as const;

/** Format a member number for display. Simple integer, no padding. */
export function formatMemberNumber(memberNumber: number): string {
  return String(memberNumber);
}

// ---------------------------------------------------------------------------
// Storage and Quota
// ---------------------------------------------------------------------------

/** Free-tier storage cap in bytes (500 MB). */
export const FORGE_FREE_STORAGE_CAP_BYTES = 500 * 1024 * 1024;

/** Free-tier storage cap for display. */
export const FORGE_FREE_STORAGE_CAP_DISPLAY = "500 MB" as const;

// ---------------------------------------------------------------------------
// AI Usage
// ---------------------------------------------------------------------------

/** Beta 0.1 is BYOK-only. No platform-managed AI. */
export const FORGE_BYOK_ONLY = true as const;

/** Public auth should not advertise Google login unless it is explicitly enabled. */
export const FORGE_GOOGLE_OAUTH_ENABLED =
  (process.env.NEXT_PUBLIC_GOOGLE_OAUTH_ENABLED ?? "").trim().toLowerCase() === "true";

/** Copy for BYOK messaging in the account/settings surfaces. */
export const FORGE_BYOK_MESSAGE =
  "Forge beta uses bring-your-own-key (BYOK) for AI. Connect your own model provider to enable AI features." as const;

// ---------------------------------------------------------------------------
// Beta 0.2 Deferrals
// ---------------------------------------------------------------------------

/** Features explicitly deferred to beta 0.2. */
export const FORGE_BETA_02_DEFERRALS = [
  "subscriptions",
  "payments",
  "store_commerce",
  "seller_flows",
  "admin_public",
  "plugin_marketplace",
  "package_marketplace",
  "premium_card_cosmetics",
] as const;

// ---------------------------------------------------------------------------
// Beta 0.2 Monetization Contract
// ---------------------------------------------------------------------------

export const FORGE_BETA_02_BILLING_CURRENCY = "usd" as const;
export const FORGE_BETA_02_PAYMENT_PROVIDER = "stripe" as const;
export const FORGE_BETA_02_SUBSCRIPTION_MODEL = "monthly_self_serve" as const;
export const FORGE_BETA_02_ANNUAL_BILLING_ENABLED = false as const;
export const FORGE_BETA_02_GOOGLE_OAUTH_REQUIRED_IF_DEFERRED = false as const;
export const FORGE_BETA_02_SUBSCRIPTIONS_INCLUDE_PLATFORM_AI = false as const;
export const FORGE_BETA_02_BASE_CARD_FREE = true as const;
export const FORGE_BETA_02_PREMIUM_CARD_COSMETICS_IN_INITIAL_RELEASE =
  false as const;
export const FORGE_BETA_02_OPTIONAL_MONETIZATION_EXPERIMENTS = [
  "premium_card_cosmetics",
  "vanity_username_changes",
  "founder_bundle",
  "gifting",
] as const;

export type ForgeBeta02PlanContract = {
  readonly planId: "free" | "pro" | "max";
  readonly monthlyPriceCents: number;
  readonly storageCapBytes: number;
  readonly maxActiveProjects: number;
  readonly maxUploadBandwidthDayBytes: number;
  readonly maxFileSizeBytes: number;
  readonly uploadRateLimitCount: number;
  readonly internalPlanKey: "free" | "pro" | "enterprise";
  readonly notes: string;
};

export const FORGE_BETA_02_PLAN_CONTRACTS: readonly ForgeBeta02PlanContract[] = [
  {
    planId: "free",
    monthlyPriceCents: 0,
    storageCapBytes: 500 * 1024 * 1024,
    maxActiveProjects: 3,
    maxUploadBandwidthDayBytes: 100 * 1024 * 1024,
    maxFileSizeBytes: 25 * 1024 * 1024,
    uploadRateLimitCount: 30,
    internalPlanKey: "free",
    notes: "Base identity card stays free; BYOK-only AI remains the default.",
  },
  {
    planId: "pro",
    monthlyPriceCents: 2_000,
    storageCapBytes: 50 * 1024 * 1024 * 1024,
    maxActiveProjects: 25,
    maxUploadBandwidthDayBytes: 5 * 1024 * 1024 * 1024,
    maxFileSizeBytes: 500 * 1024 * 1024,
    uploadRateLimitCount: 120,
    internalPlanKey: "pro",
    notes: "First paid self-serve tier for heavier personal and small-team use.",
  },
  {
    planId: "max",
    monthlyPriceCents: 6_000,
    storageCapBytes: 500 * 1024 * 1024 * 1024,
    maxActiveProjects: 100,
    maxUploadBandwidthDayBytes: 50 * 1024 * 1024 * 1024,
    maxFileSizeBytes: 5 * 1024 * 1024 * 1024,
    uploadRateLimitCount: 600,
    internalPlanKey: "enterprise",
    notes:
      "Public beta 0.2 name for the highest self-serve tier. Internally maps to the existing enterprise quota defaults until migration lands.",
  },
] as const;

// ---------------------------------------------------------------------------
// Coming Soon Copy
// ---------------------------------------------------------------------------

/** Default "coming soon" message for deferred surfaces. */
export const FORGE_COMING_SOON_TITLE = "Coming soon" as const;
export const FORGE_COMING_SOON_DESCRIPTION =
  "This feature is not yet available in the Forge beta. Stay tuned." as const;
