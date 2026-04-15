"use client";

import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";

export type Trigger = "/" | "@" | "#";
export type AttachmentTrigger = "@" | "#";
export type AttachmentKind = "file" | "tool";

export interface DropNotice {
  tone: "info" | "error";
  text: string;
}

export interface PendingAttachment {
  key: string;
  file: File;
}

export interface AttachedReference {
  key: string;
  trigger: AttachmentTrigger;
  kind: AttachmentKind;
  token: string;
  label: string;
  detail?: string;
}

export interface CommandOption {
  name: string;
  description?: string;
}

export interface ActiveToken {
  trigger: Trigger;
  query: string;
  start: number;
  end: number;
}

export interface SuggestionOption {
  key: string;
  value: string;
  label: string;
  badge: string;
  detail?: string;
  reference?: AttachedReference;
}

export interface DockPreviewChip {
  key: string;
  label: string;
  detail?: string;
  tone: "neutral" | "interactive";
  path?: string;
  programId?: string;
  eventName?: string;
}

export interface QueryBarProps {
  disabled?: boolean;
  submitDisabled?: boolean;
  inputId?: string;
  onSubmit: (value: string) => void;
  onAttach?: (file: File) => void;
  onDraw?: () => void;
  onCycleAgent?: (direction: "next" | "prev") => void;
  searchFiles?: (query: string, includeDirectories?: boolean) => Promise<string[]>;
  enableOpenCodeAutocomplete?: boolean;
  mode?: string;
  model?: string;
  thinking?: string;
  queryMode?: string;
  executionMode?: string;
  modelOptions?: string[];
  thinkingOptions?: string[];
  queryModeOptions?: Array<{ label: string; value: string; description?: string }>;
  executionModeOptions?: Array<{ label: string; value: string; description?: string }>;
  accessScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  memoryScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  accessScope?: string;
  memoryScope?: string;
  thinkingDisabled?: boolean;
  onChangeMode?: (mode: string) => void;
  onChangeModel?: (model: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onChangeQueryMode?: (mode: string) => void;
  onChangeExecutionMode?: (mode: string) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  projectId?: string | null;
  showModeTabs?: boolean;
  activeInteraction?: ResponseInteractionCanvas | null;
  onInteractionSubmit?: (
    canvas: ResponseInteractionCanvas,
    action: InteractionAction,
    state: Record<string, unknown>,
  ) => void;
}
