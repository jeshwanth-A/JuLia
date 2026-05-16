import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DrawModal } from "./DrawModal";
import type { DrawTarget } from "../WorkspaceEventContexts";

function renderDrawModal(drawTarget: DrawTarget) {
  const attachDrawToQuery = vi.fn();
  const saveDrawToFiles = vi.fn();
  render(
    <DrawModal
      onClose={vi.fn()}
      drawTarget={drawTarget}
      drawModalRef={React.createRef<HTMLDivElement>()}
      drawCloseButtonRef={React.createRef<HTMLButtonElement>()}
      drawCanvasRef={React.createRef<HTMLCanvasElement>()}
      clearDrawCanvas={vi.fn()}
      attachDrawToQuery={attachDrawToQuery}
      saveDrawToFiles={saveDrawToFiles}
      drawingRef={{ current: false }}
      drawLastPointRef={{ current: null }}
      drawLine={vi.fn()}
    />,
  );
  return { attachDrawToQuery, saveDrawToFiles };
}

describe("DrawModal", () => {
  it("uses Attach to Query for the query composer draw action", () => {
    const { attachDrawToQuery, saveDrawToFiles } = renderDrawModal("query");

    expect(screen.getByRole("button", { name: "Attach to Query" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save to Files" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Attach to Query" }));

    expect(attachDrawToQuery).toHaveBeenCalledTimes(1);
    expect(saveDrawToFiles).not.toHaveBeenCalled();
  });

  it("uses Save to Files for the Files panel draw action", () => {
    const { attachDrawToQuery, saveDrawToFiles } = renderDrawModal("files");

    expect(screen.getByRole("button", { name: "Save to Files" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Attach to Query" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save to Files" }));

    expect(saveDrawToFiles).toHaveBeenCalledTimes(1);
    expect(attachDrawToQuery).not.toHaveBeenCalled();
  });
});
