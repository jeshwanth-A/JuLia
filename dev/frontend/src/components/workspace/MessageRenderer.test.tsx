import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MessageRenderer } from "./MessageRenderer";

describe("MessageRenderer", () => {
  const assistantMessage = {
    id: "msg-1",
    role: "assistant",
    text: "hi",
    createdAt: new Date().toISOString(),
  } as const;

  it("hides governed task graph progress by default", () => {
    render(
      <MessageRenderer
        message={assistantMessage}
        parts={[]}
        annotations={[
          {
            graph_id: "graph.123",
            nodes: [
              { node_id: "node.merge", status: "done" },
              { node_id: "node.work_item_update", status: "done" },
            ],
          },
        ]}
      />,
    );

    expect(screen.queryByText(/Governed Execution/i)).not.toBeInTheDocument();
  });

  it("shows governed task graph progress when enabled", () => {
    render(
      <MessageRenderer
        message={assistantMessage}
        parts={[]}
        annotations={[
          {
            graph_id: "graph.123",
            nodes: [
              { node_id: "node.merge", status: "done" },
              { node_id: "node.work_item_update", status: "done" },
            ],
          },
        ]}
        showGovernedProgress
      />,
    );

    expect(screen.getByText(/Governed Execution/i)).toBeInTheDocument();
    expect(screen.getByText("node.merge")).toBeInTheDocument();
  });

  it("hides synthetic internal reminder and tool-trace text parts", () => {
    render(
      <MessageRenderer
        message={assistantMessage}
        parts={[
          {
            id: "part-hidden-reminder",
            type: "text",
            text: "<system-reminder>hidden</system-reminder>",
            synthetic: true,
          } as const,
          {
            id: "part-hidden-trace",
            type: "text",
            text: 'Called the Read tool with the following input: {"filePath":"C:/demo.txt"}',
            synthetic: true,
          } as const,
          {
            id: "part-visible",
            type: "text",
            text: "Visible Forge reply.",
          } as const,
        ]}
      />,
    );

    expect(screen.getByText("Visible Forge reply.")).toBeInTheDocument();
    expect(screen.queryByText(/system-reminder/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Called the Read tool/i)).not.toBeInTheDocument();
  });
});
