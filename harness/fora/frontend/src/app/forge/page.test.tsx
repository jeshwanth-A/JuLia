import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: redirectMock,
}));

import ForgeRoutePage from "./page";

describe("ForgeRoutePage", () => {
  it("redirects the direct Forge route into the workspace Forge rail", () => {
    ForgeRoutePage();

    expect(redirectMock).toHaveBeenCalledWith("/workspace?panel=forge");
  });
});
