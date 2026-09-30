import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { WorkViewOverlay } from "./WorkViewOverlay";
import { normalizeLetterRuntime } from "./letterRuntime";

const runtime = normalizeLetterRuntime({
  status: "running",
  mode: "multi",
  nodes: [
    { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
    {
      id: "n0",
      role: "node",
      heading: "n0",
      status: "running",
      boss_id: "U0",
      model_token: "cp/grok-4.6",
      tokens: 150,
      input_tokens: 100,
      output_tokens: 50,
    },
    {
      id: "n0.0",
      role: "node",
      heading: "Frontend",
      status: "done",
      boss_id: "n0",
      model_token: "cp/gemini-3.7-flash-high",
      tokens: 50,
      input_tokens: 40,
      output_tokens: 10,
    },
  ],
  mail: [{ from: "n0", to: "U0", text: "need a file" }],
  activations: [
    { from: "U0", op: "letter", to: "n0", text: "build a site" },
    { from: "n0", op: "create", to: "n0.0", text: "Frontend" },
  ],
});

describe("WorkViewOverlay", () => {
  it("shows an empty state when there is no runtime", () => {
    render(<WorkViewOverlay onClose={() => undefined} open runtime={normalizeLetterRuntime(null)} />);
    expect(screen.getByText("No work tree yet")).toBeInTheDocument();
  });

  it("selects a node and shows its mail", () => {
    render(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    expect(screen.getByRole("region", { name: "Work tree" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Events" })).toBeInTheDocument();
    expect(screen.getByText("build a site")).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Node detail" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "n0" }));
    expect(screen.getByRole("dialog", { name: "Node detail" })).toBeInTheDocument();
    expect(screen.getByText("need a file")).toBeInTheDocument();
  });

  it("closes node detail with Escape without closing view work", () => {
    const onClose = vi.fn();
    render(<WorkViewOverlay onClose={onClose} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: "n0" }));
    expect(screen.getByRole("dialog", { name: "Node detail" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Node detail" })).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("closes on the close button", () => {
    const onClose = vi.fn();
    render(<WorkViewOverlay onClose={onClose} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: "Close view work" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("closes when the backdrop is clicked", () => {
    const onClose = vi.fn();
    render(<WorkViewOverlay onClose={onClose} open runtime={runtime} />);
    fireEvent.click(document.querySelector("[data-overlay-backdrop]") as Element);
    expect(onClose).toHaveBeenCalled();
  });

  it("shows node token share and a token usage pane", () => {
    render(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    expect(screen.getByText("150 · 75%")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "token usage" }));
    expect(screen.getByRole("region", { name: "Token usage" })).toBeInTheDocument();
    expect(screen.getByText("200 tokens in this tree")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "nodes" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "models" })).toBeInTheDocument();
    expect(screen.getAllByText("150 · 75%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("grok-4.6").length).toBeGreaterThan(0);
    expect(screen.getAllByText("gemini-3.7-flash-high").length).toBeGreaterThan(0);
    fireEvent.click(
      within(screen.getByRole("region", { name: "Token usage" })).getByRole("button", {
        name: (accessible) => /^n0(\s|$)/.test(accessible.trim()),
      }),
    );
    const detail = screen.getByRole("dialog", { name: "Node detail" });
    expect(detail).toHaveTextContent("150 · 75%");
    expect(detail).toHaveTextContent("input");
    expect(detail).toHaveTextContent("output");
  });

  it("opens on token usage when asked", () => {
    render(<WorkViewOverlay initialPane="usage" onClose={() => undefined} open runtime={runtime} />);
    expect(screen.getByRole("region", { name: "Token usage" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Work tree" })).toBeNull();
  });

  it("does not print 0% for old trees with no recorded usage", () => {
    const old = normalizeLetterRuntime({
      status: "done",
      mode: "multi",
      nodes: [
        { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
        { id: "n0", role: "node", heading: "n0", status: "done", boss_id: "U0" },
      ],
    });
    render(<WorkViewOverlay initialPane="usage" onClose={() => undefined} open runtime={old} />);
    expect(screen.queryByText("0 · 0%")).toBeNull();
    expect(screen.getByText(/No recorded token usage/)).toBeInTheDocument();
  });

  it("resets selected node when runtime nodes change", () => {
    const { rerender } = render(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: "n0" }));
    expect(screen.getByRole("dialog", { name: "Node detail" })).toBeInTheDocument();

    const newRuntime = normalizeLetterRuntime({
      status: "running",
      mode: "single",
      nodes: [
        { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
        { id: "node-x", role: "node", heading: "node-x", status: "running", boss_id: "U0" },
      ],
    });
    rerender(<WorkViewOverlay onClose={() => undefined} open runtime={newRuntime} />);
    expect(screen.queryByRole("dialog", { name: "Node detail" })).toBeNull();
  });

  it("resets selected node when overlay is closed and reopened", () => {
    const { rerender } = render(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    fireEvent.click(screen.getByRole("button", { name: "n0" }));
    expect(screen.getByRole("dialog", { name: "Node detail" })).toBeInTheDocument();

    rerender(<WorkViewOverlay onClose={() => undefined} open={false} runtime={runtime} />);
    rerender(<WorkViewOverlay onClose={() => undefined} open runtime={runtime} />);
    expect(screen.queryByRole("dialog", { name: "Node detail" })).toBeNull();
  });
});
