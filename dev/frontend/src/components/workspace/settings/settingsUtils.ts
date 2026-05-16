"use client";

import type { PluginSettingsSchemaGroup, SettingsPayload } from "@/lib/api";

import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "../WorkspaceEventContexts";
import type {
  PermissionState,
  TaskRoutingHeading,
} from "./settingsTypes";

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function getAtPath(source: unknown, path: string): unknown {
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

export function publishSettingsChanged(settings: SettingsPayload): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<SettingsChangedDetail>(SETTINGS_CHANGED_EVENT, {
      detail: { settings },
    }),
  );
}

export function mergePatch(base: unknown, patch: Record<string, unknown>): SettingsPayload {
  const source = isRecord(base) ? base : {};
  const merged: Record<string, unknown> = { ...source };
  for (const [key, value] of Object.entries(patch)) {
    if (isRecord(value) && isRecord(merged[key])) {
      merged[key] = mergePatch(merged[key], value);
      continue;
    }
    if (isRecord(value)) {
      merged[key] = mergePatch({}, value);
      continue;
    }
    merged[key] = value;
  }
  return merged;
}

export function toMcpServerEntries(value: unknown): Array<[string, Record<string, unknown>]> {
  if (!isRecord(value)) {
    return [];
  }
  return Object.entries(value)
    .filter((entry): entry is [string, Record<string, unknown>] => isRecord(entry[1]))
    .sort((a, b) => a[0].localeCompare(b[0]));
}

export function getSchemaChoices(
  schemaGroups: PluginSettingsSchemaGroup[],
  pluginId: string,
  key: string,
): string[] {
  const section = schemaGroups.find((group) => group.plugin_id === pluginId);
  if (!section) {
    return [];
  }
  const item = section.schema.find((candidate) => candidate.key === key);
  if (!item || !Array.isArray(item.choices)) {
    return [];
  }
  return item.choices.map((choice) => String(choice).trim()).filter(Boolean);
}

export function resolvePermission(value: unknown): PermissionState {
  const token = String(value ?? "").trim().toLowerCase();
  if (token === "allow" || token === "ask" || token === "deny") {
    return token;
  }
  return "ask";
}

export function normalizeTaskRoutingHeadings(value: unknown): TaskRoutingHeading[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const rows: TaskRoutingHeading[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    if (!isRecord(item)) {
      continue;
    }
    const name = String(item.name ?? "").trim();
    if (!name) {
      continue;
    }
    const key = name.toLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    rows.push({
      name,
      default_model: String(item.default_model ?? "").trim(),
      guidance: String(item.guidance ?? "").trim(),
    });
  }
  return rows;
}

export function extractAuthorizationCode(instructions: string): string {
  const trimmed = instructions.trim();
  if (!trimmed) {
    return "";
  }
  const deviceCodeMatch = trimmed.match(/[A-Z0-9]{4}-[A-Z0-9]{4,5}/);
  if (deviceCodeMatch) {
    return deviceCodeMatch[0];
  }
  const separatorIndex = trimmed.indexOf(":");
  if (separatorIndex >= 0) {
    return trimmed.slice(separatorIndex + 1).trim();
  }
  return trimmed;
}
