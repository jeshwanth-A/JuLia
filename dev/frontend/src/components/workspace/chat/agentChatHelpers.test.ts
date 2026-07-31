import { describe, expect, it } from "vitest";

import type { Message, Part } from "@/types/opencode";

import {
  buildJuLiaAgentContext,
  buildSyntheticJuliaMessage,
  filterTranscriptAnnotations,
  formatSessionChatMarkdown,
  formatSingleMessageMarkdown,
  formatTokenUsageLabel,
  getMessageTokenUsage,
  readWorkspacePreferences,
  sumTokenUsage,
} from "./agentChatHelpers";

function build(extraContext: Record<string, unknown> = {}) {
  return buildJuLiaAgentContext(
    null,
    "openai/gpt-5.5",
    "build",
    ["use_existing_tools", "create_tools"],
    "forge_chooses",
    "reply_once",
    "project",
    "conversation",
    "child",
    extraContext,
  );
}


describe("buildJuLiaAgentContext response surface", () => {
  it("defaults public requests to the simple recovery surface", () => {
    const context = build();

    expect(context.response_surface_mode).toBe("simple");
    expect(context.session_overrides).toMatchObject({
      response_surface_mode: "simple",
    });
    expect(context.captured_turn_context).toMatchObject({
      response_surface_mode: "simple",
    });
  });

  it("carries an explicit IRB choice through every request context layer", () => {
    const context = build({ response_surface_mode: "irb" });

    expect(context.response_surface_mode).toBe("irb");
    expect(context.session_overrides).toMatchObject({
      response_surface_mode: "irb",
    });
    expect(context.captured_turn_context).toMatchObject({
      response_surface_mode: "irb",
    });
  });

  it("normalizes legacy full-surface values to the IRB contract", () => {
    const context = build({ response_surface_mode: "advanced" });

    expect(context.response_surface_mode).toBe("irb");
    expect(context.session_overrides).toMatchObject({
      response_surface_mode: "irb",
    });
    expect(context.captured_turn_context).toMatchObject({
      response_surface_mode: "irb",
    });
  });

  it("forces Decision Policy to forge_chooses while Simple (IRB off)", () => {
    const context = buildJuLiaAgentContext(
      null,
      "openai/gpt-5.5",
      "build",
      ["use_existing_tools", "create_tools"],
      "i_choose",
      "reply_once",
      "project",
      "conversation",
      "child",
      { response_surface_mode: "simple" },
    );

    expect(context.response_surface_mode).toBe("simple");
    expect(context.control_policy).toBe("forge_chooses");
    expect(context.session_overrides).toMatchObject({
      response_surface_mode: "simple",
      control_policy: "forge_chooses",
    });
    expect(context.captured_turn_context).toMatchObject({
      response_surface_mode: "simple",
      control_policy: "forge_chooses",
    });
  });

  it("keeps Decision Policy when IRB is on", () => {
    const context = buildJuLiaAgentContext(
      null,
      "openai/gpt-5.5",
      "build",
      ["use_existing_tools", "create_tools"],
      "i_choose",
      "reply_once",
      "project",
      "conversation",
      "child",
      { response_surface_mode: "irb" },
    );

    expect(context.response_surface_mode).toBe("irb");
    expect(context.control_policy).toBe("i_choose");
    expect(context.session_overrides).toMatchObject({
      response_surface_mode: "irb",
      control_policy: "i_choose",
    });
  });
});

describe("filterTranscriptAnnotations IRB surface", () => {
  const decisionIrb = {
    schema: "forge_irb_v2",
    irb_id: "irb.decision",
    blocks: [{ block_type: "choose", block_id: "genre", label: "Genre" }],
  };
  const approvalIrb = {
    schema: "forge_irb_v2",
    irb_id: "irb.approval",
    blocks: [{ block_type: "tool_approval", block_id: "tools", label: "Approve tools" }],
  };

  it("hides decision IRBs when Simple (IRB off)", () => {
    const filtered = filterTranscriptAnnotations([decisionIrb, { note: "keep" }], { showIrb: false });
    expect(filtered).toEqual([{ note: "keep" }]);
  });

  it("hides mandatory approval IRBs when Simple (IRB off)", () => {
    const filtered = filterTranscriptAnnotations([approvalIrb, decisionIrb], { showIrb: false });
    expect(filtered).toBeUndefined();
  });

  it("shows decision IRBs when IRB is on", () => {
    const filtered = filterTranscriptAnnotations([decisionIrb], { showIrb: true });
    expect(filtered).toEqual([decisionIrb]);
  });
});

describe("token usage helpers", () => {
  it("reads message.tokens and formats cleanly", () => {
    const message = {
      id: "m1",
      role: "assistant",
      tokens: { input: 1234, output: 56, reasoning: 0, cache: { read: 0, write: 0 } },
    } as Message;
    const usage = getMessageTokenUsage(message, []);
    expect(usage).toEqual({ input: 1234, output: 56 });
    expect(formatTokenUsageLabel(usage!)).toBe("1,234 in · 56 out");
  });

  it("estimates assistant output tokens when provider usage is missing", () => {
    const message = { id: "m-est", role: "assistant" } as Message;
    const parts = [
      {
        id: "t1",
        type: "text",
        text: "Hello world, this is a short assistant reply used for estimation.",
      },
    ] as Part[];
    const usage = getMessageTokenUsage(message, parts);
    expect(usage).not.toBeNull();
    expect(usage!.output).toBeGreaterThan(0);
    expect(usage!.input).toBe(0);
  });

  it("prefers summed step-finish parts over message.tokens", () => {
    const message = {
      id: "m2",
      role: "assistant",
      tokens: { input: 1, output: 1, reasoning: 0, cache: { read: 0, write: 0 } },
    } as Message;
    const parts = [
      {
        id: "p1",
        type: "step-finish",
        tokens: { input: 100, output: 20, reasoning: 0, cache: { read: 0, write: 0 } },
      },
      {
        id: "p2",
        type: "step-finish",
        tokens: { input: 50, output: 10, reasoning: 0, cache: { read: 0, write: 0 } },
      },
    ] as Part[];
    expect(getMessageTokenUsage(message, parts)).toEqual({ input: 150, output: 30 });
  });

  it("sums session usage and defaults showTokenUsage on", () => {
    expect(
      sumTokenUsage([
        { input: 10, output: 2 },
        null,
        { input: 5, output: 3 },
      ]),
    ).toEqual({ input: 15, output: 5 });
    expect(readWorkspacePreferences({}).showTokenUsage).toBe(true);
    expect(
      readWorkspacePreferences({ plugin: { loop: { show_token_usage: false } } }).showTokenUsage,
    ).toBe(false);
  });
});

describe("session chat export markdown", () => {
  it("formats a clean User/Assistant transcript for other AIs", () => {
    const records = [
      buildSyntheticJuliaMessage("u1", "user", "Add a copy chat button", 1_700_000_000_000),
      buildSyntheticJuliaMessage("a1", "assistant", "Yes — right-click **Copy chat** works well.", 1_700_000_000_100),
    ];
    const markdown = formatSessionChatMarkdown(records, {
      sessionTitle: "Copy chat feature",
      sessionId: "ses_123",
      exportedAt: "2026-07-29T12:00:00.000Z",
      productName: "Forge",
    });

    expect(markdown).toContain("# Chat export — Forge");
    expect(markdown).toContain("Session: Copy chat feature");
    expect(markdown).toContain("Session ID: ses_123");
    expect(markdown).toContain("Exported: 2026-07-29T12:00:00.000Z");
    expect(markdown).toContain("Messages: 2");
    expect(markdown).toContain("## User");
    expect(markdown).toContain("Add a copy chat button");
    expect(markdown).toContain("## Assistant");
    expect(markdown).toContain("Yes — right-click **Copy chat** works well.");
    expect(markdown).not.toContain("## Me");
    expect(markdown).not.toContain("## Forge\n");
  });

  it("skips empty turns and formats a single message", () => {
    const empty = buildSyntheticJuliaMessage("empty", "assistant", "", 1);
    const user = buildSyntheticJuliaMessage("u2", "user", "Hello", 2);
    const markdown = formatSessionChatMarkdown([empty, user], {
      exportedAt: "2026-07-29T00:00:00.000Z",
    });
    expect(markdown).toContain("Messages: 1");
    expect(markdown).toContain("## User");
    expect(markdown).toContain("Hello");
    expect(markdown).not.toContain("## Assistant");

    expect(formatSingleMessageMarkdown(user)).toBe("## User\n\nHello\n");
    expect(formatSingleMessageMarkdown(empty)).toBe("");
  });

  it("optionally includes compact tool lines", () => {
    const base = buildSyntheticJuliaMessage("a-tool", "assistant", "Done.", 3);
    const withTool = {
      ...base,
      parts: [
        ...base.parts,
        {
          id: "tool-1",
          sessionID: "julia-runtime",
          messageID: "a-tool",
          type: "tool",
          tool: "bash",
          state: { status: "completed", title: "ran tests" },
        } as Part,
      ],
    };
    const withoutTools = formatSessionChatMarkdown([withTool], {
      exportedAt: "2026-07-29T00:00:00.000Z",
    });
    expect(withoutTools).toContain("Done.");
    expect(withoutTools).not.toContain("Tool `bash`");

    const withTools = formatSessionChatMarkdown([withTool], {
      exportedAt: "2026-07-29T00:00:00.000Z",
      includeTools: true,
    });
    expect(withTools).toContain("- Tool `bash` (completed): ran tests");
  });
});
