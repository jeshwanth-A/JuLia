import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DrawModal } from "./DrawModal";
import type { DrawTarget } from "../WorkspaceEventContexts";
import type { DrawTab, DrawTool } from "./useDrawModal";

function renderDrawModal(drawTarget: DrawTarget, overrides = {}) {
  const attachDrawToQuery = vi.fn();
  const saveDrawToFiles = vi.fn();
  const clearDrawCanvas = vi.fn();
  const onClose = vi.fn();
  const onSelectTab = vi.fn();
  const onAddTab = vi.fn();
  const onCloseTab = vi.fn();
  const onTogglePinTab = vi.fn();
  const setActiveTool = vi.fn();
  const setStrokeColor = vi.fn();
  const setStrokeWidth = vi.fn();

  render(
    <DrawModal
      onClose={onClose}
      drawTarget={drawTarget}
      drawModalRef={React.createRef<HTMLDivElement>()}
      drawCloseButtonRef={React.createRef<HTMLButtonElement>()}
      drawCanvasRef={React.createRef<HTMLCanvasElement>()}
      clearDrawCanvas={clearDrawCanvas}
      attachDrawToQuery={attachDrawToQuery}
      saveDrawToFiles={saveDrawToFiles}
      drawingRef={{ current: false }}
      drawLastPointRef={{ current: null }}
      drawLine={vi.fn()}
      onSelectTab={onSelectTab}
      onAddTab={onAddTab}
      onCloseTab={onCloseTab}
      onTogglePinTab={onTogglePinTab}
      setActiveTool={setActiveTool}
      setStrokeColor={setStrokeColor}
      setStrokeWidth={setStrokeWidth}
      {...overrides}
    />,
  );
  return {
    attachDrawToQuery,
    saveDrawToFiles,
    clearDrawCanvas,
    onClose,
    onSelectTab,
    onAddTab,
    onCloseTab,
    onTogglePinTab,
    setActiveTool,
    setStrokeColor,
    setStrokeWidth,
  };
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

  it("renders shapes and drawing tool buttons", () => {
    const { setActiveTool } = renderDrawModal("query");

    const penBtn = screen.getByRole("button", { name: "Pen tool" });
    const squareBtn = screen.getByRole("button", { name: "Square / Rectangle tool" });
    const circleBtn = screen.getByRole("button", { name: "Circle / Ellipse tool" });
    const lineBtn = screen.getByRole("button", { name: "Line tool" });
    const arrowBtn = screen.getByRole("button", { name: "Arrow tool" });
    const eraserBtn = screen.getByRole("button", { name: "Eraser tool" });

    expect(penBtn).toBeInTheDocument();
    expect(squareBtn).toBeInTheDocument();
    expect(circleBtn).toBeInTheDocument();
    expect(lineBtn).toBeInTheDocument();
    expect(arrowBtn).toBeInTheDocument();
    expect(eraserBtn).toBeInTheDocument();

    fireEvent.click(squareBtn);
    expect(setActiveTool).toHaveBeenCalledWith("rectangle");

    fireEvent.click(circleBtn);
    expect(setActiveTool).toHaveBeenCalledWith("circle");

    fireEvent.click(arrowBtn);
    expect(setActiveTool).toHaveBeenCalledWith("arrow");

    fireEvent.click(lineBtn);
    expect(setActiveTool).toHaveBeenCalledWith("line");

    fireEvent.click(eraserBtn);
    expect(setActiveTool).toHaveBeenCalledWith("eraser");
  });

  it("renders color swatches and stroke width buttons", () => {
    const { setStrokeColor, setStrokeWidth } = renderDrawModal("query");

    const redColorBtn = screen.getByRole("button", { name: "Color Red" });
    expect(redColorBtn).toBeInTheDocument();
    fireEvent.click(redColorBtn);
    expect(setStrokeColor).toHaveBeenCalledWith("#ef4444");

    const thickBtn = screen.getByRole("button", { name: "Stroke Thick" });
    expect(thickBtn).toBeInTheDocument();
    fireEvent.click(thickBtn);
    expect(setStrokeWidth).toHaveBeenCalledWith(8);
  });

  it("handles Clear now button click", () => {
    const { clearDrawCanvas } = renderDrawModal("query");

    const clearBtn = screen.getByRole("button", { name: "Clear canvas" });
    expect(clearBtn).toBeInTheDocument();
    expect(clearBtn).toHaveTextContent("Clear now");

    fireEvent.click(clearBtn);
    expect(clearDrawCanvas).toHaveBeenCalledTimes(1);
  });

  it("renders multiple tabs and handles tab switching and adding", () => {
    const tabs: DrawTab[] = [
      { id: "tab-1", name: "Tab 1", imageDataUrl: null, isPinned: false },
      { id: "tab-2", name: "Tab 2", imageDataUrl: null, isPinned: false },
    ];
    const { onSelectTab, onAddTab, onCloseTab } = renderDrawModal("query", {
      tabs,
      activeTabId: "tab-1",
    });

    expect(screen.getByText("Tab 1")).toBeInTheDocument();
    expect(screen.getByText("Tab 2")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Tab 2"));
    expect(onSelectTab).toHaveBeenCalledWith("tab-2");

    const addTabBtn = screen.getByRole("button", { name: "Add new tab" });
    fireEvent.click(addTabBtn);
    expect(onAddTab).toHaveBeenCalledTimes(1);

    const closeTab2Btn = screen.getByRole("button", { name: "Close Tab 2" });
    fireEvent.click(closeTab2Btn);
    expect(onCloseTab).toHaveBeenCalledWith("tab-2");
  });

  it("supports pinned tabs and protects pinned tabs from closing", () => {
    const tabs: DrawTab[] = [
      { id: "tab-1", name: "Tab 1", imageDataUrl: null, isPinned: true },
      { id: "tab-2", name: "Tab 2", imageDataUrl: null, isPinned: false },
    ];
    const { onTogglePinTab } = renderDrawModal("query", {
      tabs,
      activeTabId: "tab-1",
    });

    // Pinned Tab 1 has unpin button and no close button
    expect(screen.getByRole("button", { name: "Unpin tab" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Close Tab 1" })).not.toBeInTheDocument();

    // Unpinned Tab 2 has pin button and close button
    expect(screen.getByRole("button", { name: "Pin tab" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Close Tab 2" })).toBeInTheDocument();

    // Toggling pin on Tab 1 calls onTogglePinTab
    fireEvent.click(screen.getByRole("button", { name: "Unpin tab" }));
    expect(onTogglePinTab).toHaveBeenCalledWith("tab-1");
  });

  it("filters by project, focus, and session and can attach selected tabs", () => {
    const onFilterProject = vi.fn();
    const onFilterFocus = vi.fn();
    const onFilterSession = vi.fn();
    const onToggleSelectTab = vi.fn();
    const tabs: DrawTab[] = [
      {
        id: "tab-1",
        name: "Tab 1",
        imageDataUrl: null,
        isPinned: false,
        scope: "session",
        selected: true,
      },
      {
        id: "tab-2",
        name: "Tab 2",
        imageDataUrl: null,
        isPinned: false,
        scope: "project",
        selected: true,
      },
    ];
    const { attachDrawToQuery } = renderDrawModal("query", {
      tabs,
      visibleTabs: tabs,
      activeTabId: "tab-1",
      filter: { projectId: "all", focusId: "all", sessionId: "all" },
      onFilterProject,
      onFilterFocus,
      onFilterSession,
      onToggleSelectTab,
      projects: [{ id: "proj-a", user_id: "u", name: "Alpha", parameters: {}, state: {}, created_at: "", updated_at: "" }],
      focuses: [{
        id: "focus-1",
        project_id: "proj-a",
        owner_user_id: "u",
        name: "Now",
        instructions: "",
        auto_update_instructions: false,
        is_active: true,
        metadata: {},
        created_at: "",
        updated_at: "",
      }],
      sessions: [{ id: "ses-1", title: "Chat 1" }],
    });

    fireEvent.change(screen.getByLabelText("Filter drawings by project"), { target: { value: "proj-a" } });
    expect(onFilterProject).toHaveBeenCalledWith("proj-a");
    fireEvent.change(screen.getByLabelText("Filter drawings by focus"), { target: { value: "focus-1" } });
    expect(onFilterFocus).toHaveBeenCalledWith("focus-1");
    fireEvent.change(screen.getByLabelText("Filter drawings by session"), { target: { value: "ses-1" } });
    expect(onFilterSession).toHaveBeenCalledWith("ses-1");

    fireEvent.click(screen.getByLabelText("Attach Tab 2"));
    expect(onToggleSelectTab).toHaveBeenCalledWith("tab-2");

    expect(screen.getByRole("button", { name: "Attach 2 to Query" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Attach 2 to Query" }));
    expect(attachDrawToQuery).toHaveBeenCalledTimes(1);
  });
});
