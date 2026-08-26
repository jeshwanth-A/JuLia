import { describe, expect, it } from "vitest";

import { letterEdgePath, layoutLetterTree } from "./letterTreeLayout";
import { normalizeLetterRuntime } from "./letterRuntime";

const runtime = normalizeLetterRuntime({
  nodes: [
    { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
    { id: "G0", role: "god", heading: "God", status: "done", boss_id: "U0" },
    { id: "g0p0", role: "parent", heading: "Frontend", status: "done", boss_id: "G0" },
    { id: "g0p1", role: "parent", heading: "Backend", status: "waiting", boss_id: "G0" },
    { id: "g0p0c0", role: "child", heading: "HTML", status: "done", boss_id: "g0p0" },
    { id: "g0p0c1", role: "child", heading: "CSS", status: "done", boss_id: "g0p0" },
  ],
});

describe("layoutLetterTree", () => {
  it("places children under their boss and spreads siblings", () => {
    const layout = layoutLetterTree(runtime.nodes, 960, 640);
    const byId = Object.fromEntries(layout.nodes.map((node) => [node.id, node]));
    expect(Object.keys(byId).sort()).toEqual(["G0", "U0", "g0p0", "g0p0c0", "g0p0c1", "g0p1"]);
    expect(byId.G0.y).toBeGreaterThan(byId.U0.y);
    expect(byId.g0p0.y).toBeGreaterThan(byId.G0.y);
    expect(byId.g0p1.y).toBe(byId.g0p0.y);
    expect(byId.g0p1.x).toBeGreaterThan(byId.g0p0.x);
    expect(byId.g0p0c0.y).toBeGreaterThan(byId.g0p0.y);
    expect(layout.edges).toEqual(
      expect.arrayContaining([
        { from: "U0", to: "G0" },
        { from: "G0", to: "g0p0" },
        { from: "G0", to: "g0p1" },
        { from: "g0p0", to: "g0p0c0" },
        { from: "g0p0", to: "g0p0c1" },
      ]),
    );
  });

  it("centers a lone child under its parent", () => {
    const layout = layoutLetterTree(
      [
        { id: "G0", role: "god", heading: "God", status: "running", summary: "", boss_id: null },
        { id: "g0p0", role: "parent", heading: "Build", status: "idle", summary: "", boss_id: "G0" },
      ],
      960,
      640,
    );
    const byId = Object.fromEntries(layout.nodes.map((node) => [node.id, node]));
    const parentMid = byId.G0.x + byId.G0.w / 2;
    const childMid = byId.g0p0.x + byId.g0p0.w / 2;
    expect(Math.abs(parentMid - childMid)).toBeLessThan(2);
  });

  it("builds an elbow path between parent and child", () => {
    const path = letterEdgePath({ x: 0, y: 0, w: 100, h: 40 }, { x: 50, y: 80, w: 100, h: 40 });
    expect(path).toBe("M50 40 L50 60 L100 60 L100 80");
  });
});
