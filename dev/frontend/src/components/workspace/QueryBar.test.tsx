import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { listRuntimeFiles, listTools } from "@/lib/api";

import { QueryBar } from "./QueryBar";
import { CONTEXT_FILE_DRAG_MIME, encodeContextDragPayload } from "./contextDrag";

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
  listTools: vi.fn(),
}));

const mockedListRuntimeFiles = vi.mocked(listRuntimeFiles);
const mockedListTools = vi.mocked(listTools);

describe("QueryBar", () => {
  beforeEach(() => {
    mockedListRuntimeFiles.mockReset();
    mockedListTools.mockReset();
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

  it("cycles between build and plan when tab is pressed", async () => {
    const onCycleAgent = vi.fn();
    render(<QueryBar onCycleAgent={onCycleAgent} onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.keyDown(input, { key: "Tab" });
    fireEvent.keyDown(input, { key: "Tab", shiftKey: true });

    expect(onCycleAgent).toHaveBeenNthCalledWith(1, "next");
    expect(onCycleAgent).toHaveBeenNthCalledWith(2, "prev");
  });

  it("keeps the keyboard hint visible while typing a normal query", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    expect(screen.getByRole("note", { name: /Query keyboard helpers/i })).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "build the header" } });

    expect(screen.getByRole("note", { name: /Query keyboard helpers/i })).toBeInTheDocument();
  });

  it("replaces the keyboard hint with suggestions when autocomplete opens", async () => {
    render(<QueryBar onSubmit={vi.fn()} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    expect(screen.getByRole("note", { name: /Query keyboard helpers/i })).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "/mod", selectionStart: 4 } });

    expect(await screen.findByText("/models")).toBeInTheDocument();
    expect(screen.queryByRole("note", { name: /Query keyboard helpers/i })).not.toBeInTheDocument();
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

  it("keeps tooling and thinking dropdowns searchless like mode controls", async () => {
    render(
      <QueryBar
        executionMode="default"
        executionModeOptions={[
          { label: "Default", value: "default" },
          { label: "Safe", value: "safe" },
        ]}
        onSubmit={vi.fn()}
        queryMode="chat"
        queryModeOptions={[
          { label: "Chat", value: "chat" },
          { label: "Build", value: "build" },
        ]}
        thinking="medium"
        thinkingOptions={["low", "medium", "high"]}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-execution-mode" }));
    expect(screen.queryByPlaceholderText("Search...")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "workspace-query-input-thinking-level" }));
    expect(screen.queryByPlaceholderText("Search levels...")).not.toBeInTheDocument();
  });

  it("executes the active slash suggestion on enter without requiring a second submit", async () => {
    const onSubmit = vi.fn();
    render(<QueryBar onSubmit={onSubmit} />);

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    const input = screen.getByLabelText("Agent query input");
    fireEvent.change(input, { target: { value: "/mod", selectionStart: 4 } });

    expect(await screen.findByText("/models")).toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith("/models");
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

  it("shows interaction phase and response-bar preview chips inside the dock", async () => {
    const onSubmit = vi.fn();
    const openFileListener = vi.fn();
    const runProgramListener = vi.fn();
    window.addEventListener("ric:open-file", openFileListener as EventListener);
    window.addEventListener("ric:run-program", runProgramListener as EventListener);

    render(
      <QueryBar
        activeInteraction={{
          canvas_id: "canvas.preview",
          title: "Turn continuation",
          subtitle: "Use quick actions below.",
          interaction_phase: "post_execution",
          blocks: [
            {
              block_id: "file.preview",
              block_type: "file_preview",
              label: "File",
              description: "src/main.py",
              metadata: { path: "src/main.py" },
            },
            {
              block_id: "program.preview",
              block_type: "program_preview",
              label: "Program",
              description: "scripts/build.sh",
              metadata: { path: "scripts/build.sh", program_id: "program-1" },
            },
          ],
          response_bar: {
            workspace_preview_refs: ["workspace/previews/latest"],
            saved_view_refs: ["saved-view-1"],
            viewport_preview_refs: ["viewport-preview-1"],
          },
        }}
        onSubmit={onSubmit}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    expect(screen.getByText("Here's where things stand")).toBeInTheDocument();
    expect(screen.getByText("Workspace preview")).toBeInTheDocument();
    expect(screen.getByText("Saved view")).toBeInTheDocument();

    fireEvent.click(screen.getByTitle("src/main.py"));
    fireEvent.click(screen.getByTitle("scripts/build.sh"));

    expect(openFileListener).toHaveBeenCalledTimes(1);
    const openFileEvent = openFileListener.mock.calls[0]?.[0] as CustomEvent;
    expect(openFileEvent.detail).toMatchObject({ path: "src/main.py" });

    expect(runProgramListener).toHaveBeenCalledTimes(1);
    const runProgramEvent = runProgramListener.mock.calls[0]?.[0] as CustomEvent;
    expect(runProgramEvent.detail).toMatchObject({ path: "scripts/build.sh", program_id: "program-1" });

    window.removeEventListener("ric:open-file", openFileListener as EventListener);
    window.removeEventListener("ric:run-program", runProgramListener as EventListener);
  });

  it("collapses and expands dock interaction details", async () => {
    render(
      <QueryBar
        activeInteraction={{
          canvas_id: "canvas.collapse",
          title: "How should Forge handle this?",
          subtitle: "You're steering this one.",
          interaction_phase: "preflight",
          blocks: [
            {
              block_id: "summary.interaction",
              block_type: "text_block",
              label: "Forge's take",
              description: "Pick the approach that works best.",
            },
          ],
          actions: [
            {
              action_id: "action.proceed_with_recommendations",
              label: "Go with Forge's picks",
              action_type: "submit_with_recommendations",
            },
          ],
          state: {},
          recommended_state: {},
        }}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => expect(mockedListTools).toHaveBeenCalled());

    expect(screen.getByRole("button", { name: "Hide details" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go with Forge's picks" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Hide details" }));
    expect(screen.getByRole("button", { name: "Show details" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Go with Forge's picks" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show details" }));
    expect(screen.getByRole("button", { name: "Go with Forge's picks" })).toBeInTheDocument();
  });
});
