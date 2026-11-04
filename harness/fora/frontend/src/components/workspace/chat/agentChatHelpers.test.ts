import { describe, expect, it, vi } from "vitest";

import type { Message, Part } from "@/types/opencode";

import {
  SELF_MODEL_TOKEN,
  buildJuLiaAgentContext,
  buildSyntheticJuliaMessage,
  downloadTextFile,
  filterTranscriptAnnotations,
  formatSessionChatMarkdown,
  formatSingleMessageMarkdown,
  formatTokenUsageLabel,
  getMessageTokenUsage,
  normalizeCompleteTimeoutSeconds,
  normalizeModelAvailability,
  normalizeSlashCommand,
  parseSlashInput,
  parseStructuredQueryPayload,
  readWorkspacePreferences,
  REMOVED_SLASH_COMMANDS,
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
    "single",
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

  it("Ultimate forces Don't Stop and create-tools, not IRB", () => {
    const context = build({
      ultimate_access: true,
      dont_stop: false,
      response_surface_mode: "simple",
    });
    expect(context.ultimate_access).toBe(true);
    expect(context.dont_stop).toBe(true);
    expect(context.response_surface_mode).toBe("simple");
    expect(context.capability_selection).toEqual([
      "use_existing_tools",
      "create_tools",
      "use_store",
    ]);
    expect(context.session_overrides).toMatchObject({
      ultimate_access: true,
      dont_stop: true,
      response_surface_mode: "simple",
    });
  });

  it("carries the self-read toggle through every request context layer", () => {
    const implicit = build();
    expect(implicit.self_read).toBe(false);
    expect(implicit.session_overrides).toMatchObject({ self_read: false });
    expect(implicit.captured_turn_context).toMatchObject({ self_read: false });

    const enabled = build({ self_read: true });
    expect(enabled.self_read).toBe(true);
    expect(enabled.session_overrides).toMatchObject({ self_read: true });
    expect(enabled.captured_turn_context).toMatchObject({ self_read: true });

    // Session overrides win when the top-level context is silent.
    const fromOverrides = build({ session_overrides: { self_read: "true" } });
    expect(fromOverrides.self_read).toBe(true);
  });

  it("defaults complete timeout to five minutes and carries an explicit pick", () => {
    const implicit = build();
    expect(implicit.complete_timeout_seconds).toBe(300);
    expect(implicit.session_overrides).toMatchObject({ complete_timeout_seconds: 300 });
    expect(implicit.captured_turn_context).toMatchObject({ complete_timeout_seconds: 300 });

    const explicit = build({ complete_timeout_seconds: 180 });
    expect(explicit.complete_timeout_seconds).toBe(180);
    expect(explicit.session_overrides).toMatchObject({ complete_timeout_seconds: 180 });
    expect(normalizeCompleteTimeoutSeconds(12)).toBe(60);
    expect(normalizeCompleteTimeoutSeconds(9000)).toBe(600);

    expect(implicit.auto_compact_percent).toBe(80);
    const compact = build({ auto_compact_percent: 70 });
    expect(compact.auto_compact_percent).toBe(70);

    expect(implicit.dont_stop).toBe(false);
    expect(implicit.max_tool_hops).toBe(24);
    expect(implicit.max_pulses).toBe(24);
    expect(implicit.max_nodes).toBe(16);

    const customCaps = build({
      dont_stop: true,
      max_tool_hops: 96,
      max_pulses: 48,
      max_nodes: 64,
    });
    expect(customCaps.dont_stop).toBe(true);
    expect(customCaps.session_overrides).toMatchObject({
      dont_stop: true,
      max_tool_hops: 96,
      max_pulses: 48,
      max_nodes: 64,
    });
    expect(customCaps.captured_turn_context).toMatchObject({
      dont_stop: true,
      max_tool_hops: 96,
      max_pulses: 48,
      max_nodes: 64,
    });
  });

  it("carries query-bar thinking into session overrides and captured context", () => {
    const context = build({ thinking: "high" });
    expect(context.thinking).toBe("high");
    expect(context.session_overrides).toMatchObject({ thinking: "high" });
    expect(context.captured_turn_context).toMatchObject({ thinking: "high" });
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
      "single",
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
      "single",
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
      productName: "Fora",
    });

    expect(markdown).toContain("# Chat export — Fora");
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

  it("downloadTextFile creates a temporary object URL", () => {
    const clicks: string[] = [];
    const createObjectURL = vi.fn(() => "blob:export");
    const revokeObjectURL = vi.fn();
    const click = vi.fn(function (this: HTMLAnchorElement) {
      clicks.push(this.download);
    });
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
    const originalClick = HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = click;
    try {
      downloadTextFile("hello", "session.md", "text/markdown;charset=utf-8");
      expect(createObjectURL).toHaveBeenCalled();
      expect(clicks).toEqual(["session.md"]);
      expect(revokeObjectURL).toHaveBeenCalledWith("blob:export");
    } finally {
      HTMLAnchorElement.prototype.click = originalClick;
      vi.unstubAllGlobals();
    }
  });
});

describe("@ reference kinds", () => {
  it("keeps drawing and skill reference kinds when parsing structured payloads", () => {
    const parsed = parseStructuredQueryPayload(JSON.stringify({
      text: "hello",
      parts: [],
      references: [
        { trigger: "@", kind: "drawing", token: "draw:drw_1" },
        { trigger: "@", kind: "skill", token: "whatif" },
        { trigger: "#", kind: "tool", token: "draw_model" },
      ],
    }));

    expect(parsed?.references).toEqual([
      { trigger: "@", kind: "drawing", token: "draw:drw_1" },
      { trigger: "@", kind: "skill", token: "whatif" },
      { trigger: "#", kind: "tool", token: "draw_model" },
    ]);
  });

  it("turns file and drawing references into attachment paths but not skill references", () => {
    const context = buildJuLiaAgentContext(
      {
        text: "hello",
        parts: [],
        references: [
          { trigger: "@", kind: "file", token: "src/main.py" },
          { trigger: "@", kind: "drawing", token: "draw:drw_1" },
          { trigger: "@", kind: "skill", token: "whatif" },
        ],
      },
      "openai/gpt-5.5",
      "build",
      ["use_existing_tools", "create_tools"],
      "forge_chooses",
      "reply_once",
      "project",
      "conversation",
      "single",
    );

    expect(context.attachment_paths).toEqual(["src/main.py", "draw:drw_1"]);
    expect(context.attachment_paths).not.toContain("whatif");
    expect(context.attached_files_count).toBe(2);
  });
});

describe("normalizeModelAvailability", () => {
  it("treats empty parent/child lists as Self (query-bar model + thinking)", () => {
    const empty = normalizeModelAvailability({});
    expect(empty.parent).toEqual([SELF_MODEL_TOKEN]);
    expect(empty.child).toEqual([SELF_MODEL_TOKEN]);
  });

  it("keeps Self mixable with catalog models", () => {
    const mixed = normalizeModelAvailability({
      parent: ["self", "cp/grok-4.6"],
      child: ["__none__"],
      parent_specializations: { self: "same llm as query bar" },
    });
    expect(mixed.parent).toEqual([SELF_MODEL_TOKEN, "cp/grok-4.6"]);
    expect(mixed.child).toEqual([SELF_MODEL_TOKEN]);
    expect(mixed.parent_specializations[SELF_MODEL_TOKEN]).toBe("same llm as query bar");
  });
});

describe("slash commands parsing and inventory", () => {
  it("parses /redo and / redo slash commands correctly", () => {
    expect(parseSlashInput("/redo")).toEqual({ command: "redo", args: "" });
    expect(parseSlashInput("/ redo")).toEqual({ command: "redo", args: "" });
    expect(parseSlashInput("/redo some args")).toEqual({ command: "redo", args: "some args" });
    expect(normalizeSlashCommand("redo")).toBe("redo");
    expect(REMOVED_SLASH_COMMANDS.has("redo")).toBe(false);
  });

  it("returns null for bare slash or whitespace after slash", () => {
    expect(parseSlashInput("/")).toBeNull();
    expect(parseSlashInput("/   ")).toBeNull();
    expect(parseSlashInput("")).toBeNull();
  });

  it("normalizes stop and cancel commands to abort", () => {
    expect(normalizeSlashCommand("stop")).toBe("abort");
    expect(normalizeSlashCommand("cancel")).toBe("abort");
    expect(normalizeSlashCommand("clear")).toBe("new");
  });
});
