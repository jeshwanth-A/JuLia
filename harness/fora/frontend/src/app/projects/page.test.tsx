import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: redirectMock,
}));

import ProjectsPage from "./page";

describe("ProjectsPage", () => {
  it("redirects the old projects route into the workspace projects panel", async () => {
    await ProjectsPage({ searchParams: Promise.resolve({}) });

    expect(redirectMock).toHaveBeenCalledWith("/workspace?panel=projects");
  });

  it("preserves the new-project handoff when redirecting", async () => {
    await ProjectsPage({ searchParams: Promise.resolve({ new: "1" }) });

    expect(redirectMock).toHaveBeenCalledWith("/workspace?panel=projects&new=1");
  });
});
