import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  listBuiltinSkills,
  listDrawings,
  listPlugins,
  listProjectWorkspaceFiles,
  listRuntimeFiles,
  listSkills,
  listTools,
  request,
} from "@/lib/api";

import { QueryBar } from "./QueryBar";
import { CONTEXT_FILE_DRAG_MIME, encodeContextDragPayload } from "./contextDrag";
import type { ForgeIrbCanvas, ForgeIrbState } from "@/types/forgeIrb";
import { QUERY_ATTACH_TOKEN_EVENT } from "./WorkspaceEventContexts";
import { QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY } from "@/components/workspace/queryBar/queryKeyboardShortcuts";
import {
  QUERY_DEFAULT_MODEL_STORAGE_KEY,
  QUERY_DEFAULT_THINKING_STORAGE_KEY,
  QUERY_FAVORITE_MODELS_STORAGE_KEY,
  QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY,
} from "@/components/workspace/queryBar/queryDefaults";

const workspaceStateMock = vi.hoisted(() => ({
  setContextOpen: vi.fn(),
  setResourceSubTab: vi.fn(),
}));

vi.mock("@/hooks/useAgents", () => ({
  useAgents: () => ({
    agents: [
      {
        agent_id: "build",
        name: "Build",
        enabled: true,
        connection_state: "connected",
      },
      {
        agent_id: "plan",
        name: "Plan",
        enabled: true,
        connection_state: "connected",
      },
    ],
  }),
}));

vi.mock("@/lib/api", () => ({
  listRuntimeFiles: vi.fn(),
  listDrawings: vi.fn(),
  getDrawingPreviewBlob: vi.fn(),
  listTools: vi.fn(),
  request: vi.fn(),
  getSettings: vi.fn(async () => ({ plugin: { loop: { show_token_usage: true } } })),
  updateSettings: vi.fn(async (payload: unknown) => payload),
  listBuiltinSkills: vi.fn(),
  listSkills: vi.fn(),
  listPlugins: vi.fn(),
  listProjectWorkspaceFiles: vi.fn(),
}));

vi.mock("@/components/workspace/ViewsTab", () => ({
  ViewsTab: ({ showAppearance = true, showView = true }: { showAppearance?: boolean; showView?: boolean }) => (
    <section>{showView ? "View" : showAppearance ? "Appearance" : "View"}</section>
  ),
}));

vi.mock("@/components/workspace/SettingsTab", () => ({
  SettingsTab: ({ surface }: { surface?: string }) => (
    <section>
      {surface === "personalization"
        ? "Personalization"
        : surface === "compaction" || surface === "compactionToggle" || surface === "composerToggles"
          ? (
            <>
              <span>Auto summarize old context</span>
            </>
          )
          : "Settings"}
    </section>
  ),
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => workspaceStateMock,
}));

const mockedListRuntimeFiles = vi.mocked(listRuntimeFiles);
const mockedListDrawings = vi.mocked(listDrawings);
const mockedListTools = vi.mocked(listTools);
const mockedRequest = vi.mocked(request);
const mockedListBuiltinSkills = vi.mocked(listBuiltinSkills);
const mockedListSkills = vi.mocked(listSkills);
const mockedListPlugins = vi.mocked(listPlugins);
const mockedListProjectWorkspaceFiles = vi.mocked(listProjectWorkspaceFiles);

const emptyIrbState: ForgeIrbState = {
  selected_file_refs: [],
  selected_tool_ids: [],
  selected_runnable_file_refs: [],
  selected_program_refs: [],
  selected_resource_ids: [],
  selected_model_token: null,
  choices: {},
  toggles: {},
  configuration: {},
  tool_approvals: {},
};

function makeIrbCanvas(overrides: Partial<ForgeIrbCanvas> = {}): ForgeIrbCanvas {
  return {
    schema: "forge_irb_v2",
    irb_id: "irb-querybar-test",
    project_id: "project-1",
    session_id: "session-1",
    turn_id: "turn-1",
    mode: "i_choose",
    status: "waiting",
    title: "Turn continuation",
    summary: "Use quick actions below.",
    blocks: [],
    actions: [],
    state: emptyIrbState,
    recommended_state: emptyIrbState,
    resources: [],
    ...overrides,
  };
}

describe("QueryBar", () => {
  beforeEach(() => {
    window.localStorage.removeItem(QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_DEFAULT_MODEL_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_DEFAULT_THINKING_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_FAVORITE_MODELS_STORAGE_KEY);
    window.localStorage.removeItem(QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY);
    workspaceStateMock.setContextOpen.mockReset();
    workspaceStateMock.setResourceSubTab.mockReset();
    mockedListRuntimeFiles.mockReset();
    mockedListDrawings.mockReset();
    mockedListTools.mockReset();
    mockedRequest.mockReset();
    mockedRequest.mockResolvedValue([]);
    mockedListBuiltinSkills.mockReset();
    mockedListBuiltinSkills.mockResolvedValue({
      skills: [
        {
          id: "builtin:whatif",
          project_id: "",
          name: "whatif",
          trigger_description: "file a strange idea upward for allocation",
          body: "Petition Channel",
          enabled: true,
          builtin: true,
        },
      ],
    });
    mockedListSkills.mockReset();
    mockedListPlugins.mockReset();
    mockedListPlugins.mockResolvedValue({
      plugins: [
        {
          id: "base-loop",
          name: "Loop",
          version: "1.0.0",
          description: "Kernel loop",
          author: "JuLia",
          type: "loop",
          enabled: true,
          installed: true,
          loaded: true,
        },
        {
          id: "preset-default",
          name: "Default preset",
          version: "1.0.0",
          description: "Preset",
          author: "JuLia",
          type: "preset",
          enabled: true,
          installed: true,
          loaded: true,
        },
        {
          id: "github",
          name: "GitHub",
          version: "1.0.0",
          description: "GitHub repository tools",
          author: "JuLia",
          type: "tool",
          enabled: true,
          installed: true,
          loaded: true,
        },
        {
          id: "figma",
          name: "Figma",
          version: "1.0.0",
          description: "Figma tools",
          author: "JuLia",
          type: "tool",
          enabled: true,
          installed: true,
          loaded: true,
        },
        {
          id: "sentry",
          name: "Sentry",
          version: "1.0.0",
          description: "Sentry tools",
          author: "JuLia",
          type: "tool",
          enabled: true,
          installed: true,
          loaded: true,
        },
      ],
    });
    mockedListSkills.mockResolvedValue({
      skills: [
        {
          id: "skill-1",
          project_id: "project-1",
          name: "release-notes",
          trigger_description: "format a release note",
          body: "# Release notes",
          enabled: true,
        },
        {
          id: "skill-2",
          project_id: "project-1",
          name: "disabled-skill",
          trigger_description: "should not appear",
          body: "nope",
          enabled: false,
        },
      ],
    });
    mockedListProjectWorkspaceFiles.mockReset();
    mockedListProjectWorkspaceFiles.mockResolvedValue({
      workspace_path: "/tmp/demo-project",
      files: [
        { file_id: "wsfile:src/main.py", location: "src/main.py", title: "main.py" },
        { file_id: "wsfile:README.md", location: "README.md", title: "README.md" },
      ],
    });
    mockedListDrawings.mockResolvedValue({
      drawings: [
        {
          id: "drw_session1",
          name: "Session map",
          scope: "session",
          project_id: "project-ready",
          focus_id: null,
          session_id: "session-1",
          pinned: false,
          width: 860,
          height: 460,
          background: "#0b0b0b",
          shapes: [],
          created_at: "",
          updated_at: "",
          mention: "draw:drw_session1",
        },
      ],
    });
    mockedListRuntimeFiles.mockResolvedValue({
      count: 1,
      files: [
        {
          file_id: "file-desk-crop",
          title: "Desk crop",
          location: "files/desk-crop.png",
          description: "Filtered desk file",
          role: "reference",
          favorite: false,
          archived: false,
        },
      ],
    } as never);
    mockedListTools.mockResolvedValue({
      tools: [
        {
          id: "draw_model",
          name: "Draw Model",
          description: "Generate a model from a prompt.",
          enabled: true,
        },
      ],
    } as never);
  });

  it("submits trimmed text when send is clicked", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "  build a dashboard  " } });
    fireEvent.click(screen.getByLabelText("Send query"));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith("build a dashboard");
    expect((input as HTMLTextAreaElement).value).toBe("");
  });

  it("waits for workspace hydration before loading tool suggestions", async () => {
    const onSubmit = vi.fn();
    const { rerender } = render(
      <QueryBar onSubmit={onSubmit} projectId="project-a" workspaceReady={false} />,
    );

    expect(mockedListTools).not.toHaveBeenCalled();

    rerender(<QueryBar onSubmit={onSubmit} projectId="project-a" workspaceReady={true} />);

    await waitFor(() => {
      expect(mockedListTools).toHaveBeenCalledWith(
        { projectId: "project-a" },
        expect.any(AbortSignal),
      );
    });
  });

  it("does not load unscoped tool suggestions while the active project is unsettled", async () => {
    const onSubmit = vi.fn();
    const { rerender } = render(<QueryBar onSubmit={onSubmit} projectId={null} workspaceReady={true} />);

    expect(mockedListTools).not.toHaveBeenCalled();

    rerender(<QueryBar onSubmit={onSubmit} projectId="project-ready" workspaceReady={true} />);

    await waitFor(() => {
      expect(mockedListTools).toHaveBeenCalledWith(
        { projectId: "project-ready" },
        expect.any(AbortSignal),
      );
    });
  });

  it("shows the drawing shortcut in the query composer and triggers it", async () => {
    const onDraw = vi.fn();
    render(<QueryBar onDraw={onDraw} onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByLabelText("Open drawing tool"));

    expect(onDraw).toHaveBeenCalledTimes(1);
  });

  it("submits draw-event images as real file attachments", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const file = new File(["mock-image"], "diagram.png", { type: "image/png" });
    act(() => {
      window.dispatchEvent(
        new CustomEvent(QUERY_ATTACH_TOKEN_EVENT, {
          detail: {
            token: "diagram.png",
            fileName: "diagram.png",
            file,
          },
        }),
      );
    });

    expect(await screen.findByText("Attached diagram.png.")).toBeInTheDocument();
    expect(screen.getByText("@diagram.png")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Send query"));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      parts: Array<{ type: string; text?: string; mime?: string; filename?: string; url?: string }>;
      references: Array<{ trigger: string; kind: string; token: string; label: string }>;
    };
    expect(payload.text).toBe("@diagram.png");
    expect(payload.parts[0]).toEqual({ type: "text", text: "@diagram.png" });
    expect(payload.parts[1]).toMatchObject({
      type: "file",
      mime: "image/png",
      filename: "diagram.png",
    });
    expect(payload.parts[1]?.url).toMatch(/^data:image\/png;base64,/);
    expect(payload.references).toEqual([
      { trigger: "@", kind: "file", token: "diagram.png", label: "diagram.png" },
    ]);
  });

  it("opens composer options from the query box control", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByRole("dialog", { name: "Options" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Toggles/i })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Personalisation/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Appearance/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Keyboard Shortcuts/i })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /^View$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /^Compaction$/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Turn scope")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Personalisation/i }));
    expect(screen.getByText("Personalization")).toBeInTheDocument();
  });

  it("cycles between build and plan when tab and shift tab are pressed", async () => {
    const onCycleAgent = vi.fn();
    const onChangeControlPolicy = vi.fn();
    render(<QueryBar onChangeControlPolicy={onChangeControlPolicy} onCycleAgent={onCycleAgent} onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.keyDown(input, { key: "Tab" });
    fireEvent.keyDown(input, { key: "Tab", shiftKey: true });

    expect(onCycleAgent).toHaveBeenCalledTimes(2);
    expect(onCycleAgent).toHaveBeenNthCalledWith(1, "next");
    expect(onCycleAgent).toHaveBeenNthCalledWith(2, "prev");
    expect(onChangeControlPolicy).not.toHaveBeenCalled();
  });

  it("keeps shortcut guidance inside the input placeholder", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    expect(input).toHaveAttribute("placeholder", "Tab mode - / commands - @ files/folders - # tools/skills/plugins");
    expect(screen.queryByText("Shift+Tab")).not.toBeInTheDocument();

    fireEvent.change(input, { target: { value: "build the header" } });

    expect(input).toHaveValue("build the header");
    expect(screen.queryByRole("note", { name: /Query keyboard helpers/i })).not.toBeInTheDocument();
  });

  it("uses polished composer icons instead of placeholder glyphs", async () => {
    render(<QueryBar onDraw={vi.fn()} onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const attachButton = screen.getByLabelText("Attach file");
    const drawButton = screen.getByLabelText("Open drawing tool");
    const sendButton = screen.getByLabelText("Send query");

    expect(attachButton.querySelector("svg.query-action-icon")).toBeInTheDocument();
    expect(drawButton.querySelector("svg.query-action-icon")).toBeInTheDocument();
    expect(sendButton.querySelector("svg.query-send-icon")).toBeInTheDocument();
    expect(sendButton).not.toHaveTextContent("->");
  });

  it("keeps shortcut guidance in the input contract when autocomplete opens", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    expect(input).toHaveAttribute("placeholder", "Tab mode - / commands - @ files/folders - # tools/skills/plugins");

    fireEvent.change(input, { target: { value: "/mod", selectionStart: 4 } });

    expect(await screen.findByText("/model")).toBeInTheDocument();
    expect(screen.queryByRole("note", { name: /Query keyboard helpers/i })).not.toBeInTheDocument();
  });

  it("shows the full visible slash inventory without hidden legacy aliases", async () => {
    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/", selectionStart: 1 } });

    expect(await screen.findByText("/thinking")).toBeInTheDocument();
    expect(screen.getByText("/toggle-thinking")).toBeInTheDocument();
    expect(screen.getByText("/models")).toBeInTheDocument();
    expect(screen.getByText("/memory")).toBeInTheDocument();
    expect(screen.getByText("/mcps")).toBeInTheDocument();
    expect(screen.queryByText("/provider")).not.toBeInTheDocument();
    expect(screen.queryByText("/providers")).not.toBeInTheDocument();
    expect(screen.queryByText("/connect")).not.toBeInTheDocument();
    expect(screen.queryByText("/agent")).not.toBeInTheDocument();
    expect(screen.queryByText("/agents")).not.toBeInTheDocument();
    expect(screen.queryByText("/details")).not.toBeInTheDocument();
    expect(screen.queryByText("/files")).not.toBeInTheDocument();
    expect(screen.queryByText("/followup")).not.toBeInTheDocument();
    expect(screen.queryByText("/governed")).not.toBeInTheDocument();
    expect(screen.queryByText("/help")).not.toBeInTheDocument();
    expect(screen.queryByText("/programs")).not.toBeInTheDocument();
    expect(screen.getByText("/redo")).toBeInTheDocument();
    expect(screen.getByText("/sessions")).toBeInTheDocument();
    expect(screen.queryByText("/skills")).not.toBeInTheDocument();
    expect(screen.queryByText("/store")).not.toBeInTheDocument();
    expect(screen.queryByText("/themes")).not.toBeInTheDocument();
    expect(screen.queryByText("/tools")).not.toBeInTheDocument();
    expect(screen.queryByText("/unshare")).not.toBeInTheDocument();
    expect(screen.queryByText("/views")).not.toBeInTheDocument();
  });

  it("filters removed embedded runtime slash commands while keeping thinking commands", async () => {
    mockedRequest.mockResolvedValueOnce(["init", { name: "review" }, { name: "thinking" }]);

    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/", selectionStart: 1 } });

    await waitFor(() => expect(mockedRequest).toHaveBeenCalledWith(
      "/api/runtime/opencode/command",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    ));

    expect(await screen.findByText("/thinking")).toBeInTheDocument();
    expect(screen.getByText("/toggle-thinking")).toBeInTheDocument();
    expect(screen.queryByText("/init")).not.toBeInTheDocument();
    expect(screen.queryByText("/review")).not.toBeInTheDocument();
  });

  it("shows runtime files and searched files for @ search", async () => {
    const onSubmit = vi.fn();
    const searchFiles = vi.fn().mockResolvedValue(["designs/desk.step"]);
    render(
      <QueryBar
        enableOpenCodeAutocomplete={false}
        onSubmit={onSubmit}
        projectId="project-1"
        searchFiles={searchFiles}
      />,
    );

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "@desk", selectionStart: 5 } });

    await waitFor(() => expect(mockedListRuntimeFiles).toHaveBeenCalled());
    await waitFor(() => expect(searchFiles).toHaveBeenCalledWith("desk", true));

    expect(await screen.findByText("Desk crop")).toBeInTheDocument();
    expect(await screen.findByText("designs/desk.step")).toBeInTheDocument();
  });

  it("shows persisted drawings in @ search with a draw badge", async () => {
    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={vi.fn()} />);

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "@session", selectionStart: 8 } });

    expect(await screen.findByText("Session map")).toBeInTheDocument();
    expect(screen.getByText("@draw")).toBeInTheDocument();
    expect(screen.getByText(/session · session-1/i)).toBeInTheDocument();
  });

  it("lists built-in and enabled project skills and plugins in the # menu", async () => {
    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={vi.fn()} projectId="project-1" />);

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "#", selectionStart: 1 } });

    expect(await screen.findByText("#whatif")).toBeInTheDocument();
    expect(screen.getByText("#release-notes")).toBeInTheDocument();
    expect(screen.getByText("#github")).toBeInTheDocument();
    expect(screen.getByText("#figma")).toBeInTheDocument();
    expect(screen.getByText("#sentry")).toBeInTheDocument();
    expect(screen.queryByText("#base-loop")).not.toBeInTheDocument();
    expect(screen.queryByText("#preset-default")).not.toBeInTheDocument();
    expect(screen.queryByText("#disabled-skill")).not.toBeInTheDocument();
    expect(screen.getAllByText("#skill").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("#plugin").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText(/built-in/)).toBeInTheDocument();
    expect(screen.getByText(/\(project\)/)).toBeInTheDocument();
  });

  it("lists attached project files and folders in the @ menu", async () => {
    mockedListProjectWorkspaceFiles.mockResolvedValueOnce({
      workspace_path: "/tmp/demo-project",
      files: [
        { file_id: "wsfile:src/", location: "src/", title: "src/", is_dir: true },
        { file_id: "wsfile:src/main.py", location: "src/main.py", title: "main.py", is_dir: false },
        { file_id: "wsfile:README.md", location: "README.md", title: "README.md", is_dir: false },
      ],
    });

    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={vi.fn()} projectId="project-1" />);

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "@", selectionStart: 1 } });

    expect(await screen.findByText("src/")).toBeInTheDocument();
    expect(screen.getByText("@folder")).toBeInTheDocument();
    expect(screen.getByText("main.py")).toBeInTheDocument();
    expect(screen.getByText("src/main.py")).toBeInTheDocument();
    // Skills must not appear in the @ menu
    expect(screen.queryByText("@whatif")).not.toBeInTheDocument();
    expect(screen.queryByText("@skill")).not.toBeInTheDocument();
  });

  it("queries project workspace files with top 5 limit when typing @ query", async () => {
    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={vi.fn()} projectId="project-1" />);

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "@main", selectionStart: 5 } });

    await waitFor(() =>
      expect(mockedListProjectWorkspaceFiles).toHaveBeenCalledWith(
        { projectId: "project-1", query: "main", limit: 5 },
        expect.any(AbortSignal),
      ),
    );
  });

  it("submits a typed skill mention as a skill reference instead of a file path", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar enableOpenCodeAutocomplete={false} onSubmit={onSubmit} projectId="project-1" />);

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "#", selectionStart: 1 } });
    await screen.findByText("#whatif");

    fireEvent.change(input, { target: { value: "use #whatif now" } });
    fireEvent.click(screen.getByLabelText("Send query"));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      references: Array<{ trigger: string; kind: string; token: string; label?: string }>;
    };
    expect(payload.text).toBe("use #whatif now");
    expect(payload.references).toEqual([
      { trigger: "#", kind: "skill", token: "whatif", label: "whatif" },
    ]);
  });

  it("shows # tools and submits structured tool references", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "#draw", selectionStart: 5 } });

    const toolSuggestion = await screen.findByText("#draw_model");
    fireEvent.click(toolSuggestion);
    fireEvent.click(screen.getByLabelText("Send query"));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      references: Array<{ trigger: string; kind: string; token: string; label: string }>;
    };
    expect(payload.text).toBe("#draw_model");
    expect(payload.references).toEqual([
      { trigger: "#", kind: "tool", token: "draw_model", label: "Draw Model" },
    ]);
  });

  it("keeps style switching inside Options while suggestions are open", async () => {
    const onChangeControlPolicy = vi.fn();
    const searchFiles = vi.fn().mockResolvedValue(["designs/desk.step"]);
    render(
      <QueryBar
        enableOpenCodeAutocomplete={false}
        onChangeControlPolicy={onChangeControlPolicy}
        onSubmit={vi.fn()}
        projectId="project-1"
        searchFiles={searchFiles}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "@desk", selectionStart: 5 } });

    expect(await screen.findByText("Desk crop")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Tab", shiftKey: true });

    expect(onChangeControlPolicy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    // Decision Policy only appears after enabling IRB.
    expect(screen.queryByRole("button", { name: "workspace-query-input-control-policy" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("On (IRB)"));
    expect(screen.getByRole("button", { name: "workspace-query-input-control-policy" })).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Off (Simple)"));
  });

  it("closes composer options when clicking outside the panel", async () => {
    render(
      <div>
        <QueryBar onSubmit={vi.fn()} />
        <button type="button">Outside</button>
      </div>,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByRole("dialog", { name: "Options" })).toBeInTheDocument();

    fireEvent.click(document.querySelector("[data-overlay-backdrop]") as Element);

    expect(screen.queryByRole("dialog", { name: "Options" })).not.toBeInTheDocument();
  });

  it("closes composer options with Escape", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByRole("dialog", { name: "Options" })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });

    expect(screen.queryByRole("dialog", { name: "Options" })).not.toBeInTheDocument();
  });

  it("accepts dragged workspace file references", async () => {
    const onSubmit = vi.fn();
    const { container } = render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const queryBar = container.querySelector(".query-bar");
    expect(queryBar).not.toBeNull();

    const payload = encodeContextDragPayload({
      fileId: "file-app",
      fromSection: "files",
      name: "index.tsx",
      kind: "code",
      token: "src/app/index.tsx",
      label: "index.tsx",
      detail: "src/app/index.tsx",
    });
    const dataTransfer = {
      files: [],
      types: [CONTEXT_FILE_DRAG_MIME, "text/plain"],
      getData: (type: string) => (type === CONTEXT_FILE_DRAG_MIME || type === "text/plain" ? payload : ""),
    };

    fireEvent.drop(queryBar as Element, { dataTransfer });

    expect(await screen.findByText("Attached index.tsx.")).toBeInTheDocument();
    expect(screen.getByText("@index.tsx")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Send query"));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));

    const submitted = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      references: Array<{ trigger: string; kind: string; token: string; label: string }>;
    };
    expect(submitted.text).toBe("@src/app/index.tsx");
    expect(submitted.references).toEqual([
      { trigger: "@", kind: "file", token: "src/app/index.tsx", label: "index.tsx" },
    ]);
  });

  it("clears draft references when the selected project changes", async () => {
    const onSubmit = vi.fn();
    const { container, rerender } = render(
      <QueryBar onSubmit={onSubmit} projectId="project-a" />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const queryBar = container.querySelector(".query-bar");
    expect(queryBar).not.toBeNull();

    const input = screen.getByLabelText("Agent query input") as HTMLTextAreaElement;
    fireEvent.change(input, {
      target: { value: "Use this file", selectionStart: "Use this file".length },
    });

    const payload = encodeContextDragPayload({
      fileId: "file-app",
      fromSection: "files",
      name: "index.tsx",
      kind: "code",
      token: "src/app/index.tsx",
      label: "index.tsx",
      detail: "src/app/index.tsx",
    });
    const dataTransfer = {
      files: [],
      types: [CONTEXT_FILE_DRAG_MIME, "text/plain"],
      getData: (type: string) => (type === CONTEXT_FILE_DRAG_MIME || type === "text/plain" ? payload : ""),
    };

    fireEvent.drop(queryBar as Element, { dataTransfer });

    expect(await screen.findByText("@index.tsx")).toBeInTheDocument();

    rerender(<QueryBar onSubmit={onSubmit} projectId="project-b" />);

    await waitFor(() => {
      expect(screen.queryByText("@index.tsx")).not.toBeInTheDocument();
      expect((screen.getByLabelText("Agent query input") as HTMLTextAreaElement).value).toBe("");
    });

    fireEvent.click(screen.getByLabelText("Send query"));
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("ignores stale tool suggestions after switching projects", async () => {
    let resolveProjectATools: (value: unknown) => void = () => {};
    const onSubmit = vi.fn();
    mockedListTools
      .mockImplementationOnce(() => new Promise((resolve) => {
        resolveProjectATools = resolve;
      }) as never)
      .mockResolvedValueOnce({
        tools: [
          {
            id: "project_b_tool",
            name: "Project B Tool",
            description: "Only valid in project B.",
            enabled: true,
          },
        ],
      } as never);

    const { rerender } = render(<QueryBar onSubmit={onSubmit} projectId="project-a" />);

    await waitFor(() => {
      expect(mockedListTools).toHaveBeenCalledWith(
        { projectId: "project-a" },
        expect.any(AbortSignal),
      );
    });

    rerender(<QueryBar onSubmit={onSubmit} projectId="project-b" />);

    await waitFor(() => {
      expect(mockedListTools).toHaveBeenCalledWith(
        { projectId: "project-b" },
        expect.any(AbortSignal),
      );
    });

    await act(async () => {
      resolveProjectATools({
        tools: [
          {
            id: "project_a_tool",
            name: "Project A Tool",
            description: "Should not leak after project switch.",
            enabled: true,
          },
        ],
      });
      await Promise.resolve();
    });

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "#project", selectionStart: 8 } });

    expect(screen.queryByText("#project_a_tool")).not.toBeInTheDocument();
    expect(await screen.findByText("#project_b_tool")).toBeInTheDocument();
  });

  it("accepts dropped external files and submits them as attachments", async () => {
    const onSubmit = vi.fn();
    const { container } = render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const queryBar = container.querySelector(".query-bar");
    expect(queryBar).not.toBeNull();

    const file = new File(["# hello\n"], "notes.md", { type: "text/markdown" });
    const dataTransfer = {
      files: [file],
      types: ["Files"],
      getData: () => "",
    };

    fireEvent.drop(queryBar as Element, { dataTransfer });

    expect(await screen.findByText("Dropped 1 file reference.")).toBeInTheDocument();
    expect(screen.getByText("@notes.md")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Send query"));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));

    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      parts: Array<{ type: string; text?: string; mime?: string; filename?: string }>;
      references: Array<{ trigger: string; kind: string; token: string; label: string }>;
    };
    expect(payload.text).toBe("@notes.md");
    expect(payload.parts[0]).toEqual({ type: "text", text: "@notes.md" });
    expect(payload.parts[1]).toMatchObject({
      type: "file",
      mime: "text/markdown",
      filename: "notes.md",
    });
    expect(payload.references).toEqual([
      { trigger: "@", kind: "file", token: "notes.md", label: "notes.md" },
    ]);
  });

  it("formats nested provider model tokens through the shared runtime presenter", async () => {
    render(
      <QueryBar
        model="nvidia/openai/gpt-oss-120b"
        modelOptions={["nvidia/openai/gpt-oss-120b"]}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    expect(screen.getByRole("button", { name: "workspace-query-input-model" })).toHaveTextContent(
      "openai/gpt-oss-120b · NVIDIA",
    );
  });

  it("moves style, agent type, access, memory, and tooling into Options while keeping thinking visible", async () => {
    render(
      <QueryBar
        accessScope="project"
        accessScopeOptions={[
          { label: "Current Project", value: "project" },
          { label: "All Projects", value: "workspace" },
        ]}
        capabilitySelection={["use_existing_tools", "create_tools"]}
        capabilitySelectionOptions={[
          { label: "Use Existing Tools", value: "use_existing_tools" },
          { label: "Create Tools", value: "create_tools" },
        ]}
        continuationMode="reply_once"
        continuationModeOptions={[
          { label: "Reply once", value: "reply_once" },
          { label: "Nonstop", value: "nonstop" },
        ]}
        memoryScope="session"
        memoryScopeOptions={[
          { label: "Current Session", value: "session" },
          { label: "Current Project", value: "project" },
        ]}
        onSubmit={vi.fn()}
        controlPolicy="forge_chooses"
        controlPolicyOptions={[
          { label: "Forge Chooses", value: "forge_chooses" },
          { label: "I Choose", value: "i_choose" },
        ]}
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    expect(screen.queryByRole("button", { name: "workspace-query-input-control-policy" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "workspace-query-input-taskation-mode" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "workspace-query-input-access-scope" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "workspace-query-input-memory-scope" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "workspace-query-input-thinking-level" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    // Default Simple (IRB off): Decision Policy is hidden — only meaningful with IRB on.
    expect(screen.getByText("IRB mode")).toBeInTheDocument();
    expect(screen.getByText("Off (Simple)")).toBeInTheDocument();
    expect(screen.getByText("On (IRB)")).toBeInTheDocument();
    expect(screen.queryByText("Decision Policy")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "workspace-query-input-control-policy" })).not.toBeInTheDocument();
    expect(screen.getByText("Run Policy")).toBeInTheDocument();
    expect(screen.getByText("Permitted Capabilities")).toBeInTheDocument();
    expect(screen.getByText("Auto summarize old context")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "workspace-query-input-continuation-mode" })).toHaveTextContent("Reply once");
    expect(screen.getByRole("button", { name: "workspace-query-input-taskation-mode" })).toHaveTextContent("Single");
    expect(screen.getByRole("button", { name: "workspace-query-input-complete-timeout" })).toHaveTextContent("5 min");
    expect(screen.getByRole("button", { name: "workspace-query-input-access-scope" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "workspace-query-input-memory-scope" })).toBeInTheDocument();
    expect(screen.getByText("Use Existing Tools")).toBeInTheDocument();
    expect(screen.getByText("Controls what Forge may read for this turn. New saved context still writes to this project.")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("On (IRB)"));
    expect(screen.getByText("Decision Policy")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "workspace-query-input-control-policy" })).toHaveTextContent("Forge Chooses");
    fireEvent.click(screen.getByLabelText("Off (Simple)"));

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-thinking-level" }));
    expect(screen.queryByPlaceholderText("Search levels...")).not.toBeInTheDocument();
  });

  it("renders Don't Stop toggle and capping controls in Options", async () => {
    let dontStop = false;
    let toolHops = 24;
    const { rerender } = render(
      <QueryBar
        dontStop={dontStop}
        maxToolHops={toolHops}
        maxPulses={24}
        maxNodes={16}
        onChangeDontStop={(val) => {
          dontStop = val;
        }}
        onChangeMaxToolHops={(val) => {
          toolHops = val;
        }}
        onSubmit={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByText("Don't Stop (No Caps)")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-dont-stop")).not.toBeChecked();
    expect(screen.getByRole("button", { name: "workspace-query-input-max-tool-hops" })).toHaveTextContent("24 hops");
    expect(screen.getByRole("button", { name: "workspace-query-input-max-pulses" })).toHaveTextContent("24 pulses");
    expect(screen.getByRole("button", { name: "workspace-query-input-max-nodes" })).toHaveTextContent("16 nodes");

    // Click Don't Stop checkbox
    fireEvent.click(screen.getByLabelText("workspace-query-input-dont-stop"));
    expect(dontStop).toBe(true);

    // Rerender with dontStop = true
    rerender(
      <QueryBar
        dontStop={true}
        maxToolHops={toolHops}
        maxPulses={24}
        maxNodes={16}
        onSubmit={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("workspace-query-input-dont-stop")).toBeChecked();
    expect(screen.queryByRole("button", { name: "workspace-query-input-max-tool-hops" })).not.toBeInTheDocument();
  });

  it("renders Self Read toggle and reflects the value back", async () => {
    let selfRead = false;
    const { rerender } = render(
      <QueryBar
        selfRead={selfRead}
        onChangeSelfRead={(val) => {
          selfRead = val;
        }}
        onSubmit={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByText("Self Read")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-self-read")).not.toBeChecked();

    fireEvent.click(screen.getByLabelText("workspace-query-input-self-read"));
    expect(selfRead).toBe(true);

    // The value must flow back down for the controlled checkbox to stick.
    rerender(
      <QueryBar
        selfRead={true}
        onSubmit={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("workspace-query-input-self-read")).toBeChecked();
  });

  it("allows the permitted capability selector to send an explicit empty set", async () => {
    const observedSelections: string[][] = [];

    function Harness() {
      const [selection, setSelection] = React.useState(["use_existing_tools", "create_tools"]);
      return (
        <QueryBar
          capabilitySelection={selection}
          capabilitySelectionOptions={[
            { label: "Use Existing Tools", value: "use_existing_tools" },
            { label: "Create Tools", value: "create_tools" },
          ]}
          onChangeCapabilitySelection={(nextSelection) => {
            observedSelections.push(nextSelection);
            setSelection(nextSelection);
          }}
          onSubmit={vi.fn()}
        />
      );
    }

    render(<Harness />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.click(screen.getByLabelText("Use Existing Tools"));
    fireEvent.click(screen.getByLabelText("Create Tools"));

    expect(observedSelections).toEqual([
      ["create_tools"],
      [],
    ]);
  });

  it("shows Decision Policy only when IRB mode is on", async () => {
    render(
      <QueryBar
        onSubmit={vi.fn()}
        controlPolicy="forge_chooses"
        controlPolicyOptions={[
          { label: "Forge Chooses", value: "forge_chooses" },
          { label: "I Choose", value: "i_choose" },
        ]}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "Options" }));

    // Retired labels stay gone; current contract is Off/On.
    expect(screen.queryByText("Simple mode")).not.toBeInTheDocument();
    expect(screen.queryByText("Show IRB")).not.toBeInTheDocument();
    expect(screen.getByText("IRB mode")).toBeInTheDocument();
    expect(screen.queryByText("Decision Policy")).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("On (IRB)"));
    expect(screen.getByText("Decision Policy")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "workspace-query-input-control-policy" })).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Off (Simple)"));
    expect(screen.queryByText("Decision Policy")).not.toBeInTheDocument();
  });

  it("opens the model dropdown for /model without submitting to chat", async () => {
    const onSubmit = vi.fn();
    render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        onSubmit={onSubmit}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/mod", selectionStart: 4 } });

    expect(await screen.findByText("/model")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).not.toHaveBeenCalled();
    expect(await screen.findByPlaceholderText("Search models...")).toBeInTheDocument();
  });

  it("opens the thinking level dropdown for /thinking without submitting to chat", async () => {
    const onSubmit = vi.fn();
    render(
      <QueryBar
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onSubmit={onSubmit}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/thi", selectionStart: 4 } });

    expect(await screen.findByText("/thinking")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).not.toHaveBeenCalled();
    expect(await screen.findByRole("option", { name: "low" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "medium" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "high" })).toBeInTheDocument();
  });

  it("persists and applies a right-clicked default model", async () => {
    const onChangeModel = vi.fn();
    render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        onChangeModel={onChangeModel}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-model" }));
    const miniOption = await screen.findByRole("option", { name: "gpt-5-mini · OpenAI · Tools" });
    fireEvent.contextMenu(miniOption);
    fireEvent.click(await screen.findByRole("button", { name: "Set as default" }));

    expect(window.localStorage.getItem(QUERY_DEFAULT_MODEL_STORAGE_KEY)).toBe("openai/gpt-5-mini");
    expect(onChangeModel).toHaveBeenCalledWith("openai/gpt-5-mini");
  });

  it("restores a saved default model and marks it in the dropdown", async () => {
    window.localStorage.setItem(QUERY_DEFAULT_MODEL_STORAGE_KEY, "openai/gpt-5-mini");
    const onChangeModel = vi.fn();
    render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        onChangeModel={onChangeModel}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());
    await waitFor(() => expect(onChangeModel).toHaveBeenCalledWith("openai/gpt-5-mini"));

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-model" }));
    expect(await screen.findByRole("option", { name: "gpt-5-mini · OpenAI · Tools" })).toHaveTextContent("(default)");
  });

  it("keeps compact toolbar triggers free of default badges while marking dropdown options", async () => {
    render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5"]}
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const modelTrigger = screen.getByRole("button", { name: "workspace-query-input-model" });
    const thinkingTrigger = screen.getByRole("button", { name: "workspace-query-input-thinking-level" });

    expect(modelTrigger).toHaveTextContent("gpt-5 · OpenAI · Tools");
    expect(modelTrigger).not.toHaveTextContent("(default)");
    expect(thinkingTrigger).toHaveTextContent("medium");
    expect(thinkingTrigger).not.toHaveTextContent("(default)");

    fireEvent.click(modelTrigger);
    expect(await screen.findByRole("option", { name: "gpt-5 · OpenAI · Tools" })).toHaveTextContent("(default)");
    fireEvent.click(modelTrigger);

    fireEvent.click(thinkingTrigger);
    expect(await screen.findByRole("option", { name: "medium" })).toHaveTextContent("(default)");
  });

  it("waits to restore a saved default model until the provider catalog includes it", async () => {
    window.localStorage.setItem(QUERY_DEFAULT_MODEL_STORAGE_KEY, "openai/gpt-5.5");
    const onChangeModel = vi.fn();
    const { rerender } = render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        onChangeModel={onChangeModel}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());
    expect(onChangeModel).not.toHaveBeenCalled();

    rerender(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini", "openai/gpt-5.5"]}
        onChangeModel={onChangeModel}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(onChangeModel).toHaveBeenCalledWith("openai/gpt-5.5"));
  });

  it("persists and applies a right-clicked default thinking level", async () => {
    const onChangeThinking = vi.fn();
    render(
      <QueryBar
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-thinking-level" }));
    const highOption = await screen.findByRole("option", { name: "high" });
    fireEvent.contextMenu(highOption);
    fireEvent.click(await screen.findByRole("button", { name: "Set as default" }));

    expect(window.localStorage.getItem(QUERY_DEFAULT_THINKING_STORAGE_KEY)).toBe("high");
    expect(JSON.parse(window.localStorage.getItem(QUERY_MODEL_THINKING_DEFAULTS_STORAGE_KEY) ?? "{}")).toEqual({
      "openai/gpt-5": "high",
    });
    expect(onChangeThinking).toHaveBeenCalledWith("high");
  });

  it("applies a model's own default thinking when switching to it", async () => {
    const onChangeModel = vi.fn();
    const onChangeThinking = vi.fn();
    const { rerender } = render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onChangeModel={onChangeModel}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-thinking-level" }));
    fireEvent.contextMenu(await screen.findByRole("option", { name: "high" }));
    fireEvent.click(await screen.findByRole("button", { name: "Set as default" }));

    rerender(
      <QueryBar
        model="openai/gpt-5-mini"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        thinking="low"
        thinkingOptions={["low", "medium", "high"]}
        onChangeModel={onChangeModel}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );

    onChangeThinking.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-model" }));
    fireEvent.click(await screen.findByRole("option", { name: "gpt-5 · OpenAI · Tools" }));
    expect(onChangeModel).toHaveBeenCalledWith("openai/gpt-5");
    expect(onChangeThinking).toHaveBeenCalledWith("high");
  });

  it("favourites a model from right-click, pins it above a divider, and cycles with Ctrl+M", async () => {
    const onChangeModel = vi.fn();
    render(
      <QueryBar
        model="openai/gpt-5"
        modelOptions={["openai/gpt-5", "openai/gpt-5-mini"]}
        onChangeModel={onChangeModel}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-model" }));
    const miniOption = await screen.findByRole("option", { name: "gpt-5-mini · OpenAI · Tools" });
    fireEvent.contextMenu(miniOption);
    fireEvent.click(await screen.findByRole("button", { name: "Favourite" }));

    expect(JSON.parse(window.localStorage.getItem(QUERY_FAVORITE_MODELS_STORAGE_KEY) ?? "[]")).toEqual([
      "openai/gpt-5-mini",
    ]);

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-model" }));
    const options = await screen.findAllByRole("option");
    expect(options[0]).toHaveTextContent("gpt-5-mini · OpenAI · Tools");
    expect(options[1]).toHaveTextContent("gpt-5 · OpenAI · Tools");
    expect(screen.getByRole("separator")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "m", ctrlKey: true });
    expect(onChangeModel).toHaveBeenCalledWith("openai/gpt-5-mini");
  });

  it("keeps /thinking click-opened dropdown keyboard selectable with arrows and enter", async () => {
    const onChangeThinking = vi.fn();
    render(
      <QueryBar
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/thi", selectionStart: 4 } });

    fireEvent.click(await screen.findByText("/thinking"));

    const trigger = screen.getByRole("button", { name: "workspace-query-input-thinking-level" });
    await waitFor(() => expect(trigger).toHaveFocus());

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    fireEvent.keyDown(trigger, { key: "Enter" });

    expect(onChangeThinking).toHaveBeenCalledWith("high");
  });

  it("cycles model thinking with Ctrl+E and exposes editable shortcuts in Options", async () => {
    const onChangeThinking = vi.fn();
    render(
      <QueryBar
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.keyDown(window, { key: "e", ctrlKey: true });
    expect(onChangeThinking).toHaveBeenCalledWith("high");

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.click(screen.getByRole("tab", { name: /Keyboard Shortcuts/i }));

    const shortcutInput = screen.getByLabelText("workspace-query-input-shortcut-cycleThinking");
    expect(shortcutInput).toHaveValue("Ctrl+E");
    expect(screen.getByLabelText("workspace-query-input-shortcut-cycleFavoriteModels")).toHaveValue("Ctrl+M");

    fireEvent.keyDown(shortcutInput, { key: "y", ctrlKey: true, shiftKey: true });

    await waitFor(() => expect(shortcutInput).toHaveValue("Ctrl+Shift+Y"));
    expect(JSON.parse(window.localStorage.getItem(QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY) ?? "{}")).toMatchObject({
      cycleThinking: "Ctrl+Shift+Y",
    });

    onChangeThinking.mockClear();
    fireEvent.keyDown(window, { key: "e", ctrlKey: true });
    expect(onChangeThinking).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: "y", ctrlKey: true, shiftKey: true });
    expect(onChangeThinking).toHaveBeenCalledWith("high");
  });

  it("never keeps a chord the browser reserves (a stored Ctrl+T falls back to the default)", async () => {
    window.localStorage.setItem(
      QUERY_KEYBOARD_SHORTCUT_STORAGE_KEY,
      JSON.stringify({ cycleThinking: "Ctrl+T", cycleFavoriteModels: "Ctrl+M" }),
    );
    const onChangeThinking = vi.fn();
    render(
      <QueryBar
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
        onChangeThinking={onChangeThinking}
        onSubmit={vi.fn()}
      />,
    );
    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.keyDown(window, { key: "e", ctrlKey: true });
    expect(onChangeThinking).toHaveBeenCalledWith("high");

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.click(screen.getByRole("tab", { name: /Keyboard Shortcuts/i }));
    const shortcutInput = screen.getByLabelText("workspace-query-input-shortcut-cycleThinking");
    expect(shortcutInput).toHaveValue("Ctrl+E");
    fireEvent.keyDown(shortcutInput, { key: "w", ctrlKey: true });
    expect(shortcutInput).toHaveValue("Ctrl+E");
  });

  it("executes non-local active slash suggestions on enter without requiring a second submit", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/sha", selectionStart: 4 } });

    expect(await screen.findByText("/share")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith("/share");
    });
  });

  it("keeps typing in the query input after focus drifts away", async () => {
    const onSubmit = vi.fn();
    render(
      <div>
        <QueryBar onSubmit={onSubmit} />
        <button type="button">Outside</button>
      </div>,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input") as HTMLTextAreaElement;
    const outsideButton = screen.getByRole("button", { name: "Outside" });

    outsideButton.focus();
    expect(document.activeElement).toBe(outsideButton);

    fireEvent.keyDown(window, { key: "h" });

    await waitFor(() => {
      expect(input.value).toBe("h");
      expect(document.activeElement).toBe(input);
    });
  });

  it("keeps the input editable while submit is temporarily blocked", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} submitDisabled={true} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input") as HTMLTextAreaElement;
    const sendButton = screen.getByLabelText("Send query") as HTMLButtonElement;

    fireEvent.change(input, { target: { value: "keep typing" } });

    expect(input.value).toBe("keep typing");
    expect(sendButton.disabled).toBe(true);

    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("allows slash commands while submit is temporarily blocked", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} submitDisabled={true} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input") as HTMLTextAreaElement;
    const sendButton = screen.getByLabelText("Send query") as HTMLButtonElement;

    fireEvent.change(input, { target: { value: "/models" } });

    expect(input.value).toBe("/models");
    expect(sendButton.disabled).toBe(false);

    fireEvent.click(sendButton);

    expect(onSubmit).toHaveBeenCalledWith("/models");
  });

  it("submits slash commands with Enter while submit is temporarily blocked", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} submitDisabled={true} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input") as HTMLTextAreaElement;

    fireEvent.change(input, { target: { value: "/help" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).toHaveBeenCalledWith("/help");
  });

  it("accepts supported attachments and limits the file picker to readable types", async () => {
    const onSubmit = vi.fn();
    const { container } = render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();
    expect(fileInput?.getAttribute("accept") ?? "").toContain(".pdf");
    expect(fileInput?.getAttribute("accept") ?? "").toContain(".docx");
    expect(fileInput?.getAttribute("accept") ?? "").toContain(".py");
    expect(fileInput?.getAttribute("accept") ?? "").not.toContain(".zip");

    const file = new File(["# hello\n"], "notes.md", { type: "text/markdown" });
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [file] } });
    fireEvent.click(screen.getByLabelText("Send query"));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));

    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      parts: Array<{ type: string; text?: string; mime?: string; filename?: string; url?: string }>;
      references: Array<{ trigger: string; kind: string; token: string }>;
    };
    expect(payload.text).toBe("@notes.md");
    expect(payload.parts[0]).toEqual({ type: "text", text: "@notes.md" });
    expect(payload.parts[1]).toMatchObject({
      type: "file",
      mime: "text/markdown",
      filename: "notes.md",
    });
    expect(payload.references).toEqual([
      { trigger: "@", kind: "file", token: "notes.md", label: "notes.md" },
    ]);
  });

  it("rejects unsupported attachment types before submit", async () => {
    const onSubmit = vi.fn();
    const { container } = render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const file = new File(["archive"], "archive.zip", { type: "application/zip" });
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [file] } });

    expect(await screen.findByText(/Unsupported file type: archive\.zip\./)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("does not dock IRB on the query bar", async () => {
    render(
      <QueryBar
        activeIrb={makeIrbCanvas({
          irb_id: "irb.preview",
          title: "Turn continuation",
          summary: "Use quick actions below.",
        })}
        onIrbAction={vi.fn()}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    expect(screen.queryByText("Turn continuation")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Details" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Options" })).toBeInTheDocument();
  });

  it("renders the mic button in the query bar left actions", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const micButton = screen.getByRole("button", { name: "Record voice (/mic)" });
    expect(micButton).toBeInTheDocument();
    expect(micButton).toHaveAttribute("title", "Record voice (/mic)");
  });

  it("suggests /mic and intercepts it without submitting to chat", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/mi", selectionStart: 3 } });

    expect(await screen.findByText("/mic")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("suggests /voice and intercepts it without submitting to chat", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/vo", selectionStart: 3 } });

    expect(await screen.findByText("/voice")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("renders Voice reply toggle in Options and reflects onChangeVoiceReply", async () => {
    let voiceReply = false;
    const { rerender } = render(
      <QueryBar
        voiceReply={voiceReply}
        onChangeVoiceReply={(val) => {
          voiceReply = val;
        }}
        onSubmit={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    expect(screen.getByText("Voice reply")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-voice-reply")).not.toBeChecked();

    fireEvent.click(screen.getByLabelText("workspace-query-input-voice-reply"));
    expect(voiceReply).toBe(true);

    rerender(
      <QueryBar
        voiceReply={true}
        onSubmit={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("workspace-query-input-voice-reply")).toBeChecked();
  });

  it("renders Voice tab in Options with STT model selection and API key controls", async () => {
    let selectedSttModel = "whisper-large-v3-turbo";
    const onChangeSttModel = vi.fn((model: string) => {
      selectedSttModel = model;
    });

    render(
      <QueryBar
        sttModel={selectedSttModel}
        onChangeSttModel={onChangeSttModel}
        onSubmit={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Options" }));

    // Verify Voice tab button exists in the section list
    const voiceTab = screen.getByRole("tab", { name: /Voice/i });
    expect(voiceTab).toBeInTheDocument();

    // Click to activate the Voice tab
    fireEvent.click(voiceTab);

    // Verify Speech to Text and Voice Reply sections
    expect(screen.getByText("Speech to Text (Voice Input)")).toBeInTheDocument();
    expect(screen.getByText("Text to Speech (Voice Reply)")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-groq-key")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-openrouter-key")).toBeInTheDocument();
  });

  it("renders the direct audio recording button to the left of the mic button and gates on audio capability", async () => {
    const { rerender } = render(<QueryBar model="openai/gpt-5" onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    // With non-audio model, direct voice record button is disabled
    const directVoiceBtn = screen.getByRole("button", { name: "Model does not support audio input" });
    expect(directVoiceBtn).toBeInTheDocument();
    expect(directVoiceBtn).toBeDisabled();

    // Rerender with Gemini model
    rerender(<QueryBar model="google/gemini-2.5-pro" onSubmit={vi.fn()} />);

    const enabledVoiceBtn = screen.getByRole("button", { name: "Record direct audio attachment (/voice)" });
    expect(enabledVoiceBtn).toBeInTheDocument();
    expect(enabledVoiceBtn).not.toBeDisabled();
    expect(enabledVoiceBtn).toHaveAttribute("title", "Record direct audio attachment (/voice)");
  });

  it("supports attaching multiple audio files in one query", async () => {
    const onSubmit = vi.fn();
    const { container } = render(<QueryBar model="google/gemini-2.5-pro" onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const audioFile1 = new File(["audio1-bytes"], "clip1.wav", { type: "audio/wav" });
    const audioFile2 = new File(["audio2-bytes"], "clip2.mp3", { type: "audio/mp3" });

    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [audioFile1] } });
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [audioFile2] } });

    // Both audio attachment chips are visible
    expect(await screen.findByText("@clip1.wav")).toBeInTheDocument();
    expect(await screen.findByText("@clip2.mp3")).toBeInTheDocument();

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "Listen to both clips" } });

    fireEvent.click(screen.getByLabelText("Send query"));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));

    const payload = JSON.parse(String(onSubmit.mock.calls[0]?.[0] ?? "{}")) as {
      text: string;
      parts: Array<{ type: string; text?: string; mime?: string; filename?: string; url?: string }>;
      references: Array<{ trigger: string; kind: string; token: string }>;
    };

    expect(payload.text).toContain("Listen to both clips");
    expect(payload.text).toContain("@clip1.wav");
    expect(payload.text).toContain("@clip2.mp3");

    const fileParts = payload.parts.filter((p) => p.type === "file");
    expect(fileParts).toHaveLength(2);
    expect(fileParts[0]).toMatchObject({
      type: "file",
      mime: "audio/wav",
      filename: "clip1.wav",
    });
    expect(fileParts[1]).toMatchObject({
      type: "file",
      mime: "audio/mp3",
      filename: "clip2.mp3",
    });
  });

  it("renders PMB tab in Options with target session mode, voice model, and auto-send controls", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "Options" }));

    const pmbTab = screen.getByRole("tab", { name: /PMB/i });
    expect(pmbTab).toBeInTheDocument();

    fireEvent.click(pmbTab);

    expect(screen.getByText("Target Session Mode")).toBeInTheDocument();
    expect(screen.getByText("Audio Capture Mode")).toBeInTheDocument();
    expect(screen.getByText("Voice Model")).toBeInTheDocument();
    expect(screen.getByText("Voice Thinking Effort")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-mic-auto-send")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-mic-voice-reply")).toBeInTheDocument();
  });
});
