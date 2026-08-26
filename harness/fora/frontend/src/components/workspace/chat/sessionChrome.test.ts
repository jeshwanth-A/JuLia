import { describe, expect, it } from "vitest";
import { buildSyntheticJuliaMessage } from "./agentChatHelpers";
import {
  collectSessionIrbs,
  formatIrbChipLabel,
  letterHumanContext,
  nextChipGesture,
  sessionExportFilename,
} from "./sessionChrome";

function irbAnnotation(irbId: string, sequence = 0) {
  return {
    schema: "forge_irb_v2",
    irb_id: irbId,
    project_id: "p1",
    session_id: "s1",
    sequence,
    mode: "forge_chooses",
    status: "waiting",
    title: "Pick",
    blocks: [{ block_id: "t", block_type: "text", text: "hello" }],
    actions: [],
    state: {},
    recommended_state: {},
    resources: [],
  };
}

describe("sessionChrome", () => {
  it("pads chip labels from zero", () => {
    expect(formatIrbChipLabel(0)).toBe("irb00");
    expect(formatIrbChipLabel(2)).toBe("irb02");
    expect(formatIrbChipLabel(12)).toBe("irb12");
  });

  it("collects unique IRBs in transcript order", () => {
    const first = buildSyntheticJuliaMessage(
      "a1",
      "assistant",
      "need a choice",
      1,
      [irbAnnotation("irb.alpha")],
    );
    const user = buildSyntheticJuliaMessage("u1", "user", "ok", 2);
    const second = buildSyntheticJuliaMessage(
      "a2",
      "assistant",
      "again",
      3,
      [irbAnnotation("irb.beta"), irbAnnotation("irb.alpha")],
    );
    const chips = collectSessionIrbs([first, user, second]);
    expect(chips.map((c) => c.label)).toEqual(["irb00", "irb01"]);
    expect(chips.map((c) => c.irbId)).toEqual(["irb.alpha", "irb.beta"]);
    expect(chips[0].messageId).toBe("a1");
  });

  it("collects nothing from a transcript with no IRB annotations", () => {
    const record = buildSyntheticJuliaMessage("a", "assistant", "hi", 1);
    expect(collectSessionIrbs([record])).toEqual([]);
  });

  it("second click on the selected chip opens overview", () => {
    expect(nextChipGesture(null, "irb.alpha")).toBe("scroll");
    expect(nextChipGesture("irb.beta", "irb.alpha")).toBe("scroll");
    expect(nextChipGesture("irb.alpha", "irb.alpha")).toBe("overview");
  });

  it("builds a safe export filename", () => {
    expect(
      sessionExportFilename("Heading of the session ..", new Date("2026-08-16T12:00:00.000Z")),
    ).toBe("Heading-of-the-session-2026-08-16.md");
  });

  it("builds a human_answered letter context", () => {
    expect(
      letterHumanContext({
        runtimeId: "rt_1",
        canvas: { irb_id: "irb.a" },
        action: { action_type: "continue" },
        state: { choices: { x: "1" } },
        note: "use dark theme",
      }),
    ).toEqual({
      latest_kind: "human_answered",
      runtime_id: "rt_1",
      irb_id: "irb.a",
      action_type: "continue",
      state: { choices: { x: "1" } },
      text: "use dark theme",
    });
  });
});
