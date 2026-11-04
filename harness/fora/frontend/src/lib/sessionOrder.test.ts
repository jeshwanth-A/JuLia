import { describe, expect, it } from "vitest";
import { compareSessionsByUpdated, sessionUpdatedTime } from "./sessionOrder";

describe("session last-updated order", () => {
  it("prefers updates over creation and supports legacy ISO dates", () => {
    expect(sessionUpdatedTime({ id: "a", time: { updated: 3000, created: 1000 } })).toBe(3000);
    expect(sessionUpdatedTime({ id: "a", updatedAt: "1970-01-01T00:00:04Z", time: { created: 1000 } })).toBe(4000);
    expect(sessionUpdatedTime({ id: "a", updatedAt: "invalid", time: { created: 1000 } })).toBe(1000);
    expect(sessionUpdatedTime({ id: "a" })).toBe(0);
  });
  it("sorts numerically newest first with stable ties and missing dates last", () => {
    const sessions = [{ id: "missing" }, { id: "b", time: { updated: 9 } }, { id: "new", time: { updated: 100 } }, { id: "a", time: { updated: 9 } }];
    expect(sessions.sort(compareSessionsByUpdated).map((s) => s.id)).toEqual(["new", "a", "b", "missing"]);
  });
});
