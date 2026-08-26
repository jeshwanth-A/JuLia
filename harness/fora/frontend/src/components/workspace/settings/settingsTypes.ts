export type PermissionState = "allow" | "ask" | "deny";
export type SaveState = "idle" | "saving" | "saved" | "error";
export type McpType = "local" | "remote";
export type TaskRoutingHeading = { name: string; default_model: string; guidance?: string };
export type OpenCodeOAuthDialogState = {
  providerID: string;
  providerName: string;
  methodIndex: number;
  methodLabel: string;
  instructions: string;
  url: string;
  mode: "auto" | "code";
};
