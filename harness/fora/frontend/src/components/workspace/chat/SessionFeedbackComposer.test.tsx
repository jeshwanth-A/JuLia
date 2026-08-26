import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SessionFeedbackComposer } from "./SessionFeedbackComposer";

describe("SessionFeedbackComposer", () => {
  it("submits the trimmed note", () => {
    const onSubmit = vi.fn();
    render(
      <SessionFeedbackComposer
        submitting={false}
        onCancel={() => undefined}
        onSubmit={onSubmit}
      />,
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Feedback note" }), {
      target: { value: "  Chat froze after Enter.  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    expect(onSubmit).toHaveBeenCalledWith("Chat froze after Enter.");
  });

  it("does not submit a blank note", () => {
    const onSubmit = vi.fn();
    render(
      <SessionFeedbackComposer
        submitting={false}
        onCancel={() => undefined}
        onSubmit={onSubmit}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("cancels the composer", () => {
    const onCancel = vi.fn();
    render(
      <SessionFeedbackComposer
        submitting={false}
        onCancel={onCancel}
        onSubmit={() => undefined}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
