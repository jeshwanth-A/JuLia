import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LetterTreeView } from "./LetterTreeView";
import { normalizeLetterRuntime } from "./letterRuntime";

const runtime = normalizeLetterRuntime({
  nodes: [
    { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
    {
      id: "G0",
      role: "god",
      heading: "God",
      status: "running",
      boss_id: "U0",
      summary: "split the work",
      model_token: "cp/grok-4.6",
      tokens: 80,
      input_tokens: 60,
      output_tokens: 20,
    },
    { id: "g0p0", role: "parent", heading: "Frontend", status: "done", boss_id: "G0" },
  ],
});

describe("LetterTreeView", () => {
  it("renders selectable cards in a work tree", () => {
    const onSelect = vi.fn();
    render(<LetterTreeView onSelect={onSelect} runtime={runtime} selectedId="U0" />);
    expect(screen.getByRole("region", { name: "Work tree" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /G0/ }));
    expect(onSelect).toHaveBeenCalledWith("G0");
    expect(screen.getByText("split the work")).toBeInTheDocument();
    const parent = screen.getByRole("button", { name: /G0/ });
    const child = screen.getByRole("button", { name: /g0p0/ });
    expect(Number.parseFloat(child.style.top)).toBeGreaterThan(Number.parseFloat(parent.style.top));
    expect(screen.getByText("80 · 100%")).toBeInTheDocument();
    // Verify SVG edge markers & flow animations
    expect(document.querySelector("#edgeArrowIdle")).toBeInTheDocument();
    expect(document.querySelector("#edgeArrowActive")).toBeInTheDocument();
    expect(document.querySelector(".letter-tree-view__flow-chevron")).toBeInTheDocument();
  });

  it("does not print 0% on trees that never recorded usage", () => {
    const old = normalizeLetterRuntime({
      nodes: [
        { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
        { id: "G0", role: "god", heading: "God", status: "done", boss_id: "U0" },
      ],
    });
    render(<LetterTreeView onSelect={() => undefined} runtime={old} selectedId={null} />);
    expect(screen.queryByText(/0%/)).toBeNull();
    expect(screen.queryByText(/0 · /)).toBeNull();
  });
});
