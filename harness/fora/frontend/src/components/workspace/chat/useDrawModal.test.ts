import { renderHook, act } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { useDrawModal } from "./useDrawModal";

describe("useDrawModal hook", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("initializes with default tab and tool settings", () => {
    const { result } = renderHook(() => useDrawModal());

    expect(result.current.showDrawModal).toBe(false);
    expect(result.current.drawTarget).toBe("query");
    expect(result.current.tabs).toHaveLength(1);
    expect(result.current.tabs[0].name).toBe("Tab 1");
    expect(result.current.tabs[0].isPinned).toBe(false);
    expect(result.current.activeTabId).toBe("tab-1");
    expect(result.current.activeTool).toBe("pen");
    expect(result.current.strokeColor).toBe("#ffffff");
    expect(result.current.strokeWidth).toBe(3);
  });

  it("opens and closes modal while preserving tabs state", () => {
    const { result } = renderHook(() => useDrawModal());

    act(() => {
      result.current.openDrawModal("query");
    });
    expect(result.current.showDrawModal).toBe(true);
    expect(result.current.drawTarget).toBe("query");

    // Add a tab and pin it
    act(() => {
      result.current.addTab();
    });
    expect(result.current.tabs).toHaveLength(2);
    const secondTabId = result.current.tabs[1].id;

    act(() => {
      result.current.togglePinTab(secondTabId);
    });
    expect(result.current.tabs[1].isPinned).toBe(true);

    // Close modal without clearing
    act(() => {
      result.current.closeDrawModal();
    });
    expect(result.current.showDrawModal).toBe(false);

    // Reopen modal - tabs and pinned status are preserved
    act(() => {
      result.current.openDrawModal("files");
    });
    expect(result.current.showDrawModal).toBe(true);
    expect(result.current.drawTarget).toBe("files");
    expect(result.current.tabs).toHaveLength(2);
    expect(result.current.tabs[1].isPinned).toBe(true);
  });

  it("handles tab addition, selection, closing, and pin protection", () => {
    const { result } = renderHook(() => useDrawModal());

    // Add Tab 2
    act(() => {
      result.current.addTab();
    });
    expect(result.current.tabs).toHaveLength(2);
    const tab2Id = result.current.tabs[1].id;
    expect(result.current.activeTabId).toBe(tab2Id);

    // Switch back to Tab 1
    act(() => {
      result.current.selectTab("tab-1");
    });
    expect(result.current.activeTabId).toBe("tab-1");

    // Pin Tab 1
    act(() => {
      result.current.togglePinTab("tab-1");
    });
    expect(result.current.tabs[0].isPinned).toBe(true);

    // Attempt to close pinned Tab 1 (should be blocked)
    act(() => {
      result.current.closeTab("tab-1");
    });
    expect(result.current.tabs).toHaveLength(2);

    // Close unpinned Tab 2
    act(() => {
      result.current.closeTab(tab2Id);
    });
    expect(result.current.tabs).toHaveLength(1);
    expect(result.current.tabs[0].id).toBe("tab-1");
  });

  it("exposes all-capable project/focus/session filters", () => {
    const { result } = renderHook(() => useDrawModal());

    expect(result.current.filter.projectId).toBe("all");
    expect(result.current.filter.focusId).toBe("all");
    expect(result.current.filter.sessionId).toBe("all");

    act(() => {
      result.current.setFilterProject("proj-a");
    });
    expect(result.current.filter.projectId).toBe("proj-a");
    expect(result.current.filter.focusId).toBe("all");

    act(() => {
      result.current.setFilterFocus("focus-1");
    });
    expect(result.current.filter.focusId).toBe("focus-1");
    expect(result.current.filter.sessionId).toBe("all");
  });

  it("updates drawing tools, stroke colors, and stroke widths", () => {
    const { result } = renderHook(() => useDrawModal());

    act(() => {
      result.current.setActiveTool("rectangle");
      result.current.setStrokeColor("#ef4444");
      result.current.setStrokeWidth(8);
    });

    expect(result.current.activeTool).toBe("rectangle");
    expect(result.current.strokeColor).toBe("#ef4444");
    expect(result.current.strokeWidth).toBe(8);
  });
});
