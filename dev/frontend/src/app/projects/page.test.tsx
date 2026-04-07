import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const pushMock = vi.hoisted(() => vi.fn());
const searchParamsMock = vi.hoisted(() => ({ get: vi.fn(() => null) }));
const listProjectsMock = vi.hoisted(() => vi.fn(async () => ({
  projects: [
    {
      id: "project-1",
      user_id: "user-1",
      name: "Alpha",
      parameters: {},
      state: {},
      created_at: "2026-03-01T00:00:00.000Z",
      updated_at: "2026-03-07T00:00:00.000Z",
    },
  ],
})));
const deleteProjectMock = vi.hoisted(() => vi.fn(async () => ({ project_id: "project-1", deleted: true })));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => "/projects",
  useSearchParams: () => searchParamsMock,
}));

vi.mock("@/hooks/useGlobalShortcuts", () => ({
  useGlobalShortcuts: vi.fn(),
}));

vi.mock("@/components/account/RequireForgeName", () => ({
  RequireForgeName: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/components/layout/AppHeader", () => ({
  AppHeader: ({ title }: { title: string }) => <div>{title}</div>,
}));

vi.mock("@/lib/toast", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

vi.mock("@/lib/projectSessionBindings", () => ({
  removeProjectSessionBindings: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  listProjects: listProjectsMock,
  createProject: vi.fn(),
  loadProject: vi.fn(),
  updateProject: vi.fn(),
  duplicateProject: vi.fn(),
  archiveProject: vi.fn(),
  deleteProject: deleteProjectMock,
  exportProjectBundle: vi.fn(),
}));

import ProjectsPage from "./page";

describe("ProjectsPage", () => {
  beforeEach(() => {
    pushMock.mockReset();
    searchParamsMock.get.mockReturnValue(null);
    listProjectsMock.mockClear();
    deleteProjectMock.mockClear();
    window.localStorage.clear();
    window.localStorage.setItem("julia-active-project-id", "project-1");
    window.localStorage.setItem(
      "julia-workspace-state-v1",
      JSON.stringify({
        splitRatio: 0.5,
        chatOpen: true,
        contextOpen: true,
        sidebarOpen: true,
        sidebarTab: "projects",
        currentProjectId: "project-1",
        contextTab: "files",
        resourceSubTab: "files",
      }),
    );
  });

  it("confirms and clears persisted selection when deleting a project", async () => {
    render(<ProjectsPage />);

    expect(await screen.findByText("Alpha")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog", { name: "Delete this project?" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete project" }));

    await waitFor(() => {
      expect(deleteProjectMock).toHaveBeenCalledWith("project-1");
    });

    expect(window.localStorage.getItem("julia-active-project-id")).toBeNull();
    expect(JSON.parse(window.localStorage.getItem("julia-workspace-state-v1") ?? "{}").currentProjectId).toBeNull();
  });
});
