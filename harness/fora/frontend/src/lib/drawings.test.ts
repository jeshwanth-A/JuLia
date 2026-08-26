import { describe, expect, it } from "vitest";

import {
  DRAW_FILTER_ALL,
  drawingMatchesFilter,
  inferDrawScope,
  mentionDrawing,
  parseDrawingMention,
} from "./drawings";

describe("drawing helpers", () => {
  it("round-trips mention tokens", () => {
    expect(mentionDrawing("drw_abc")).toBe("draw:drw_abc");
    expect(parseDrawingMention("@draw:drw_abc")).toBe("drw_abc");
    expect(parseDrawingMention("notes.md")).toBeNull();
  });

  it("infers create scope from the three filters", () => {
    expect(inferDrawScope({ projectId: DRAW_FILTER_ALL, focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe("workspace");
    expect(inferDrawScope({ projectId: "p", focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe("project");
    expect(inferDrawScope({ projectId: "p", focusId: "f", sessionId: DRAW_FILTER_ALL })).toBe("focus");
    expect(inferDrawScope({ projectId: "p", focusId: "f", sessionId: "s" })).toBe("session");
  });

  it("filters workspace-all vs project vs session", () => {
    const workspace = { project_id: null, focus_id: null, session_id: null };
    const project = { project_id: "p1", focus_id: null, session_id: null };
    const session = { project_id: "p1", focus_id: "f1", session_id: "s1" };

    expect(drawingMatchesFilter(workspace, { projectId: DRAW_FILTER_ALL, focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe(true);
    expect(drawingMatchesFilter(workspace, { projectId: "p1", focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe(false);
    expect(drawingMatchesFilter(project, { projectId: "p1", focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe(true);
    expect(drawingMatchesFilter(session, { projectId: "p1", focusId: DRAW_FILTER_ALL, sessionId: DRAW_FILTER_ALL })).toBe(true);
    expect(drawingMatchesFilter(session, { projectId: "p1", focusId: DRAW_FILTER_ALL, sessionId: "s1" })).toBe(true);
    expect(drawingMatchesFilter(project, { projectId: "p1", focusId: DRAW_FILTER_ALL, sessionId: "s1" })).toBe(false);
  });
});
