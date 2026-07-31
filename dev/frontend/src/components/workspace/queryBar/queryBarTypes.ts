"use client";

import type { ForgeIrbActionHandler, ForgeIrbCanvas } from "@/types/forgeIrb";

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
  controlPolicy?: string;
  continuationMode?: string;
  capabilitySelection?: string[];
  modelOptions?: string[];
  thinkingOptions?: string[];
  controlPolicyOptions?: Array<{ label: string; value: string; description?: string }>;
  continuationModeOptions?: Array<{ label: string; value: string; description?: string }>;
  capabilitySelectionOptions?: Array<{ label: string; value: string; description?: string }>;
  taskationModeOptions?: Array<{ label: string; value: string; description?: string; disabled?: boolean }>;
  accessScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  memoryScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  accessScope?: string;
  memoryScope?: string;
  taskationMode?: string;
  /** Empty parent/child arrays mean all models allowed. Specializations guide allocation. */
  modelAvailability?: {
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  };
  thinkingDisabled?: boolean;
  onChangeMode?: (mode: string) => void;
  onChangeModel?: (model: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onChangeControlPolicy?: (mode: string) => void;
  onChangeContinuationMode?: (mode: string) => void;
  onChangeCapabilitySelection?: (selection: string[]) => void;
  onChangeTaskationMode?: (mode: string) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  onChangeModelAvailability?: (next: {
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  }) => void;
  onOpenViews?: () => void;
  projectId?: string | null;
  workspaceReady?: boolean;
  showModeTabs?: boolean;
  submitLabel?: string;
  activeIrb?: ForgeIrbCanvas | null;
  onIrbAction?: ForgeIrbActionHandler;
}
