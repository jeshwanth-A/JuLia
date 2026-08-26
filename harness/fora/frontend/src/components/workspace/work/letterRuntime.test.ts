import { describe, expect, it } from "vitest";
import {
  formatNodeTokenShare,
  hasRecordedTokens,
  mailFor,
  modelTokenRows,
  nodeTokenRows,
  normalizeLetterRuntime,
  totalTokens,
  trafficFor,
} from "./letterRuntime";

const raw = {
  status: "running",
  mode: "god",
  nodes: [
    { id: "U0", role: "harness", status: "idle", heading: "You", boss_id: null },
    { id: "G0", role: "god", status: "running", heading: "God", boss_id: "U0" },
    { id: "g0p0", role: "parent", status: "queued", heading: "Build", boss_id: "G0" },
  ],
  mail: [
    { from: "G0", to: "g0p0", text: "do the ui" },
    { from: "g0p0", to: "G0", text: "started" },
  ],
  activations: [{ from: "G0", op: "letter", to: "g0p0", text: "do the ui", role: "god" }],
};

describe("letterRuntime", () => {
  it("keeps letter codes and splits mail", () => {
    const runtime = normalizeLetterRuntime(raw);
    expect(runtime.nodes.map((n) => n.id)).toEqual(["U0", "G0", "g0p0"]);
    const mail = mailFor(runtime, "g0p0");
    expect(mail.incoming.map((m) => m.text)).toEqual(["do the ui"]);
    expect(mail.outgoing.map((m) => m.text)).toEqual(["started"]);
  });

  it("empty raw becomes an empty runtime", () => {
    expect(normalizeLetterRuntime(null).nodes).toEqual([]);
  });

  it("lists in and out traffic for a node", () => {
    const runtime = normalizeLetterRuntime(raw);
    const traffic = trafficFor(runtime, "g0p0");
    expect(traffic.map((item) => `${item.dir}:${item.op}:${item.text}`)).toEqual([
      "in:letter:do the ui",
      "out:letter:started",
    ]);
  });

  it("sums node tokens and splits node vs model share of the tree", () => {
    const runtime = normalizeLetterRuntime({
      nodes: [
        { id: "U0", role: "harness", heading: "You", status: "idle", boss_id: null },
        {
          id: "G0",
          role: "god",
          heading: "God",
          status: "done",
          boss_id: "U0",
          model_token: "cp/grok-4.6",
          input_tokens: 100,
          output_tokens: 50,
          tokens: 150,
          usage_by_model: { "cp/grok-4.6": { input_tokens: 100, output_tokens: 50, tokens: 150 } },
        },
        {
          id: "g0p0",
          role: "parent",
          heading: "Build",
          status: "done",
          boss_id: "G0",
          model_token: "cp/gemini-3.7-flash-high",
          tokens: 50,
          input_tokens: 40,
          output_tokens: 10,
        },
      ],
    });
    expect(totalTokens(runtime)).toBe(200);
    expect(formatNodeTokenShare(runtime.nodes[1], 200)).toBe("150 · 75%");
    expect(nodeTokenRows(runtime).map((row) => `${row.id}:${row.tokens}:${Math.round(row.percent)}`)).toEqual([
      "G0:150:75",
      "g0p0:50:25",
    ]);
    expect(modelTokenRows(runtime).map((row) => `${row.label}:${row.tokens}:${Math.round(row.percent)}`)).toEqual([
      "grok-4.6:150:75",
      "gemini-3.7-flash-high:50:25",
    ]);
  });

  it("treats old snapshots without usage as unrecorded", () => {
    const runtime = normalizeLetterRuntime(raw);
    expect(hasRecordedTokens(runtime)).toBe(false);
    expect(totalTokens(runtime)).toBe(0);
    expect(nodeTokenRows(runtime)).toEqual([]);
    expect(modelTokenRows(runtime)).toEqual([]);
  });
});
