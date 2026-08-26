import { describe, expect, it } from "vitest";

import { decodeSessionDrag, placeSessionInOrder } from "./sessionDrag";

describe("sessionDrag", () => {
  it("decodes a session drag payload", () => {
    expect(decodeSessionDrag(JSON.stringify({ sessionId: "s-1", title: "Alpha" }))).toEqual({
      sessionId: "s-1",
      title: "Alpha",
    });
  });

  it("places a session before and after a target", () => {
    expect(placeSessionInOrder(["a", "b", "c"], "c", "a", "before")).toEqual(["c", "a", "b"]);
    expect(placeSessionInOrder(["a", "b", "c"], "a", "c", "after")).toEqual(["b", "c", "a"]);
    expect(placeSessionInOrder(["a", "b"], "x", null, "end")).toEqual(["a", "b", "x"]);
  });
});
