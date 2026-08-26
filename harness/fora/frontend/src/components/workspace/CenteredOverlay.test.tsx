import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CenteredOverlay } from "./CenteredOverlay";

describe("CenteredOverlay", () => {
  it("closes when the backdrop is clicked", () => {
    const onClose = vi.fn();
    render(
      <CenteredOverlay onClose={onClose} open title="Options">
        <p>Body</p>
      </CenteredOverlay>,
    );
    fireEvent.click(document.querySelector("[data-overlay-backdrop]") as Element);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not close when the panel is clicked", () => {
    const onClose = vi.fn();
    render(
      <CenteredOverlay onClose={onClose} open title="Options">
        <p>Body</p>
      </CenteredOverlay>,
    );
    fireEvent.click(screen.getByText("Body"));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("closes on Escape", () => {
    const onClose = vi.fn();
    render(
      <CenteredOverlay onClose={onClose} open title="Settings">
        <p>Body</p>
      </CenteredOverlay>,
    );
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
