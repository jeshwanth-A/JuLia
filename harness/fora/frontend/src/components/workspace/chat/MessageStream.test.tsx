import React, { createRef } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MessageStream } from "./MessageStream";
import type { DisplayRecord } from "./agentChatHelpers";
import type { Message, Part } from "@/types/opencode";

function createDisplayRecord(
  id: string,
  role: "user" | "assistant",
  text: string,
  timeMs: number = Date.now(),
): DisplayRecord {
  const message: Message = {
    id,
    sessionID: "session-1",
    role,
    time: { created: timeMs },
    text,
  };
  const parts: Part[] = [
    {
      type: "text",
      id: `part-${id}`,
      sessionID: "session-1",
      messageID: id,
      text,
      time: { start: timeMs, end: timeMs },
    },
  ];
  return {
    id,
    createdAtMs: timeMs,
    source: "julia",
    message,
    parts,
  };
}

describe("MessageStream Redo button", () => {
  const baseProps = {
    focusedIndex: null,
    getSavedChatMemoryNotesForMessage: () => [],
    hasModelSelection: true,
    hasProject: true,
    isFocusedMode: false,
    isGenerating: false,
    messageRefs: { current: [] },
    messagesEndRef: createRef<HTMLDivElement>(),
    needsProviderSetup: false,
    onOpenFiles: vi.fn(),
    onOpenModels: vi.fn(),
    onOpenProjects: vi.fn(),
    onClearSaved: vi.fn(),
    onDeleteSaved: vi.fn(),
    onIrbAction: vi.fn(),
    onForkThread: vi.fn(),
    onProposalApproved: vi.fn(),
    onSave: vi.fn(),
    onSubmitFollowUp: vi.fn(),
    onUpdateSaved: vi.fn(),
    scrollContainerRef: createRef<HTMLElement>(),
    sessionId: "session-1",
    sessionTitle: "Test Session",
    showFollowUpPrompt: false,
    showGovernedProgress: false,
    showIrb: false,
    showReasoning: false,
    showTokenUsage: false,
    showToolDetails: false,
    thinkingDisplay: "collapsible" as const,
  };

  it("shows Redo button under assistant response when response is present", () => {
    const onRedo = vi.fn();
    const records: DisplayRecord[] = [
      createDisplayRecord("msg-user-1", "user", "What is 2+2?", 1000),
      createDisplayRecord("msg-assistant-1", "assistant", "4", 2000),
    ];

    render(<MessageStream {...baseProps} displayRecords={records} onRedo={onRedo} />);

    const redoButtons = screen.getAllByRole("button", { name: /redo last message/i });
    expect(redoButtons).toHaveLength(1);

    // Verify it is inside the assistant message card
    const assistantCard = screen.getByText("4").closest(".workspace-message-card");
    expect(assistantCard).toContainElement(redoButtons[0]);

    fireEvent.click(redoButtons[0]);
    expect(onRedo).toHaveBeenCalledTimes(1);
  });

  it("shows Redo button below user message when there is no assistant response", () => {    const onRedo = vi.fn();
    const records: DisplayRecord[] = [
      createDisplayRecord("msg-user-1", "user", "Previous question", 1000),
      createDisplayRecord("msg-assistant-1", "assistant", "Previous answer", 2000),
      createDisplayRecord("msg-user-2", "user", "Unanswered question", 3000),
    ];

    render(<MessageStream {...baseProps} displayRecords={records} onRedo={onRedo} />);

    const redoButtons = screen.getAllByRole("button", { name: /redo last message/i });
    expect(redoButtons).toHaveLength(1);

    // Verify it is inside the last user message card
    const userCard = screen.getByText("Unanswered question").closest(".workspace-message-card");
    expect(userCard).toContainElement(redoButtons[0]);

    fireEvent.click(redoButtons[0]);
    expect(onRedo).toHaveBeenCalledTimes(1);
  });

  it("hides Redo button when generation is in progress", () => {
    const onRedo = vi.fn();
    const records: DisplayRecord[] = [
      createDisplayRecord("msg-user-1", "user", "What is 2+2?", 1000),
      createDisplayRecord("msg-assistant-1", "assistant", "4", 2000),
    ];

    render(<MessageStream {...baseProps} displayRecords={records} isGenerating onRedo={onRedo} />);

    expect(screen.queryByRole("button", { name: /redo last message/i })).not.toBeInTheDocument();
  });

  it("shows a read-aloud button on assistant messages and toggles to stop while reading", () => {
    const onReadAloud = vi.fn();
    const onStopReading = vi.fn();
    const records: DisplayRecord[] = [
      createDisplayRecord("msg-user-1", "user", "Tell me something.", 1000),
      createDisplayRecord("msg-assistant-1", "assistant", "Here is the answer.", 2000),
    ];

    const { rerender } = render(
      <MessageStream {...baseProps} displayRecords={records} onReadAloud={onReadAloud} />,
    );

    const userCard = screen.getByText("Tell me something.").closest(".workspace-message-card");
    expect(userCard).not.toBeNull();
    expect(
      userCard && userCard.querySelector('button[aria-label="Read this message aloud"]'),
    ).toBeNull();

    const readButton = screen.getByRole("button", { name: /read this message aloud/i });
    fireEvent.click(readButton);
    expect(onReadAloud).toHaveBeenCalledTimes(1);
    expect(onReadAloud.mock.calls[0]?.[0]).toMatchObject({ id: "msg-assistant-1" });

    rerender(
      <MessageStream
        {...baseProps}
        displayRecords={records}
        onReadAloud={onReadAloud}
        onStopReading={onStopReading}
        readingMessageId="msg-assistant-1"
      />,
    );

    const stopButton = screen.getByRole("button", { name: /stop reading this message aloud/i });
    fireEvent.click(stopButton);
    expect(onStopReading).toHaveBeenCalledTimes(1);
  });
});
