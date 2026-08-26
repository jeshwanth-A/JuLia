"use client";

import {
  JULIA_DEFAULT_AGENT,
  JULIA_DEFAULT_VARIANT,
} from "@/lib/juliaRuntime";
import type { SessionMessageRecord } from "@/hooks/useOpenCode";
import type { Model, Part } from "@/types/opencode";

export const PART_COALESCE_MS = 16;
export const RUNTIME_RETRY_DELAY_MS = 2_000;
export const PREFERRED_AGENT_ORDER = [JULIA_DEFAULT_AGENT, "plan"] as const;
const PREFERRED_VARIANT_ORDER = [JULIA_DEFAULT_VARIANT, "high", "xhigh", "low"] as const;

/** Provider ids that route through CLIProxyAPI (or short aliases). */
const CLIPROXY_PROVIDER_IDS = new Set([
  "cliproxyapi",
  "cliproxy",
  "cli-proxy-api",
  "cp",
]);

const REASONING_EFFORTS_STANDARD = ["low", "medium", "high"] as const;
const REASONING_EFFORTS_XHIGH = ["low", "medium", "high", "xhigh"] as const;
const REASONING_EFFORTS_MINIMAL = ["minimal", "low", "medium", "high"] as const;

function isMediaModelId(modelId: string): boolean {
  const token = modelId.toLowerCase();
  return token.includes("image") || token.includes("video") || token.includes("imagine");
}

/**
 * Client-side Thinking chips when the engine catalog omits variants.
 * Mirrors agents/providers/cliproxy_catalog._efforts_for_model (2026-08-08).
 * Without reasoningEffort on the wire, Claude/Gemini thinking text does not surface.
 */
export function reasoningEffortsForModelId(modelId: string): string[] | null {
  let token = (modelId || "").trim().toLowerCase();
  if (!token || isMediaModelId(token) || token.includes("non-reasoning")) {
    return null;
  }
  if (token.includes("/")) {
    token = token.split("/").pop() || token;
  }
  if (token.startsWith("claude-") || token.includes("claude")) {
    return [...REASONING_EFFORTS_XHIGH];
  }
  if (token.includes("ox-alpha")) {
    return ["low", "medium", "high", "max"];
  }
  if (token.startsWith("gemini-") || token.includes("gemini")) {
    if (token.includes("flash-image") || token.endsWith("-image")) {
      return ["minimal", "high"];
    }
    return [...REASONING_EFFORTS_MINIMAL];
  }
  if (token.startsWith("gpt-") || token.startsWith("codex-") || token.includes("gpt-")) {
    return [...REASONING_EFFORTS_XHIGH];
  }
  if (token.includes("grok-3-mini")) {
    return ["low", "high"];
  }
  if (token.includes("multi-agent") || token.includes("grok-4.6") || token.includes("grok-build")) {
    return [...REASONING_EFFORTS_XHIGH];
  }
  if (
    token.includes("grok-4.5") ||
    token.includes("grok-4.3") ||
    token.includes("grok-4.20") ||
    token.includes("grok-composer") ||
    token.startsWith("grok-")
  ) {
    return [...REASONING_EFFORTS_STANDARD];
  }
  return null;
}

function effortVariantMap(efforts: string[]): Record<string, { reasoningEffort: string }> {
  return Object.fromEntries(efforts.map((effort) => [effort, { reasoningEffort: effort }]));
}

/**
 * Ensure Thinking-level variants exist for reasoning models.
 * Never overwrites a non-empty variants map from the engine/config.
 */
export function enrichModelReasoningVariants(model: Model): Model {
  const existing = model.variants ?? {};
  if (Object.keys(existing).length > 0) {
    return model;
  }
  const provider = String(model.providerID || "").trim().toLowerCase();
  const modelId = String(model.id || "").trim();
  const isCliproxy = CLIPROXY_PROVIDER_IDS.has(provider);
  const isGrokFamily = modelId.toLowerCase().startsWith("grok-");
  // Enrich CLIProxy models fully; also backfill bare grok-* on any provider.
  if (!isCliproxy && !isGrokFamily) {
    return model;
  }
  const efforts = reasoningEffortsForModelId(modelId);
  if (!efforts || efforts.length === 0) {
    return model;
  }
  return {
    ...model,
    variants: effortVariantMap(efforts),
  };
}

export function enrichModelsReasoningVariants(models: Model[]): Model[] {
  return models.map(enrichModelReasoningVariants);
}

export function sortById<T extends { id: string }>(items: T[]): T[] {
  return [...items].sort((left, right) => left.id.localeCompare(right.id));
}

export function upsertById<T extends { id: string }>(items: T[], item: T): T[] {
  const index = items.findIndex((entry) => entry.id === item.id);
  if (index === -1) {
    return sortById([...items, item]);
  }
  const next = [...items];
  next[index] = item;
  return sortById(next);
}

export function toPartsMap(records: SessionMessageRecord[]): Map<string, Part[]> {
  const next = new Map<string, Part[]>();
  for (const record of records) {
    next.set(record.info.id, sortById(record.parts));
  }
  return next;
}

export function pickPreferredVariant(variantKeys: string[], currentVariant: string): string {
  if (variantKeys.length === 0) {
    return "";
  }
  if (currentVariant && variantKeys.includes(currentVariant)) {
    return currentVariant;
  }
  for (const variant of PREFERRED_VARIANT_ORDER) {
    if (variantKeys.includes(variant)) {
      return variant;
    }
  }
  return variantKeys[0] ?? "";
}

export function getModelVariants(model?: Model): Record<string, unknown> {
  return model?.variants ?? {};
}
