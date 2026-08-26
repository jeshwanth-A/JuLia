import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: redirectMock,
}));

import AccountPage from "./page";

describe("AccountPage", () => {
  it("hard redirects into the unified settings surface", () => {
    AccountPage();

    expect(redirectMock).toHaveBeenCalledWith("/settings?section=account");
  });
});
