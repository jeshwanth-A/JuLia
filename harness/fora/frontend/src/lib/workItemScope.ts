import type { WorkItemRecord } from "@/lib/api";

const PROJECT_WORK_ITEM_STORAGE_PATTERN =
  /(?:^|\/)projects\/([^/]+)\/state\/(?:artifacts|work_items)(?:\/|$)/i;

function normalizeProjectId(value: unknown): string | null {
  const token = String(value ?? "").trim();
  return token || null;
}

function normalizeStorageRef(value: string): string {
  return value.replace(/\\/g, "/").trim();
}

export function getWorkItemProjectId(
  item: Pick<WorkItemRecord, "project_id" | "storage_ref">,
): string | null {
  const explicitProjectId = normalizeProjectId(item.project_id);
  if (explicitProjectId) {
    return explicitProjectId;
  }
  const storageRef = normalizeStorageRef(String(item.storage_ref ?? ""));
  if (!storageRef) {
    return null;
  }
  const match = storageRef.match(PROJECT_WORK_ITEM_STORAGE_PATTERN);
  if (!match?.[1]) {
    return null;
  }
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

export function filterWorkItemsForProject<
  T extends Pick<WorkItemRecord, "project_id" | "storage_ref">,
>(
  items: T[],
  projectId: string | null | undefined,
): T[] {
  const normalizedProjectId = normalizeProjectId(projectId);
  return items.filter((item) => {
    const itemProjectId = getWorkItemProjectId(item);
    if (!normalizedProjectId) {
      return itemProjectId === null;
    }
    return itemProjectId === normalizedProjectId;
  });
}
