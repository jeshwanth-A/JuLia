import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const setAboutOverlayOpenMock = vi.hoisted(() => vi.fn());

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: {
      aboutOverlayOpen: true,
    },
    setAboutOverlayOpen: setAboutOverlayOpenMock,
  }),
}));

import { AboutOverlay } from "./AboutOverlay";

describe("AboutOverlay", () => {
  it("renders the Forgefora licensing attribution", () => {
    render(<AboutOverlay />);

    expect(screen.getByRole("dialog", { name: "About" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Licensing" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Forgefora includes an embedded engine surface under dev/engine derived from OpenCode, an MIT-licensed open-source project.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "See the root LICENSE file for the repository license text and dev/engine/LICENSE for the embedded engine attribution.",
      ),
    ).toBeInTheDocument();
  });

  it("closes the overlay from the header or the dimmed backdrop", () => {
    const { unmount } = render(<AboutOverlay />);
    fireEvent.click(screen.getByRole("button", { name: "Close about" }));
    expect(setAboutOverlayOpenMock).toHaveBeenCalledWith(false);
    unmount();
    setAboutOverlayOpenMock.mockClear();
    render(<AboutOverlay />);
    fireEvent.click(document.querySelector("[data-overlay-backdrop]") as Element);
    expect(setAboutOverlayOpenMock).toHaveBeenCalledWith(false);
  });
});
