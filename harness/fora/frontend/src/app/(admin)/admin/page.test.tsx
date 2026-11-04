import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: (...args: unknown[]) => redirectMock(...args),
}));

import AdminPage from "./page";

describe("AdminPage", () => {
  it("redirects the removed marketplace admin to the workspace", () => {
    AdminPage();
    expect(redirectMock).toHaveBeenCalledTimes(1);
    expect(redirectMock).toHaveBeenCalledWith("/workspace");
  });
});
