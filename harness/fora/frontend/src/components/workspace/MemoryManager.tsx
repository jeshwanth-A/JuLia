"use client";

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import {
  createDurableMemory,
  deleteDurableMemory,
  deleteMemorySummary,
  deleteSavedContextNote,
  listDurableMemories,
  listMemoryAssemblyTraces,
  listMemorySummaries,
  listMemoryTombstones,
  listSavedContextNotes,
  updateDurableMemory,
  updateSavedContextNote,
  type DurableMemoryRecord,
  type MemoryAssemblyTraceRecord,
  type MemorySummaryRecord,
  type MemoryTombstoneRecord,
  type SavedContextNoteRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

import { useWorkspaceContext } from "./WorkspaceEventContexts";
import { useWorkspaceState } from "./WorkspaceStateContext";

type MemoryManagerTab =
  | "project"
  | "all-project"
  | "notes"
  | "summaries"
  | "deleted"
  | "debug";

const MEMORY_KIND_OPTIONS = [
  "project_fact",
  "user_preference",
  "project_rule",
  "workflow_rule",
  "tooling_fact",
  "correction",
  "decision",
  "constraint",
];

const SUMMARY_FIELDS = [
  ["user_goal", "Goal"],
  ["current_state", "Current state"],
  ["decisions", "Decisions"],
  ["open_tasks", "Open tasks"],
  ["constraints", "Constraints"],
  ["files_or_artifacts", "Files and artifacts"],
  ["tool_results", "Tool results"],
  ["verification_status", "Verification"],
  ["saved_context_notes", "Saved context"],
  ["mistakes_or_corrections", "Corrections"],
  ["unresolved_questions", "Open questions"],
] as const;

function sortNewest<T extends { updated_at?: string; created_at?: string }>(rows: T[]): T[] {
  return [...rows].sort((left, right) => {
    const leftTime = Date.parse(String(left.updated_at || left.created_at || ""));
    const rightTime = Date.parse(String(right.updated_at || right.created_at || ""));
    return (Number.isFinite(rightTime) ? rightTime : 0) - (Number.isFinite(leftTime) ? leftTime : 0);
  });
}

function formatDate(value?: string | null): string {
  if (!value) {
    return "never";
  }
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(parsed));
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.map((item) => String(item ?? "").trim()).filter(Boolean)
    : [];
}

function recordList(value: unknown): Array<Record<string, unknown>> {
  return Array.isArray(value)
    ? value.filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null && !Array.isArray(item))
    : [];
}

function jsonPreview(value: unknown): string {
  try {
    return JSON.stringify(value ?? {}, null, 2);
  } catch {
    return String(value ?? "");
  }
}

function summaryValue(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.map((item) => String(item ?? "").trim()).filter(Boolean);
  }
  const text = String(value ?? "").trim();
  return text ? [text] : [];
}

function EmptyState({ text }: { text: string }) {
  return <div className="memory-manager__empty">{text}</div>;
}

function RecordMeta({ children }: { children: ReactNode }) {
  return <div className="memory-manager__record-meta">{children}</div>;
}

function ProvenanceDetails({ source, sourceRefs }: { source?: unknown; sourceRefs?: unknown }) {
  return (
    <details className="memory-manager__details">
      <summary>Source and provenance</summary>
      <pre>{jsonPreview({ source, source_refs: sourceRefs })}</pre>
    </details>
  );
}

function SummaryContent({ content }: { content: Record<string, unknown> }) {
  const rows = SUMMARY_FIELDS.flatMap(([key, label]) => {
    const values = summaryValue(content[key]);
    return values.length > 0 ? [{ key, label, values }] : [];
  });
  if (rows.length === 0) {
    return <p className="memory-manager__muted">No structured summary content.</p>;
  }
  return (
    <div className="memory-manager__summary-grid">
      {rows.map((row) => (
        <div className="memory-manager__summary-row" key={row.key}>
          <span>{row.label}</span>
          <div>
            {row.values.map((value, index) => (
              <p key={`${row.key}-${index}`}>{value}</p>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function TraceViewer({ traces }: { traces: MemoryAssemblyTraceRecord[] }) {
  const sorted = useMemo(
    () => [...traces].sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at)),
    [traces],
  );
  const latestTrace = sorted[0] ?? null;

  if (!latestTrace) {
    return <EmptyState text="No assembly traces have been recorded for this project yet." />;
  }

  const tokenBudget = latestTrace.token_budget ?? {};
  const includedMemoryIds = stringList(latestTrace.included_durable_memory_ids);
  const includedSummaryIds = stringList(latestTrace.included_summary_ids);
  const includedNoteIds = stringList(latestTrace.included_note_ids);
  const excluded = recordList(latestTrace.excluded_candidates);
  const conflicts = recordList(latestTrace.conflicts);
  const blockOrder = stringList(latestTrace.prompt_block_order);

  return (
    <div className="memory-manager__debug">
      <div className="memory-manager__trace-head">
        <div>
          <span className="memory-manager__eyebrow">Latest trace</span>
          <h3>{latestTrace.turn_id}</h3>
          <p>Scope: {latestTrace.selected_memory_scope.replace(/_/g, " ")}</p>
        </div>
        <span className="memory-manager__badge">{formatDate(latestTrace.created_at)}</span>
      </div>

      <div className="memory-manager__metric-grid">
        <div><span>Memories</span><strong>{includedMemoryIds.length}</strong></div>
        <div><span>Summaries</span><strong>{includedSummaryIds.length}</strong></div>
        <div><span>Saved notes</span><strong>{includedNoteIds.length}</strong></div>
        <div><span>Excluded</span><strong>{excluded.length}</strong></div>
      </div>

      <div className="memory-manager__debug-columns">
        <section>
          <h4>Included IDs</h4>
          <pre>{jsonPreview({
            durable_memories: includedMemoryIds,
            summaries: includedSummaryIds,
            saved_notes: includedNoteIds,
            recent_messages: stringList(latestTrace.included_recent_message_ids),
          })}</pre>
        </section>
        <section>
          <h4>Token Budget</h4>
          <pre>{jsonPreview(tokenBudget)}</pre>
        </section>
        <section>
          <h4>Excluded</h4>
          <pre>{jsonPreview(excluded)}</pre>
        </section>
        <section>
          <h4>Conflicts</h4>
          <pre>{jsonPreview(conflicts)}</pre>
        </section>
      </div>

      <section className="memory-manager__prompt-order">
        <h4>Prompt Block Order</h4>
        <ol>
          {blockOrder.length > 0
            ? blockOrder.map((block, index) => <li key={`${block}-${index}`}>{block}</li>)
            : <li>No prompt block order was recorded.</li>}
        </ol>
      </section>

      {sorted.length > 1 ? (
        <details className="memory-manager__details">
          <summary>Older traces</summary>
          <div className="memory-manager__history-list">
            {sorted.slice(1, 20).map((trace) => (
              <div className="memory-manager__history-row" key={trace.id}>
                <span>{trace.turn_id}</span>
                <span>{trace.selected_memory_scope.replace(/_/g, " ")}</span>
                <span>{formatDate(trace.created_at)}</span>
              </div>
            ))}
          </div>
        </details>
      ) : null}
    </div>
  );
}

interface MemoryManagerProps {
  onClose?: () => void;
}

export function MemoryManager({ onClose }: MemoryManagerProps) {
  const {
    state: { currentProjectId },
  } = useWorkspaceState();
  const {
    state: { session },
  } = useOpenCodeContext();
  const { submitQuery } = useWorkspaceContext();

  const [activeTab, setActiveTab] = useState<MemoryManagerTab>("project");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [projectMemories, setProjectMemories] = useState<DurableMemoryRecord[]>([]);
  const [allProjectMemories, setAllProjectMemories] = useState<DurableMemoryRecord[]>([]);
  const [savedNotes, setSavedNotes] = useState<SavedContextNoteRecord[]>([]);
  const [summaries, setSummaries] = useState<MemorySummaryRecord[]>([]);
  const [deletedMemories, setDeletedMemories] = useState<DurableMemoryRecord[]>([]);
  const [deletedNotes, setDeletedNotes] = useState<SavedContextNoteRecord[]>([]);
  const [deletedSummaries, setDeletedSummaries] = useState<MemorySummaryRecord[]>([]);
  const [tombstones, setTombstones] = useState<MemoryTombstoneRecord[]>([]);
  const [assemblyTraces, setAssemblyTraces] = useState<MemoryAssemblyTraceRecord[]>([]);
  const [editingMemoryId, setEditingMemoryId] = useState<string | null>(null);
  const [memoryDraft, setMemoryDraft] = useState("");
  const [memoryKindDraft, setMemoryKindDraft] = useState(MEMORY_KIND_OPTIONS[0]);
  const [memoryTagsDraft, setMemoryTagsDraft] = useState("");
  const [editingNoteId, setEditingNoteId] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState("");
  const [newMemoryOpen, setNewMemoryOpen] = useState(false);
  const [newMemoryScope, setNewMemoryScope] = useState<"project" | "all_projects">("project");
  const [newMemoryKind, setNewMemoryKind] = useState(MEMORY_KIND_OPTIONS[0]);
  const [newMemoryContent, setNewMemoryContent] = useState("");
  const [newMemoryTags, setNewMemoryTags] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const activeSessionId = String(session?.id ?? "").trim() || null;
  const debugEnabled = process.env.NEXT_PUBLIC_JULIA_DEV_MODE === "true" || process.env.NODE_ENV !== "production";

  const replaceMemory = useCallback((nextMemory: DurableMemoryRecord) => {
    const replace = (rows: DurableMemoryRecord[]) =>
      rows.map((row) => (row.id === nextMemory.id ? nextMemory : row));
    setProjectMemories(replace);
    setAllProjectMemories(replace);
    setDeletedMemories(replace);
  }, []);

  const refresh = useCallback(() => setRefreshKey((current) => current + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const empty = { count: 0, records: [] };
        const [
          projectMemoryResponse,
          allProjectMemoryResponse,
          savedNoteResponse,
          summaryResponse,
          deletedProjectMemoryResponse,
          deletedAllProjectMemoryResponse,
          deletedNoteResponse,
          deletedSummaryResponse,
          tombstoneResponse,
          traceResponse,
        ] = await Promise.all([
          currentProjectId
            ? listDurableMemories({ projectId: currentProjectId, scope: "project", status: "active" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: DurableMemoryRecord[] }),
          listDurableMemories({ scope: "all_projects", status: "active" }, controller.signal),
          currentProjectId
            ? listSavedContextNotes({ projectId: currentProjectId, status: "active" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: SavedContextNoteRecord[] }),
          currentProjectId
            ? listMemorySummaries({ projectId: currentProjectId, status: "active" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: MemorySummaryRecord[] }),
          currentProjectId
            ? listDurableMemories({ projectId: currentProjectId, scope: "project", status: "deleted" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: DurableMemoryRecord[] }),
          listDurableMemories({ scope: "all_projects", status: "deleted" }, controller.signal),
          currentProjectId
            ? listSavedContextNotes({ projectId: currentProjectId, status: "deleted" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: SavedContextNoteRecord[] }),
          currentProjectId
            ? listMemorySummaries({ projectId: currentProjectId, status: "deleted" }, controller.signal)
            : Promise.resolve(empty as { count: number; records: MemorySummaryRecord[] }),
          listMemoryTombstones(currentProjectId ? { projectId: currentProjectId } : undefined, controller.signal),
          debugEnabled && currentProjectId
            ? listMemoryAssemblyTraces(
              { projectId: currentProjectId },
                controller.signal,
              )
            : Promise.resolve(empty as { count: number; records: MemoryAssemblyTraceRecord[] }),
        ]);

        if (cancelled || controller.signal.aborted) {
          return;
        }
        setProjectMemories(sortNewest(projectMemoryResponse.records));
        setAllProjectMemories(sortNewest(allProjectMemoryResponse.records));
        setSavedNotes(sortNewest(savedNoteResponse.records));
        setSummaries(sortNewest(summaryResponse.records));
        setDeletedMemories(sortNewest([
          ...deletedProjectMemoryResponse.records,
          ...deletedAllProjectMemoryResponse.records,
        ]));
        setDeletedNotes(sortNewest(deletedNoteResponse.records));
        setDeletedSummaries(sortNewest(deletedSummaryResponse.records));
        setTombstones(
          [...tombstoneResponse.records].sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at)),
        );
        setAssemblyTraces(
          [...traceResponse.records].sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at)),
        );
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Unable to load Forge memory."));
        }
      } finally {
        if (!cancelled && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [activeSessionId, currentProjectId, debugEnabled, refreshKey]);

  const tabs = useMemo(
    () => [
      { id: "project" as const, label: "Project Memories", count: projectMemories.length },
      { id: "all-project" as const, label: "All-Project Memories", count: allProjectMemories.length },
      { id: "notes" as const, label: "Saved Context Notes", count: savedNotes.length },
      { id: "summaries" as const, label: "Summaries", count: summaries.length },
      {
        id: "deleted" as const,
        label: "Deleted/History",
        count: deletedMemories.length + deletedNotes.length + deletedSummaries.length + tombstones.length,
      },
      ...(debugEnabled
        ? [{ id: "debug" as const, label: "Memory Debug", count: assemblyTraces.length }]
        : []),
    ],
    [
      allProjectMemories.length,
      assemblyTraces.length,
      debugEnabled,
      deletedMemories.length,
      deletedNotes.length,
      deletedSummaries.length,
      projectMemories.length,
      savedNotes.length,
      summaries.length,
      tombstones.length,
    ],
  );

  const askProjectMemory = useCallback(() => {
    if (!currentProjectId) {
      toast.error("Select a project before asking Forge about project memory.");
      return;
    }
    submitQuery(
      "What do you remember about this project? Separate durable memories, saved context notes, summaries, and any conflicts or exclusions that matter.",
    );
    onClose?.();
  }, [currentProjectId, onClose, submitQuery]);

  const beginMemoryEdit = useCallback((memory: DurableMemoryRecord) => {
    setEditingMemoryId(memory.id);
    setMemoryDraft(memory.content);
    setMemoryKindDraft(memory.kind || MEMORY_KIND_OPTIONS[0]);
    setMemoryTagsDraft((memory.tags ?? []).join(", "));
  }, []);

  const cancelMemoryEdit = useCallback(() => {
    setEditingMemoryId(null);
    setMemoryDraft("");
    setMemoryTagsDraft("");
  }, []);

  const saveMemoryEdit = useCallback(async (memory: DurableMemoryRecord) => {
    const content = memoryDraft.trim();
    if (!content) {
      toast.error("Memory content cannot be empty.");
      return;
    }
    try {
      const response = await updateDurableMemory(memory.id, {
        content,
        kind: memoryKindDraft,
        tags: memoryTagsDraft.split(",").map((tag) => tag.trim()).filter(Boolean),
      });
      replaceMemory(response.record);
      cancelMemoryEdit();
      toast.success("Memory updated.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not update memory."));
    }
  }, [cancelMemoryEdit, memoryDraft, memoryKindDraft, memoryTagsDraft, replaceMemory]);

  const toggleMemoryFlag = useCallback(async (
    memory: DurableMemoryRecord,
    key: "pinned" | "deprioritized" | "injection_disabled",
    value: boolean,
  ) => {
    try {
      const response = await updateDurableMemory(memory.id, { [key]: value });
      replaceMemory(response.record);
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not update memory controls."));
    }
  }, [replaceMemory]);

  const deleteMemory = useCallback(async (memory: DurableMemoryRecord) => {
    const shouldDelete = typeof window === "undefined" || window.confirm("Delete this memory and create a tombstone?");
    if (!shouldDelete) {
      return;
    }
    try {
      const response = await deleteDurableMemory(memory.id);
      setProjectMemories((rows) => rows.filter((row) => row.id !== memory.id));
      setAllProjectMemories((rows) => rows.filter((row) => row.id !== memory.id));
      setDeletedMemories((rows) => sortNewest([response.memory, ...rows.filter((row) => row.id !== memory.id)]));
      const tombstone = response.tombstone;
      if (tombstone) {
        setTombstones((rows) => [tombstone, ...rows]);
      }
      toast.success("Memory deleted and tombstoned.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete memory."));
    }
  }, []);

  const createMemory = useCallback(async () => {
    const content = newMemoryContent.trim();
    if (!content) {
      toast.error("Memory content cannot be empty.");
      return;
    }
    if (newMemoryScope === "project" && !currentProjectId) {
      toast.error("Select a project before saving project memory.");
      return;
    }
    try {
      const response = await createDurableMemory({
        project_id: newMemoryScope === "project" ? currentProjectId : null,
        scope: newMemoryScope,
        kind: newMemoryKind,
        content,
        tags: newMemoryTags.split(",").map((tag) => tag.trim()).filter(Boolean),
        confidence: 1,
        importance: newMemoryScope === "all_projects" ? 0.7 : 0.8,
        source: {
          kind: "manual_manager_edit",
          project_id: currentProjectId,
          session_id: activeSessionId,
        },
      });
      if (response.record.scope === "all_projects") {
        setAllProjectMemories((rows) => sortNewest([response.record, ...rows]));
      } else {
        setProjectMemories((rows) => sortNewest([response.record, ...rows]));
      }
      setNewMemoryContent("");
      setNewMemoryTags("");
      setNewMemoryOpen(false);
      toast.success("Memory created.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not create memory."));
    }
  }, [activeSessionId, currentProjectId, newMemoryContent, newMemoryKind, newMemoryScope, newMemoryTags]);

  const beginNoteEdit = useCallback((note: SavedContextNoteRecord) => {
    setEditingNoteId(note.id);
    setNoteDraft(note.content);
  }, []);

  const saveNoteEdit = useCallback(async (note: SavedContextNoteRecord) => {
    const content = noteDraft.trim();
    if (!content) {
      toast.error("Saved context cannot be empty.");
      return;
    }
    try {
      const response = await updateSavedContextNote(note.id, { content });
      setSavedNotes((rows) => sortNewest(rows.map((row) => (row.id === note.id ? response.record : row))));
      setEditingNoteId(null);
      setNoteDraft("");
      toast.success("Saved context updated.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not update saved context."));
    }
  }, [noteDraft]);

  const deleteNote = useCallback(async (note: SavedContextNoteRecord) => {
    const shouldDelete = typeof window === "undefined" || window.confirm("Delete this saved context note?");
    if (!shouldDelete) {
      return;
    }
    try {
      const response = await deleteSavedContextNote(note.id);
      setSavedNotes((rows) => rows.filter((row) => row.id !== note.id));
      setDeletedNotes((rows) => sortNewest([response.note, ...rows.filter((row) => row.id !== note.id)]));
      const tombstone = response.tombstone;
      if (tombstone) {
        setTombstones((rows) => [tombstone, ...rows]);
      }
      toast.success("Saved context deleted.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete saved context."));
    }
  }, []);

  const deleteSummary = useCallback(async (summary: MemorySummaryRecord) => {
    const shouldDelete = typeof window === "undefined" || window.confirm("Delete this summary?");
    if (!shouldDelete) {
      return;
    }
    try {
      const response = await deleteMemorySummary(summary.id);
      setSummaries((rows) => rows.filter((row) => row.id !== summary.id));
      setDeletedSummaries((rows) => sortNewest([response.summary, ...rows.filter((row) => row.id !== summary.id)]));
      const tombstone = response.tombstone;
      if (tombstone) {
        setTombstones((rows) => [tombstone, ...rows]);
      }
      toast.success("Summary deleted.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete summary."));
    }
  }, []);

  const renderMemoryList = (rows: DurableMemoryRecord[], emptyText: string, readOnly = false) => {
    if (rows.length === 0) {
      return <EmptyState text={emptyText} />;
    }
    return (
      <div className="memory-manager__record-list">
        {rows.map((memory) => {
          const isEditing = editingMemoryId === memory.id;
          return (
            <article className="memory-manager__record" key={memory.id}>
              <div className="memory-manager__record-top">
                <div>
                  <span className="memory-manager__eyebrow">{memory.scope.replace(/_/g, " ")} memory</span>
                  <h3>{memory.normalized_subject || memory.kind.replace(/_/g, " ")}</h3>
                </div>
                {!readOnly ? (
                  <div className="memory-manager__record-actions">
                    <button
                      aria-pressed={Boolean(memory.pinned)}
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => void toggleMemoryFlag(memory, "pinned", !memory.pinned)}
                      type="button"
                    >
                      Pin
                    </button>
                    <button
                      aria-pressed={Boolean(memory.deprioritized)}
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => void toggleMemoryFlag(memory, "deprioritized", !memory.deprioritized)}
                      type="button"
                    >
                      Deprioritize
                    </button>
                    <button
                      aria-pressed={Boolean(memory.injection_disabled)}
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => void toggleMemoryFlag(memory, "injection_disabled", !memory.injection_disabled)}
                      type="button"
                    >
                      Disable Injection
                    </button>
                  </div>
                ) : (
                  <span className="memory-manager__badge">deleted</span>
                )}
              </div>

              {isEditing ? (
                <div className="memory-manager__edit-grid">
                  <label>
                    Kind
                    <select value={memoryKindDraft} onChange={(event) => setMemoryKindDraft(event.target.value)}>
                      {MEMORY_KIND_OPTIONS.map((kind) => (
                        <option key={kind} value={kind}>{kind.replace(/_/g, " ")}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Tags
                    <input value={memoryTagsDraft} onChange={(event) => setMemoryTagsDraft(event.target.value)} />
                  </label>
                  <label className="memory-manager__wide-field">
                    Content
                    <textarea value={memoryDraft} onChange={(event) => setMemoryDraft(event.target.value)} />
                  </label>
                  <div className="memory-manager__edit-actions">
                    <button className="route-btn route-btn--primary route-btn--small" onClick={() => void saveMemoryEdit(memory)} type="button">Save</button>
                    <button className="route-btn route-btn--secondary route-btn--small" onClick={cancelMemoryEdit} type="button">Cancel</button>
                  </div>
                </div>
              ) : (
                <p className="memory-manager__content">{memory.content}</p>
              )}

              <RecordMeta>
                <span>Kind: {memory.kind.replace(/_/g, " ")}</span>
                <span>Confidence: {memory.confidence}</span>
                <span>Importance: {memory.importance}</span>
                <span>Uses: {memory.use_count ?? 0}</span>
                <span>Last used: {formatDate(memory.last_used_at)}</span>
                <span>Version: {memory.version ?? 1}</span>
              </RecordMeta>

              {memory.tags?.length ? (
                <div className="memory-manager__chips">
                  {memory.tags.map((tag) => <span key={tag}>{tag}</span>)}
                </div>
              ) : null}

              <ProvenanceDetails source={memory.source} sourceRefs={memory.source_refs} />

              {!readOnly ? (
                <div className="memory-manager__footer-actions">
                  <button className="route-btn route-btn--secondary route-btn--small" onClick={() => beginMemoryEdit(memory)} type="button">Edit</button>
                  <button className="route-btn route-btn--secondary route-btn--small" onClick={() => void deleteMemory(memory)} type="button">Delete</button>
                </div>
              ) : null}
            </article>
          );
        })}
      </div>
    );
  };

  return (
    <div className="memory-manager">
      <header className="memory-manager__header">
        <div>
          <span className="route-label">Forge Memory</span>
          <h2 className="route-card-title">Memory Manager</h2>
          <p className="route-copy">
            Inspect, correct, and debug the context Forge can use for this workspace.
          </p>
        </div>
        <div className="memory-manager__header-actions">
          <button
            className="route-btn route-btn--secondary route-btn--small"
            onClick={askProjectMemory}
            type="button"
          >
            Ask Project Memory
          </button>
          <button className="route-btn route-btn--secondary route-btn--small" onClick={refresh} type="button">
            Refresh
          </button>
        </div>
      </header>

      <div className="memory-manager__layout">
        <nav className="memory-manager__tabs" role="tablist" aria-label="Memory Manager tabs">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              aria-selected={activeTab === tab.id}
              className={`memory-manager__tab${activeTab === tab.id ? " memory-manager__tab--active" : ""}`}
              onClick={() => setActiveTab(tab.id)}
              role="tab"
              type="button"
            >
              <span>{tab.label}</span>
              <strong>{tab.count}</strong>
            </button>
          ))}
        </nav>

        <section className="memory-manager__content-panel" role="tabpanel">
          {loading ? <div className="memory-manager__loading">Loading Forge memory...</div> : null}
          {error ? <div className="memory-manager__error" role="alert">{error}</div> : null}

          {!loading && !error ? (
            <>
              {(activeTab === "project" || activeTab === "all-project") && (
                <div className="memory-manager__toolbar">
                  <button
                    className="route-btn route-btn--primary route-btn--small"
                    onClick={() => {
                      setNewMemoryScope(activeTab === "all-project" ? "all_projects" : "project");
                      setNewMemoryOpen((current) => !current);
                    }}
                    type="button"
                  >
                    New Memory
                  </button>
                </div>
              )}

              {newMemoryOpen && (activeTab === "project" || activeTab === "all-project") ? (
                <div className="memory-manager__new-memory">
                  <label>
                    Scope
                    <select
                      value={newMemoryScope}
                      onChange={(event) => setNewMemoryScope(event.target.value === "all_projects" ? "all_projects" : "project")}
                    >
                      <option value="project">Current project</option>
                      <option value="all_projects">All projects</option>
                    </select>
                  </label>
                  <label>
                    Kind
                    <select value={newMemoryKind} onChange={(event) => setNewMemoryKind(event.target.value)}>
                      {MEMORY_KIND_OPTIONS.map((kind) => (
                        <option key={kind} value={kind}>{kind.replace(/_/g, " ")}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Tags
                    <input value={newMemoryTags} onChange={(event) => setNewMemoryTags(event.target.value)} placeholder="launch, frontend" />
                  </label>
                  <label className="memory-manager__wide-field">
                    Content
                    <textarea value={newMemoryContent} onChange={(event) => setNewMemoryContent(event.target.value)} />
                  </label>
                  <div className="memory-manager__edit-actions">
                    <button className="route-btn route-btn--primary route-btn--small" onClick={() => void createMemory()} type="button">Create</button>
                    <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setNewMemoryOpen(false)} type="button">Cancel</button>
                  </div>
                </div>
              ) : null}

              {activeTab === "project" && renderMemoryList(
                projectMemories,
                currentProjectId ? "No active project memories." : "Select a project to inspect project memories.",
              )}

              {activeTab === "all-project" && renderMemoryList(
                allProjectMemories,
                "No active all-project memories.",
              )}

              {activeTab === "notes" && (
                savedNotes.length === 0
                  ? <EmptyState text={currentProjectId ? "No saved context notes in this project." : "Select a project to inspect saved context notes."} />
                  : (
                    <div className="memory-manager__record-list">
                      {savedNotes.map((note) => {
                        const isEditing = editingNoteId === note.id;
                        return (
                          <article className="memory-manager__record" key={note.id}>
                            <div className="memory-manager__record-top">
                              <div>
                                <span className="memory-manager__eyebrow">Saved context note</span>
                                <h3>{note.assistant_message_id}</h3>
                              </div>
                              <span className="memory-manager__badge">Order {note.order_index}</span>
                            </div>
                            {isEditing ? (
                              <div className="memory-manager__edit-grid">
                                <label className="memory-manager__wide-field">
                                  Content
                                  <textarea value={noteDraft} onChange={(event) => setNoteDraft(event.target.value)} />
                                </label>
                                <div className="memory-manager__edit-actions">
                                  <button className="route-btn route-btn--primary route-btn--small" onClick={() => void saveNoteEdit(note)} type="button">Save</button>
                                  <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setEditingNoteId(null)} type="button">Cancel</button>
                                </div>
                              </div>
                            ) : (
                              <p className="memory-manager__content">{note.content}</p>
                            )}
                            <RecordMeta>
                              <span>Session: {note.session_id}</span>
                              <span>Updated: {formatDate(note.updated_at)}</span>
                            </RecordMeta>
                            <ProvenanceDetails source={note.source} />
                            <div className="memory-manager__footer-actions">
                              <button className="route-btn route-btn--secondary route-btn--small" onClick={() => beginNoteEdit(note)} type="button">Edit</button>
                              <button className="route-btn route-btn--secondary route-btn--small" onClick={() => void deleteNote(note)} type="button">Delete</button>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )
              )}

              {activeTab === "summaries" && (
                summaries.length === 0
                  ? <EmptyState text={currentProjectId ? "No active summaries in this project." : "Select a project to inspect summaries."} />
                  : (
                    <div className="memory-manager__record-list">
                      {summaries.map((summary) => (
                        <article className="memory-manager__record" key={summary.id}>
                          <div className="memory-manager__record-top">
                            <div>
                              <span className="memory-manager__eyebrow">{summary.scope} summary</span>
                              <h3>{summary.summary_kind.replace(/_/g, " ")}</h3>
                            </div>
                            <span className="memory-manager__badge">{summary.token_count_estimate ?? 0} tokens</span>
                          </div>
                          <SummaryContent content={summary.content ?? {}} />
                          <RecordMeta>
                            <span>Session: {summary.session_id || "project-wide"}</span>
                            <span>Messages: {summary.covered_message_ids?.length ?? 0}</span>
                            <span>Notes: {summary.covered_note_ids?.length ?? 0}</span>
                            <span>Version: {summary.version ?? 1}</span>
                            <span>Updated: {formatDate(summary.updated_at)}</span>
                          </RecordMeta>
                          <ProvenanceDetails source={summary.source} />
                          <div className="memory-manager__footer-actions">
                            <button className="route-btn route-btn--secondary route-btn--small" onClick={() => void deleteSummary(summary)} type="button">Delete</button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )
              )}

              {activeTab === "deleted" && (
                <div className="memory-manager__history">
                  {deletedMemories.length + deletedNotes.length + deletedSummaries.length + tombstones.length === 0 ? (
                    <EmptyState text="No deleted memory records or tombstones." />
                  ) : (
                    <>
                      {deletedMemories.length > 0 && (
                        <section>
                          <h3>Deleted Memories</h3>
                          {renderMemoryList(deletedMemories, "No deleted memories.", true)}
                        </section>
                      )}
                      {deletedNotes.length > 0 && (
                        <section>
                          <h3>Deleted Saved Context Notes</h3>
                          {deletedNotes.map((note) => (
                            <div className="memory-manager__history-row" key={note.id}>
                              <span>{note.content}</span>
                              <span>{note.assistant_message_id}</span>
                              <span>{formatDate(note.deleted_at || note.updated_at)}</span>
                            </div>
                          ))}
                        </section>
                      )}
                      {deletedSummaries.length > 0 && (
                        <section>
                          <h3>Deleted Summaries</h3>
                          {deletedSummaries.map((summary) => (
                            <div className="memory-manager__history-row" key={summary.id}>
                              <span>{summary.summary_kind}</span>
                              <span>{summary.scope}</span>
                              <span>{formatDate(summary.deleted_at || summary.updated_at)}</span>
                            </div>
                          ))}
                        </section>
                      )}
                      {tombstones.length > 0 && (
                        <section>
                          <h3>Tombstones</h3>
                          {tombstones.map((tombstone) => (
                            <div className="memory-manager__history-row" key={tombstone.id}>
                              <span>{tombstone.reason}</span>
                              <span>{tombstone.memory_id || tombstone.note_id || tombstone.summary_id || "source hash"}</span>
                              <span>{formatDate(tombstone.created_at)}</span>
                            </div>
                          ))}
                        </section>
                      )}
                    </>
                  )}
                </div>
              )}

              {activeTab === "debug" && <TraceViewer traces={assemblyTraces} />}
            </>
          ) : null}
        </section>
      </div>
    </div>
  );
}
