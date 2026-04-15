import type { ProjectRecord } from "@/lib/api";

export const DEFAULT_SPACE_PROJECT_KIND = "default_space";

export function buildDefaultSpaceName(forgeName?: string | null): string {
  const token = String(forgeName ?? "").trim();
  return token || "Forge_name";
}

export function isDefaultSpaceProject(
  project?: { state?: Record<string, unknown> | null } | null,
): boolean {
  const state = project?.state;
  if (!state || typeof state !== "object") {
    return false;
  }
  return String(state.workspace_role ?? "").trim().toLowerCase() === DEFAULT_SPACE_PROJECT_KIND;
}

export function compareProjectsDefaultFirst(left: ProjectRecord, right: ProjectRecord): number {
  const leftDefault = isDefaultSpaceProject(left) ? 1 : 0;
  const rightDefault = isDefaultSpaceProject(right) ? 1 : 0;
  if (leftDefault !== rightDefault) {
    return rightDefault - leftDefault;
  }
  return 0;
}
