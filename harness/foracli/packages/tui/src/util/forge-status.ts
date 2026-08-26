import { createSignal } from "solid-js"
import {
  loadCrudState,
  setCrudEnabled as persistCrudEnabled,
} from "../../../opencode/src/workspace-tools/store"

/** Bump when tools/crud.json changes so prompt bar refreshes. */
const [crudTick, setCrudTick] = createSignal(0)

export function forgeCrudTick() {
  return crudTick()
}

export function notifyForgeCrudChanged() {
  setCrudTick((n) => n + 1)
}

export async function readForgeCrudEnabled(worktree: string) {
  if (!worktree) return false
  try {
    return (await loadCrudState(worktree)).enabled
  } catch {
    return false
  }
}

export async function writeForgeCrudEnabled(worktree: string, enabled: boolean) {
  const next = await persistCrudEnabled(worktree, enabled)
  notifyForgeCrudEnabled(next.enabled)
  return next
}

function notifyForgeCrudEnabled(_enabled: boolean) {
  notifyForgeCrudChanged()
}

/** Hierarchy agent types — short labels for prompt bar. */
export const HIERARCHY_AGENT_TYPES = ["single", "multi", "super"] as const
export type HierarchyAgentType = (typeof HIERARCHY_AGENT_TYPES)[number]

export function shortAgentType(name: string | undefined): string | undefined {
  if (!name) return undefined
  const n = name.toLowerCase()
  if (n === "single") return "single"
  if (n === "multi") return "multi"
  if (n === "super") return "super"
  return undefined
}

export function shortCrudLabel(enabled: boolean) {
  return enabled ? "crud on" : "crud off"
}
