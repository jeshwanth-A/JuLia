import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ResponseInteractionView } from "./ResponseInteractionView";
import type { ResponseInteractionCanvas } from "@/types/interaction";

describe("ResponseInteractionView", () => {
  it("shows Use my selections only after the user edits the recommended state and resets on canvas changes", () => {
    const onSubmit = vi.fn();
    const canvas: ResponseInteractionCanvas = {
      canvas_id: "canvas.dirty",
      session_id: "session.dirty",
      turn_id: "turn.dirty",
      title: "Approve tools for this step",
      blocks: [
        {
          block_id: "tools",
          block_type: "choice_group",
          label: "Tools",
          state_key: "selected_tool_ids",
          mode: "multi",
          value: ["alpha"],
          options: [
            { option_id: "alpha", label: "alpha" },
            { option_id: "beta", label: "beta" },
          ],
        },
      ],
      actions: [
        {
          action_id: "action.recommend",
          label: "Go with Forge's picks",
          action_type: "submit_with_recommendations",
        },
        {
          action_id: "action.continue",
          label: "Use my selections",
          action_type: "continue_with_selection",
        },
      ],
      state: { selected_tool_ids: ["alpha"] },
      recommended_state: { selected_tool_ids: ["alpha"] },
    };

    const { rerender } = render(<ResponseInteractionView canvas={canvas} onSubmit={onSubmit} />);

    expect(screen.queryByRole("button", { name: "Use my selections" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "beta" }));

    expect(screen.getByRole("button", { name: "Use my selections" })).toBeInTheDocument();

    rerender(
      <ResponseInteractionView
        canvas={{
          ...canvas,
          canvas_id: "canvas.dirty.next",
          updated_at: "2026-03-31T00:01:00.000Z",
        }}
        onSubmit={onSubmit}
      />,
    );

    expect(screen.queryByRole("button", { name: "Use my selections" })).not.toBeInTheDocument();
  });

  it("toggles canonical multi-select choice groups as array state", () => {
    const onSubmit = vi.fn();
    const canvas: ResponseInteractionCanvas = {
      canvas_id: "canvas.phase7",
      session_id: "session.phase7",
      turn_id: "turn.phase7",
      blocks: [
        {
          block_id: "tools",
          block_type: "choice_group",
          label: "Tools",
          state_key: "selected_tool_ids",
          mode: "multi",
          value: ["alpha"],
          options: [
            { option_id: "alpha", label: "alpha" },
            { option_id: "beta", label: "beta" },
          ],
        },
      ],
      actions: [
        {
          action_id: "action.continue",
          label: "Continue",
          action_type: "continue_with_selection",
        },
      ],
      state: { selected_tool_ids: ["alpha"] },
    };

    render(<ResponseInteractionView canvas={canvas} onSubmit={onSubmit} />);

    fireEvent.click(screen.getByRole("button", { name: "beta" }));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ action_id: "action.continue" }),
      expect.objectContaining({ selected_tool_ids: ["alpha", "beta"] }),
    );
  });

  it("submits the recommended baseline when proceeding with agent recommendations", () => {
    const onSubmit = vi.fn();
    const canvas: ResponseInteractionCanvas = {
      canvas_id: "canvas.recommend",
      session_id: "session.recommend",
      turn_id: "turn.recommend",
      title: "Quick check before continuing",
      blocks: [
        {
          block_id: "tools",
          block_type: "choice_group",
          label: "Tools",
          state_key: "selected_tool_ids",
          mode: "multi",
          value: ["alpha"],
          options: [
            { option_id: "alpha", label: "alpha" },
            { option_id: "beta", label: "beta" },
          ],
        },
      ],
      actions: [
        {
          action_id: "action.recommend",
          label: "Go with Forge's picks",
          action_type: "submit_with_recommendations",
        },
        {
          action_id: "action.continue",
          label: "Use my selections",
          action_type: "continue_with_selection",
        },
      ],
      state: { selected_tool_ids: ["alpha"] },
      recommended_state: { selected_tool_ids: ["alpha"] },
    };

    render(<ResponseInteractionView canvas={canvas} onSubmit={onSubmit} />);

    fireEvent.click(screen.getByRole("button", { name: "beta" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Go with Forge's picks" }),
    );

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ action_id: "action.recommend" }),
      expect.objectContaining({ selected_tool_ids: ["alpha"] }),
    );
  });

  it("counts workspace preview refs from canonical media payloads", () => {
    const canvas: ResponseInteractionCanvas = {
      canvas_id: "canvas.preview",
      blocks: [
        {
          block_id: "preview.view",
          block_type: "workspace_preview",
          label: "Workspace Preview",
          media: {
            saved_view_refs: ["view.one"],
            viewport_preview_refs: ["viewport.one", "viewport.two"],
          },
        },
      ],
      actions: [],
      state: {},
    };

    render(<ResponseInteractionView canvas={canvas} />);

    expect(screen.getByText("3 refs")).toBeInTheDocument();
  });

  it("does not render hidden reminder text from the interaction canvas", () => {
    const canvas: ResponseInteractionCanvas = {
      canvas_id: "canvas.hidden",
      session_id: "session.hidden",
      turn_id: "turn.hidden",
      title: "<system-reminder>Plan Mode</system-reminder>",
      subtitle: 'Called the Read tool with the following input: {"filePath":"C:/demo.txt"}',
      blocks: [
        {
          block_id: "text.hidden",
          block_type: "text_block",
          label: "<system-reminder>hidden</system-reminder>",
          description: 'Called the Read tool with the following input: {"filePath":"C:/demo.txt"}',
          content: "Safe visible text.",
        },
      ],
      actions: [
        {
          action_id: "action.hidden",
          label: '<system-reminder>Apply</system-reminder>',
          action_type: "continue_with_selection",
        },
      ],
      state: {},
    };

    render(<ResponseInteractionView canvas={canvas} />);

    expect(screen.getByText("Safe visible text.")).toBeInTheDocument();
    expect(screen.queryByText(/Plan Mode/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Called the Read tool/i)).not.toBeInTheDocument();
  });
});
