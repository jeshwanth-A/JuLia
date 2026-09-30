import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/toast", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  createSellerOnboarding: vi.fn(),
  getSellerOnboarding: vi.fn(),
  getTaxReadiness: vi.fn(),
}));

import * as api from "@/lib/api";

import SellerOnboardingPageImpl from "./page";
const SellerOnboardingPage = SellerOnboardingPageImpl as unknown as import("react").ComponentType;

describe("SellerOnboardingPage", () => {
  beforeEach(() => {
    vi.mocked(api.getSellerOnboarding).mockResolvedValue({
      seller_profile: { id: "seller_phase10" },
      stripe_account: {
        stripe_account_id: "",
        onboarding_status: "pending",
      },
      can_receive_payouts: false,
    } as never);
    vi.mocked(api.getTaxReadiness).mockResolvedValue({
      ready: false,
    } as never);
    vi.mocked(api.createSellerOnboarding).mockResolvedValue({
      onboarding_url: "https://connect.stripe.example.com/setup",
      stripe_account: {
        stripe_account_id: "acct_phase10",
        onboarding_status: "pending",
      },
    } as never);
  });

  it("starts real seller onboarding instead of the placeholder refresh action", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    render(<SellerOnboardingPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Set up Stripe payouts" }),
    );

    await waitFor(() => {
      expect(api.createSellerOnboarding).toHaveBeenCalled();
    });
    expect(openSpy).toHaveBeenCalledWith(
      "https://connect.stripe.example.com/setup",
      "_blank",
      "noopener,noreferrer",
    );
  });
});
