import { describe, expect, it, vi } from "vitest";

const redirectMock = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  redirect: (...args: unknown[]) => redirectMock(...args),
}));

import SellerOnboardingPage from "./page";

describe("SellerOnboardingPage", () => {
  it("redirects the removed seller onboarding to account settings", () => {
    SellerOnboardingPage();
    expect(redirectMock).toHaveBeenCalledTimes(1);
    expect(redirectMock).toHaveBeenCalledWith("/settings?section=account");
  });
});
