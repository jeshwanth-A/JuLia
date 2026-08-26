import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RequireForgeName } from "./RequireForgeName";

const useForgeAccountProfileMock = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/useForgeAccountProfile", () => ({
  useForgeAccountProfile: (...args: unknown[]) => useForgeAccountProfileMock(...args),
}));

describe("RequireForgeName", () => {
  beforeEach(() => {
    useForgeAccountProfileMock.mockReset();
  });

  it("keeps the protected shell hidden while a redirect is in flight", () => {
    useForgeAccountProfileMock.mockReturnValue({
      loading: false,
      redirecting: true,
    });

    render(
      <RequireForgeName>
        <div>Workspace shell</div>
      </RequireForgeName>,
    );

    expect(screen.queryByText("Workspace shell")).not.toBeInTheDocument();
    expect(document.querySelector('[aria-busy="true"]')).not.toBeNull();
  });

  it("renders children once the gate is resolved", () => {
    useForgeAccountProfileMock.mockReturnValue({
      loading: false,
      redirecting: false,
    });

    render(
      <RequireForgeName>
        <div>Workspace shell</div>
      </RequireForgeName>,
    );

    expect(screen.getByText("Workspace shell")).toBeInTheDocument();
  });
});
