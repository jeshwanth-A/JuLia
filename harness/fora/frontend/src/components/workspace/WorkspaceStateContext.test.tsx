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
import { setActiveForgeRuntimeMode } from "@/lib/forgeRuntimeMode";

const ACTIVE_PROJECT_STORAGE_KEY = "julia-active-project-id";
const ACTIVE_PROJECT_STORAGE_KEY_DEV = "julia-active-project-id:dev";
const WORKSPACE_STATE_STORAGE_KEY_DEV = `${WORKSPACE_STATE_STORAGE_KEY}:dev`;
const ACTIVE_PROJECT_STORAGE_KEY_PUBLISH = "julia-active-project-id:publish";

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
    process.env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "true";
    setActiveForgeRuntimeMode("dev");
  });

  it("hydrates a saved active project before exposing the workspace as ready", async () => {
    const savedProjectId = "project-saved";
    window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY_DEV, savedProjectId);
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY_DEV,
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
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY_DEV)).toBe(savedProjectId);
  });

  it("drops a saved active project that no longer exists", async () => {
    window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY_DEV, "project-stale");
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY_DEV,
      JSON.stringify({ currentProjectId: "project-stale", sidebarTab: "projects" }),
    );
    listProjectsMock.mockResolvedValueOnce({ projects: [] });

    render(
      <WorkspaceStateProvider>
        <StateProbe seen={[]} />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText("none")).toBeInTheDocument();
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY_DEV)).toBeNull();
    expect(JSON.parse(window.localStorage.getItem(WORKSPACE_STATE_STORAGE_KEY_DEV) ?? "{}")).toMatchObject({
      currentProjectId: null,
    });
  });

  it("does not restore Dev project selection when switching to Publish", async () => {
    const savedProjectId = "julia-dev-project";
    window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY_DEV, savedProjectId);
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY_DEV,
      JSON.stringify({ currentProjectId: savedProjectId, sidebarTab: "projects" }),
    );
    // Dev validates the project; Publish list is empty (blank slate).
    listProjectsMock
      .mockResolvedValueOnce({ projects: [{ id: savedProjectId }] })
      .mockResolvedValue({ projects: [] });

    render(
      <WorkspaceStateProvider>
        <StateProbe seen={[]} />
      </WorkspaceStateProvider>,
    );
    expect(await screen.findByText(savedProjectId)).toBeInTheDocument();

    setActiveForgeRuntimeMode("publish");
    expect(await screen.findByText("none")).toBeInTheDocument();
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY_PUBLISH)).toBeNull();
    // Dev selection remains stored under the dev key only.
    expect(window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY_DEV)).toBe(savedProjectId);
  });

  it("defaults to the JuLia creator project in Dev mode when no project was previously selected", async () => {
    const juliaProjectId = "d2ea26c4-7b17-4700-a50a-74021c35fab1";
    listProjectsMock.mockResolvedValueOnce({
      projects: [
        { id: "other-project", title: "Other" },
        { id: juliaProjectId, title: "JuLia", state: { creator_home: true } },
      ],
    });

    render(
      <WorkspaceStateProvider>
        <StateProbe seen={[]} />
      </WorkspaceStateProvider>,
    );

    expect(await screen.findByText(juliaProjectId)).toBeInTheDocument();
  });
});
