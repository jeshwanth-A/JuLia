import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: (...args: unknown[]) => redirectMock(...args),
}));

import PluginsPage from "./page";

describe("PluginsPage", () => {
  it("redirects the removed plugin store to the workspace", () => {
    PluginsPage();
    expect(redirectMock).toHaveBeenCalledTimes(1);
    expect(redirectMock).toHaveBeenCalledWith("/workspace");
  });
});
