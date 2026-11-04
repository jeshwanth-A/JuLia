import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: (...args: unknown[]) => redirectMock(...args),
}));

import SellerPage from "./page";

describe("SellerPage", () => {
  it("redirects the removed seller console to account settings", () => {
    SellerPage();
    expect(redirectMock).toHaveBeenCalledTimes(1);
    expect(redirectMock).toHaveBeenCalledWith("/settings?section=account");
  });
});
