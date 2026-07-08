import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listProjectsMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  listProjects: listProjectsMock,
}));

import {
  WORKSPACE_STATE_STORAGE_KEY,
  WorkspaceStateProvider,
  useWorkspaceState,
} from "./WorkspaceStateContext";

const ACTIVE_PROJECT_STORAGE_KEY = "julia-active-project-id";

function StateProbe({ seen }: { seen: string[] }) {
  const {
    state: { currentProjectId, isHydrated },
  } = useWorkspaceState();
  seen.push(`${isHydrated ? "ready" : "pending"}:${currentProjectId ?? ""}`);
  return <div>{isHydrated ? currentProjectId ?? "none" : "hydrating"}</div>;
}

describe("WorkspaceStateProvider", () => {
  beforeEach(() => {
    window.localStorage.clear();
    listProjectsMock.mockReset();
  });

  it("hydrates a saved active project before exposing the workspace as ready", async () => {
    const savedProjectId = "project-saved";
    window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, savedProjectId);
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY,
      JSON.stringify({
        splitRatio: 0.5,
        chatOpen: true,
        contextOpen: true,
        sidebarOpen: true,
        sidebarTab: "projects",
        currentProjectId: savedProjectId,
        contextTab: "files",
        resourceSubTab: "files",
        sidebarWidth: 252,
        autoScrollEnabled: true,
      }),
    );
    listProjectsMock.mockResolvedValueOnce({ projects: [{ id: savedProjectId }] });

    const seen: string[] = [];
    render(
      <WorkspaceStateProvider>
        <StateProbe seen={seen} />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText(savedProjectId)).toBeInTheDocument();
    expect(seen).not.toContain("ready:");
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY)).toBe(savedProjectId);
  });

  it("drops a saved active project that no longer exists", async () => {
    window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, "project-stale");
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY,
      JSON.stringify({ currentProjectId: "project-stale", sidebarTab: "projects" }),
    );
    listProjectsMock.mockResolvedValueOnce({ projects: [] });

    render(
      <WorkspaceStateProvider>
        <StateProbe seen={[]} />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText("none")).toBeInTheDocument();
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY)).toBeNull();
    expect(JSON.parse(window.localStorage.getItem(WORKSPACE_STATE_STORAGE_KEY) ?? "{}")).toMatchObject({
      currentProjectId: null,
    });
  });
});
