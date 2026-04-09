/** Frozen block types from response_interaction_v1.py */
export type InteractionBlockType =
  | "choice_group"
  | "toggle"
  | "config_form"
  | "image"
  | "model_preview"
  | "video"
  | "workspace_preview"
  | "file_preview"
  | "artifact_preview"
  | "card"
  | "section"
  | "container"
  | "tool_approval"
  | "text_block"
  | "program_preview";

/** Frozen action types from response_interaction_v1.py */
export type InteractionActionType =
  | "continue_with_selection"
  | "apply_default"
  | "apply_selection"
  | "approve_tools"
  | "deny_tools"
  | "submit_with_recommendations";

export interface InteractionOption {
  option_id: string;
  label: string;
  value?: unknown;
  description?: string;
  selected?: boolean;
  disabled?: boolean;
  metadata?: Record<string, unknown>;
}

export interface InteractionField {
  field_id: string;
  label: string;
  field_type?: "string" | "number" | "boolean" | "choice" | "multi_choice" | string;
  value?: unknown;
  default?: unknown;
  /** AI-recommended value for this field */
  recommendation?: unknown;
  required?: boolean;
  description?: string;
  placeholder?: string;
  options?: InteractionOption[];
  metadata?: Record<string, unknown>;
}

export interface InteractionAction {
  action_id: string;
  label: string;
  action_type?: InteractionActionType | string;
  prompt?: string;
  state_patch?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
}

export interface InteractionBlock {
  block_id: string;
  block_type: InteractionBlockType | string;
  label?: string;
  description?: string;
  content?: string;
  state_key?: string | null;
  mode?: string;
  value?: unknown;
  options?: InteractionOption[];
  fields?: InteractionField[];
  items?: InteractionBlock[];
  media?: Record<string, unknown>;
  children?: string[];
  metadata?: Record<string, unknown>;
  /** When true, block supports double-click interaction (opens file, runs program) */
  interactable?: boolean;
  /** Action to perform on double-click: "open_file", "run_program", etc. */
  open_action?: string;
}

export interface ResponseBarView {
  region?: string;
  layout?: Record<string, unknown>[];
  workspace_state_refs?: string[];
  workspace_preview_refs?: string[];
  saved_view_refs?: string[];
  viewport_preview_refs?: string[];
  reload_behavior?: string;
  relaunch_behavior?: string;
  metadata?: Record<string, unknown>;
}

export interface ResponseInteractionCanvas {
  schema?: string;
  canvas_id: string;
  session_id?: string;
  turn_id?: string;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  status?: string;
  title?: string;
  subtitle?: string;
  blocks?: InteractionBlock[];
  actions?: InteractionAction[];
  state?: Record<string, unknown>;
  /** AI-recommended state for all form fields — used by "Submit with AI Recommendations" */
  recommended_state?: Record<string, unknown>;
  response_bar?: ResponseBarView;
  rehydrate?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  /** Indicates the lifecycle phase of this interaction surface */
  interaction_phase?: "preflight" | "post_execution" | "continuation";
  updated_at?: string;
}
