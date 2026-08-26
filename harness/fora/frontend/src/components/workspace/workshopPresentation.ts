export type WorkshopPhaseId = "capturing" | "creating" | "cultivating" | "verifying" | "continuing";

export interface WorkshopPhase {
  id: WorkshopPhaseId;
  label: string;
}

export interface TruthEntryLike {
  state: string;
  label?: string;
  description?: string;
  detail?: string;
  tool_id?: string;
  tool_name?: string;
  timestamp?: string;
}

export const WORKSHOP_PHASES: WorkshopPhase[] = [
  { id: "capturing", label: "Capturing" },
  { id: "creating", label: "Creating" },
  { id: "cultivating", label: "Cultivating" },
  { id: "verifying", label: "Verifying" },
  { id: "continuing", label: "Continuing" },
];

export function titleCaseWords(value: string): string {
  return value
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function workshopPhaseForTruthState(state: string): WorkshopPhaseId {
  switch (state.trim().toLowerCase()) {
    case "changed":
      return "creating";
    case "attempted":
      return "cultivating";
    case "verified":
    case "failed":
    case "blocked":
      return "verifying";
    case "next":
      return "continuing";
    case "planned":
    default:
      return "capturing";
  }
}

export function workshopPhaseForStatus(status: string): WorkshopPhaseId {
  switch (status.trim().toLowerCase()) {
    case "active":
    case "running":
    case "allocating":
    case "commanding":
    case "waiting_for_children":
    case "waiting_for_lanes":
    case "synthesizing":
      return "cultivating";
    case "complete":
    case "completed":
    case "continued":
    case "done":
    case "success":
    case "succeeded":
    case "released":
      return "continuing";
    case "blocked":
    case "budget_exhausted":
    case "failed":
    case "error":
      return "verifying";
    case "filled":
    case "waiting":
    case "paused":
      return "continuing";
    case "submitted":
    case "nonstop_active":
      return "cultivating";
    default:
      return "capturing";
  }
}

export function phaseLabel(phase: WorkshopPhaseId): string {
  return WORKSHOP_PHASES.find((item) => item.id === phase)?.label ?? "Capturing";
}

export function dominantTruthState(entries: TruthEntryLike[]): string {
  const last = entries.length > 0 ? entries[entries.length - 1]?.state : undefined;
  return typeof last === "string" && last.trim() ? last.trim().toLowerCase() : "planned";
}

export function workshopPhaseForTruthEntries(entries: TruthEntryLike[], fallbackStatus: string): WorkshopPhaseId {
  if (entries.length > 0) {
    return workshopPhaseForTruthState(dominantTruthState(entries));
  }
  return workshopPhaseForStatus(fallbackStatus);
}

export function truthStateLabel(state: string): string {
  return titleCaseWords(state || "planned");
}

export function truthStateMicroLabel(state: string): string {
  return phaseLabel(workshopPhaseForTruthState(state));
}

export function truthEntryLabel(entry: TruthEntryLike): string {
  return String(entry.label || entry.description || entry.tool_name || entry.tool_id || entry.state || "").trim();
}

export function truthEntryDetail(entry: TruthEntryLike): string {
  const detail = String(entry.detail || "").trim();
  const tool = String(entry.tool_name || entry.tool_id || "").trim();
  if (detail && tool) return `${detail} (${tool})`;
  return detail || tool;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

export function normalizeTruthEntries(value: unknown): TruthEntryLike[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .filter(isRecord)
    .map((entry) => ({
      state: asString(entry.state) || "planned",
      label: asString(entry.label) || undefined,
      description: asString(entry.description) || undefined,
      detail: asString(entry.detail) || undefined,
      tool_id: asString(entry.tool_id) || undefined,
      tool_name: asString(entry.tool_name) || undefined,
      timestamp: asString(entry.timestamp) || undefined,
    }));
}

export function truthEntriesFromRecord(actionTruth: Record<string, unknown>): TruthEntryLike[] {
  return normalizeTruthEntries(actionTruth.states);
}

export function truthSummaryFromRecord(actionTruth: Record<string, unknown>): string {
  return asString(actionTruth.summary) || asString(actionTruth.description) || asString(actionTruth.detail);
}

export function resourceKindLabel(kind: string): string {
  switch (kind.trim().toLowerCase()) {
    case "file":
    case "artifact":
    case "patch":
    case "report":
      return "Files";
    case "runnable_file":
      return "Run";
    case "tool":
    case "tool_output":
      return "Tools";
    case "option":
      return "Options";
    case "verification":
      return "Verification";
    case "command_ledger":
    case "command_conflicts":
    case "command_leases":
    case "super_multi_agent_graph":
      return "Governance";
    default:
      return titleCaseWords(kind || "Resource");
  }
}
