import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SessionHeadingBar } from "./SessionHeadingBar";

describe("SessionHeadingBar", () => {
  it("commits a new title on Enter", () => {
    const onTitleCommit = vi.fn();
    render(
      <SessionHeadingBar
        title="Old heading"
        onExport={() => undefined}
        onFeedback={() => undefined}
        onViewWork={() => undefined}
        onTokenUsage={() => undefined}
        onTitleCommit={onTitleCommit}
      />,
    );
    const input = screen.getByRole("textbox", { name: "Session heading" });
    fireEvent.change(input, { target: { value: "Heading of the session" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onTitleCommit).toHaveBeenCalledWith("Heading of the session");
  });

  it("exports from the heading button", () => {
    const onExport = vi.fn();
    render(
      <SessionHeadingBar
        title="Demo"
        onExport={onExport}
        onFeedback={() => undefined}
        onViewWork={() => undefined}
        onTokenUsage={() => undefined}
        onTitleCommit={() => undefined}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "export" }));
    expect(onExport).toHaveBeenCalledTimes(1);
  });

  it("reports feedback from the heading button", () => {
    const onFeedback = vi.fn();
    render(
      <SessionHeadingBar
        title="Demo"
        onExport={() => undefined}
        onFeedback={onFeedback}
        onViewWork={() => undefined}
        onTokenUsage={() => undefined}
        onTitleCommit={() => undefined}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "feedback" }));
    expect(onFeedback).toHaveBeenCalledTimes(1);
  });

  it("puts view work next to export", () => {
    const onViewWork = vi.fn();
    render(
      <SessionHeadingBar
        title="Demo"
        onExport={() => undefined}
        onFeedback={() => undefined}
        onViewWork={onViewWork}
        onTokenUsage={() => undefined}
        onTitleCommit={() => undefined}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "view work" }));
    expect(onViewWork).toHaveBeenCalledTimes(1);
  });

  it("puts token usage next to view work", () => {
    const onTokenUsage = vi.fn();
    render(
      <SessionHeadingBar
        title="Demo"
        onExport={() => undefined}
        onFeedback={() => undefined}
        onViewWork={() => undefined}
        onTokenUsage={onTokenUsage}
        onTitleCommit={() => undefined}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "token usage" }));
    expect(onTokenUsage).toHaveBeenCalledTimes(1);
  });
});
