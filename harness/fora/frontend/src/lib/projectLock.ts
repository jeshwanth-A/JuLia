import type { ProjectRecord } from "@/lib/api";

/** True for locked projects (e.g. JuLia self-build). */
export function isProjectLocked(project: ProjectRecord | null | undefined): boolean {
  if (!project) {
    return false;
  }
  if (project.locked === true) {
    return true;
  }
  const state = (project.state ?? {}) as Record<string, unknown>;
  if (state.locked === true || state.locked_home === true || state.creator_home === true) {
    return true;
  }
  const role = String(state.project_role ?? "").trim().toLowerCase();
  if (role === "creator_home" || role === "julia_home" || role === "forge_self") {
    return true;
  }
  const name = String(project.name ?? "").trim().toLowerCase();
  return name === "julia" || name === "forgefora" || name === "creator";
}

/** Real directory bound to this project, if any. */
export function getProjectWorkspacePath(project: ProjectRecord | null | undefined): string {
  if (!project) {
    return "";
  }
  const top = String(project.workspace_path ?? "").trim();
  if (top) {
    return top;
  }
  const state = (project.state ?? {}) as Record<string, unknown>;
  for (const key of ["workspace_path", "workspace_root", "directory", "root_path"]) {
    const value = String(state[key] ?? "").trim();
    if (value) {
      return value;
    }
  }
  return "";
}
