"use client";

import type { SkillRecord } from "@/lib/api";

/**
 * Client cache of fora's built-in skills (served by GET /api/skills/builtins/list).
 * Populated by SkillsTab on mount; empty until the first fetch resolves.
 */
let cachedBuiltins: SkillRecord[] = [];

export function setBuiltinSkillsCache(skills: SkillRecord[]): void {
  cachedBuiltins = Array.isArray(skills) ? skills : [];
}

export function getBuiltinSkills(): SkillRecord[] {
  return cachedBuiltins;
}

export async function fetchBuiltinSkills(signal?: AbortSignal): Promise<SkillRecord[]> {
  const { listBuiltinSkills } = await import("@/lib/api");
  const payload = await listBuiltinSkills(signal);
  cachedBuiltins = payload.skills ?? [];
  return cachedBuiltins;
}
