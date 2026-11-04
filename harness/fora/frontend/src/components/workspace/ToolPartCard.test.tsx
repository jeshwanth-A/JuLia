import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { ToolPartCard, type ToolPartCardProps } from "./ToolPartCard";

describe("ToolPartCard", () => {
  it("renders list_dir with structured tree and entry counts", () => {
    const part = {
      id: "part-tool-1",
      sessionID: "session-1",
      messageID: "msg-1",
      type: "tool" as const,
      tool: "list_dir",
      callID: "call-1",
      state: {
        status: "completed",
        title: "list_dir",
        metadata: {},
        time: { start: 1, end: 2 },
        input: { path: "src", depth: 2 },
        output: {
          path: "/workspace/src",
          entries: [
            { name: "components", type: "dir", path: "/workspace/src/components", size_bytes: 0, depth: 1 },
            { name: "index.ts", type: "file", path: "/workspace/src/index.ts", size_bytes: 1024, size_formatted: "1.0 KB", depth: 1 },
          ],
          tree: "src\n├── components/\n└── index.ts (1.0 KB)",
          count: 2,
          dirs_count: 1,
          files_count: 1,
        },
      },
    };

    // Fora's list_dir delivers a structured object as output; the SDK type only
    // models string output, so cast to the prop type the card really accepts.
    render(<ToolPartCard part={part as unknown as ToolPartCardProps["part"]} />);

    // Click to expand
    fireEvent.click(screen.getByText("list_dir"));

    // Should show summary and counts
    expect(screen.getByText("1 dirs, 1 files")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Tree/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /List \(2\)/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /JSON/i })).toBeInTheDocument();

    // Default is tree mode
    expect(screen.getByText(/components\//)).toBeInTheDocument();

    // Switch to list mode
    fireEvent.click(screen.getByRole("button", { name: /List \(2\)/i }));
    expect(screen.getByText("1.0 KB")).toBeInTheDocument();
  });
});
