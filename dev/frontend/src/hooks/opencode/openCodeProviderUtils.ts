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
