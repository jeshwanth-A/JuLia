import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: redirectMock,
}));

import ProjectsPage from "./page";

describe("ProjectsPage", () => {
  it("redirects the old projects route into the workspace project hub", async () => {
    await ProjectsPage({ searchParams: Promise.resolve({}) });

    expect(redirectMock).toHaveBeenCalledWith("/workspace?panel=project-hub");
  });

  it("preserves the new-project handoff when redirecting", async () => {
    await ProjectsPage({ searchParams: Promise.resolve({ new: "1" }) });

    expect(redirectMock).toHaveBeenCalledWith("/workspace?panel=project-hub&new=1");
  });
});
