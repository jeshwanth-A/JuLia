import {
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  PROJECT_SESSION_BINDINGS_EVENT,
  removeProjectSessionBindings,
  setLastSessionForProject,
} from "./projectSessionBindings";

import { describe, expect, it, vi } from "vitest";

describe("projectSessionBindings", () => {
  it("does not emit a bindings event when last session is unchanged", () => {
    const listener = vi.fn();
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, listener);

    setLastSessionForProject("project-1", "session-1");
    expect(listener).toHaveBeenCalledTimes(1);

    setLastSessionForProject("project-1", "session-1");
    expect(listener).toHaveBeenCalledTimes(1);

    window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, listener);
  });

  it("removes all bindings for a deleted project", () => {
    bindSessionToProject("project-1", "session-1");
    bindSessionToProject("project-1", "session-2");
    setLastSessionForProject("project-1", "session-2");

    removeProjectSessionBindings("project-1");

    expect(getSessionIdsForProject("project-1")).toEqual([]);
    expect(getLastSessionForProject("project-1")).toBeNull();
    expect(getProjectForSession("session-1")).toBeNull();
    expect(getProjectForSession("session-2")).toBeNull();
  });
});
