import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useChatKeyboardNav } from "./useChatKeyboardNav";
import type { Message } from "@/types/opencode";

function KeyboardNavHarness() {
  const { scrollContainerRef } = useChatKeyboardNav([{ id: "msg-1" } as Message]);

  return <div data-testid="scroll-target" ref={scrollContainerRef as React.RefObject<HTMLDivElement>} />;
}

describe("useChatKeyboardNav", () => {
  it("scrolls the transcript on PageDown and PageUp", () => {
    render(<KeyboardNavHarness />);

    const scrollTarget = screen.getByTestId("scroll-target");
    const scrollBy = vi.fn();
    Object.defineProperty(scrollTarget, "clientHeight", {
      configurable: true,
      value: 400,
    });
    Object.defineProperty(scrollTarget, "scrollBy", {
      configurable: true,
      value: scrollBy,
    });

    fireEvent.keyDown(window, { key: "PageDown" });
    fireEvent.keyDown(window, { key: "PageUp" });

    expect(scrollBy).toHaveBeenNthCalledWith(1, {
      top: 360,
      behavior: "smooth",
    });
    expect(scrollBy).toHaveBeenNthCalledWith(2, {
      top: -360,
      behavior: "smooth",
    });
  });

  it("does not steal PageDown from active text inputs", () => {
    render(
      <>
        <input data-testid="input" />
        <KeyboardNavHarness />
      </>,
    );

    const input = screen.getByTestId("input");
    const scrollTarget = screen.getByTestId("scroll-target");
    const scrollBy = vi.fn();
    Object.defineProperty(scrollTarget, "clientHeight", {
      configurable: true,
      value: 400,
    });
    Object.defineProperty(scrollTarget, "scrollBy", {
      configurable: true,
      value: scrollBy,
    });

    input.focus();
    fireEvent.keyDown(window, { key: "PageDown" });

    expect(scrollBy).not.toHaveBeenCalled();
  });
});
