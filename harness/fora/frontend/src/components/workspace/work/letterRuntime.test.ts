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
    { id: "n0", role: "node", status: "running", heading: "n0", boss_id: "U0" },
    { id: "n0.0", role: "node", status: "queued", heading: "Build", boss_id: "n0" },
  ],
  mail: [
    { from: "n0", to: "n0.0", text: "do the ui" },
    { from: "n0.0", to: "n0", text: "started" },
  ],
  activations: [{ from: "n0", op: "letter", to: "n0.0", text: "do the ui", role: "node" }],
};

describe("letterRuntime", () => {
  it("keeps letter codes and splits mail", () => {
    const runtime = normalizeLetterRuntime(raw);
    expect(runtime.nodes.map((n) => n.id)).toEqual(["U0", "n0", "n0.0"]);
    const withInflight = normalizeLetterRuntime({
      nodes: [{ id: "n0", role: "node", status: "activating" }],
      trains: { n0: [{ id: "L2", kind: "letter", from: "U0", text: "later" }] },
      inflight_tools: [
        { call_id: "n0::c1", node_id: "n0", name: "read_file", status: "running", args_summary: "path=a.py" },
      ],
    });
    expect(withInflight.trains?.n0[0].id).toBe("L2");
    expect(withInflight.inflight_tools?.[0].args_summary).toBe("path=a.py");

    const mail = mailFor(runtime, "n0.0");
    expect(mail.incoming.map((m) => m.text)).toEqual(["do the ui"]);
    expect(mail.outgoing.map((m) => m.text)).toEqual(["started"]);
  });

  it("empty raw becomes an empty runtime", () => {
    expect(normalizeLetterRuntime(null).nodes).toEqual([]);
  });

  it("lists in and out traffic for a node", () => {
    const runtime = normalizeLetterRuntime(raw);
    const traffic = trafficFor(runtime, "n0.0");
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
          id: "n0",
          role: "node",
          heading: "n0",
          status: "done",
          boss_id: "U0",
          model_token: "cp/grok-4.6",
          input_tokens: 100,
          output_tokens: 50,
          tokens: 150,
          usage_by_model: { "cp/grok-4.6": { input_tokens: 100, output_tokens: 50, tokens: 150 } },
        },
        {
          id: "n0.0",
          role: "parent",
          heading: "Build",
          status: "done",
          boss_id: "n0",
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
      "n0:150:75",
      "n0.0:50:25",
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
