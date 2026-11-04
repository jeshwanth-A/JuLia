import { describe, expect, it } from "vitest";

import { letterEdgePath, layoutLetterTree } from "./letterTreeLayout";
import { normalizeLetterRuntime } from "./letterRuntime";

const runtime = normalizeLetterRuntime({
  nodes: [
    { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
    { id: "n0", role: "node", heading: "n0", status: "done", boss_id: "U0" },
    { id: "n0.0", role: "node", heading: "Frontend", status: "done", boss_id: "n0" },
    { id: "n0.1", role: "node", heading: "Backend", status: "waiting", boss_id: "n0" },
    { id: "n0.0.0", role: "node", heading: "HTML", status: "done", boss_id: "n0.0" },
    { id: "n0.0.1", role: "node", heading: "CSS", status: "done", boss_id: "n0.0" },
  ],
});

describe("layoutLetterTree", () => {
  it("places children under their boss and spreads siblings", () => {
    const layout = layoutLetterTree(runtime.nodes, 960, 640);
    const byId = Object.fromEntries(layout.nodes.map((node) => [node.id, node]));
    expect(Object.keys(byId).sort()).toEqual(["U0", "n0", "n0.0", "n0.0.0", "n0.0.1", "n0.1"]);
    expect(byId.n0.y).toBeGreaterThan(byId.U0.y);
    expect(byId["n0.0"].y).toBeGreaterThan(byId.n0.y);
    expect(byId["n0.1"].y).toBe(byId["n0.0"].y);
    expect(byId["n0.1"].x).toBeGreaterThan(byId["n0.0"].x);
    expect(byId["n0.0.0"].y).toBeGreaterThan(byId["n0.0"].y);
    expect(layout.edges).toEqual(
      expect.arrayContaining([
        { from: "U0", to: "n0" },
        { from: "n0", to: "n0.0" },
        { from: "n0", to: "n0.1" },
        { from: "n0.0", to: "n0.0.0" },
        { from: "n0.0", to: "n0.0.1" },
      ]),
    );
  });

  it("centers a lone child under its parent", () => {
    const layout = layoutLetterTree(
      [
        { id: "n0", role: "node", heading: "n0", status: "running", summary: "", boss_id: null },
        { id: "n0.0", role: "node", heading: "Build", status: "idle", summary: "", boss_id: "n0" },
      ],
      960,
      640,
    );
    const byId = Object.fromEntries(layout.nodes.map((node) => [node.id, node]));
    const parentMid = byId.n0.x + byId.n0.w / 2;
    const childMid = byId["n0.0"].x + byId["n0.0"].w / 2;
    expect(Math.abs(parentMid - childMid)).toBeLessThan(2);
  });

  it("builds an elbow path between parent and child", () => {
    const path = letterEdgePath({ x: 0, y: 0, w: 100, h: 40 }, { x: 50, y: 80, w: 100, h: 40 });
    expect(path).toBe("M50 40 L50 60 L100 60 L100 80");
  });
});
