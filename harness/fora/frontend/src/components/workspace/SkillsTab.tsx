"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  createSkill,
  deleteSkill,
  listProjects,
  listSkills,
  updateSkill,
  type ProjectRecord,
  type SkillRecord,
} from "@/lib/api";

import { useWorkspaceState } from "./WorkspaceStateContext";
import { fetchBuiltinSkills, getBuiltinSkills } from "./builtinSkills";

type SkillScopeId = "__fora__" | "__all__" | string;

interface ScopedSkillRecord extends SkillRecord {
  scopeProjectId: string | null;
  scopeProjectName: string;
  builtin?: boolean;
}

type EditorMode = "create" | "edit";

interface EditorState {
  mode: EditorMode;
  skill?: ScopedSkillRecord;
}

interface SkillFormState {
  name: string;
  triggerDescription: string;
  body: string;
}

const FORA_SCOPE_ID = "__fora__";
const ALL_SCOPE_ID = "__all__";
const ALL_PROJECTS_LABEL = "All Projects";
const EMPTY_SKILL_FORM: SkillFormState = {
  name: "",
  triggerDescription: "",
  body: "",
};
const SKILL_NAME_PATTERN = /^[a-z0-9][a-z0-9-]*$/;

function projectLabel(project: ProjectRecord): string {
  const name = String(project.name ?? "").trim();
  if (name) return name;
  return String(project.id ?? "").trim() || "Project";
}

function compareProjects(left: ProjectRecord, right: ProjectRecord): number {
  return projectLabel(left).localeCompare(projectLabel(right), undefined, { sensitivity: "base" });
}

function matchesSkillSearch(skill: ScopedSkillRecord, searchTerm: string): boolean {
  const term = searchTerm.trim().toLowerCase();
  if (!term) return true;
  return [skill.id, skill.name, skill.trigger_description, skill.body, skill.scopeProjectName]
    .join(" ")
    .toLowerCase()
    .includes(term);
}

export function SkillsTab() {
  const {
    state: { currentProjectId, isHydrated },
  } = useWorkspaceState();
  const [selectedScopeId, setSelectedScopeId] = useState<SkillScopeId>(currentProjectId || ALL_SCOPE_ID);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [builtinSkills, setBuiltinSkills] = useState<ScopedSkillRecord[]>([]);
  const [projectSkills, setProjectSkills] = useState<ScopedSkillRecord[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingIds, setPendingIds] = useState<Set<string>>(new Set());
  const [lastActionStatus, setLastActionStatus] = useState<string | null>(null);
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [skillForm, setSkillForm] = useState<SkillFormState>(EMPTY_SKILL_FORM);

  const refreshSkills = useCallback(
    async (signal?: AbortSignal) => {
      if (!isHydrated) {
        setLoading(true);
        return;
      }
      setLoading(true);
      try {
        const projectPayload = await listProjects(signal).catch((cause) => {
          if (signal?.aborted) throw cause;
          return { projects: [] };
        });
        if (signal?.aborted) return;
        const projectRows = [...(projectPayload.projects ?? [])].sort(compareProjects);
        setProjects(projectRows);

        // Builtins ship with fora; fetched once and cached module-wide.
        let builtins = getBuiltinSkills();
        if (builtins.length === 0) {
          try {
            builtins = await fetchBuiltinSkills(signal);
          } catch (cause) {
            if (signal?.aborted) throw cause;
            builtins = [];
          }
        }
        setBuiltinSkills(
          builtins.map((skill) => ({
            ...skill,
            scopeProjectId: null,
            scopeProjectName: "Fora",
            builtin: true,
          })),
        );

        const targets = projectRows.length > 0
          ? projectRows
          : currentProjectId
            ? ([{ id: currentProjectId, name: "Current Project" }] as ProjectRecord[])
            : [];
        const payloads = await Promise.all(
          targets.map((project) =>
            listSkills({ projectId: project.id }, signal)
              .then((payload) => ({ payload, project }))
              .catch(() => ({ payload: { skills: [] }, project })),
          ),
        );
        if (signal?.aborted) return;

        const byKey = new Map<string, ScopedSkillRecord>();
        for (const entry of payloads) {
          for (const skill of entry.payload.skills ?? []) {
            const ownerProjectId = String(skill.project_id ?? entry.project?.id ?? "").trim() || null;
            const ownerProjectName = entry.project ? projectLabel(entry.project) : "Project";
            byKey.set(`${ownerProjectId ?? "workspace"}:${skill.name}`, {
              ...skill,
              scopeProjectId: ownerProjectId,
              scopeProjectName: ownerProjectName,
            });
          }
        }
        setProjectSkills(Array.from(byKey.values()).sort((left, right) => left.name.localeCompare(right.name)));
        setError(null);
      } catch (cause) {
        if (signal?.aborted) return;
        setProjectSkills([]);
        setProjects([]);
        setError(cause instanceof Error ? cause.message : "Failed to load skills.");
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [currentProjectId, isHydrated],
  );

  useEffect(() => {
    setSelectedScopeId((current) => {
      if (current === FORA_SCOPE_ID || current === ALL_SCOPE_ID) return current;
      return currentProjectId || ALL_SCOPE_ID;
    });
  }, [currentProjectId]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshSkills(controller.signal);
    return () => controller.abort();
  }, [refreshSkills]);

  const scopeButtons = useMemo(
    () => [
      { id: FORA_SCOPE_ID, label: "Fora" },
      { id: ALL_SCOPE_ID, label: ALL_PROJECTS_LABEL },
      ...projects.map((project) => ({
        id: project.id,
        label: projectLabel(project),
      })),
    ],
    [projects],
  );

  const selectedScopeLabel = useMemo(() => {
    if (selectedScopeId === FORA_SCOPE_ID) return "Fora";
    if (selectedScopeId === ALL_SCOPE_ID) return ALL_PROJECTS_LABEL;
    return (
      projects.find((project) => project.id === selectedScopeId)?.name ||
      "Current Project"
    );
  }, [projects, selectedScopeId]);

  const visibleSkills = useMemo(() => {
    const source = selectedScopeId === FORA_SCOPE_ID
      ? builtinSkills
      : projectSkills.filter((skill) => selectedScopeId === ALL_SCOPE_ID || skill.scopeProjectId === selectedScopeId);
    return source.filter((skill) => matchesSkillSearch(skill, searchTerm));
  }, [builtinSkills, projectSkills, searchTerm, selectedScopeId]);

  const summaryChips = useMemo(() => {
    const enabled = visibleSkills.filter((skill) => skill.enabled).length;
    return [
      { label: "Total", count: visibleSkills.length },
      { label: "Enabled", count: enabled },
    ].filter((entry) => entry.label === "Total" || entry.count > 0);
  }, [visibleSkills]);

  const selectedProjectIdForCreate =
    selectedScopeId !== FORA_SCOPE_ID && selectedScopeId !== ALL_SCOPE_ID
      ? selectedScopeId
      : currentProjectId || null;

  const withPending = useCallback(
    async (key: string, action: () => Promise<void>, doneMessage: string) => {
      setPendingIds((current) => new Set(current).add(key));
      try {
        await action();
        setLastActionStatus(doneMessage);
      } catch (cause) {
        setLastActionStatus(cause instanceof Error ? cause.message : "Action failed.");
      } finally {
        setPendingIds((current) => {
          const next = new Set(current);
          next.delete(key);
          return next;
        });
      }
    },
    [],
  );

  const handleToggle = useCallback(
    (skill: ScopedSkillRecord) => {
      void withPending(
        `${skill.scopeProjectId ?? "fora"}:${skill.id}`,
        async () => {
          await updateSkill(skill.id, { enabled: !skill.enabled }, { projectId: skill.scopeProjectId ?? undefined });
          await refreshSkills();
        },
        skill.enabled ? `Disabled @${skill.name}.` : `Enabled @${skill.name}.`,
      );
    },
    [refreshSkills, withPending],
  );

  const handleDelete = useCallback(
    (skill: ScopedSkillRecord) => {
      void withPending(
        `${skill.scopeProjectId ?? "fora"}:${skill.id}`,
        async () => {
          await deleteSkill(skill.id, { projectId: skill.scopeProjectId ?? undefined });
          await refreshSkills();
        },
        `Deleted @${skill.name}.`,
      );
    },
    [refreshSkills, withPending],
  );

  const openCreateEditor = useCallback(() => {
    setSkillForm(EMPTY_SKILL_FORM);
    setEditor({ mode: "create" });
  }, []);

  const openEditEditor = useCallback((skill: ScopedSkillRecord) => {
    setSkillForm({
      name: skill.name,
      triggerDescription: skill.trigger_description ?? "",
      body: skill.body ?? "",
    });
    setEditor({ mode: "edit", skill });
  }, []);

  const formNameValid = SKILL_NAME_PATTERN.test(skillForm.name.trim());

  const handleSubmit = useCallback(() => {
    if (!selectedProjectIdForCreate) return;
    const projectId = editor?.mode === "edit" && editor.skill ? editor.skill.scopeProjectId : selectedProjectIdForCreate;
    if (!projectId) return;
    if (editor?.mode === "edit" && editor.skill) {
      const target = editor.skill;
      void withPending(
        `${target.scopeProjectId ?? "fora"}:${target.id}`,
        async () => {
          await updateSkill(
            target.id,
            {
              trigger_description: skillForm.triggerDescription.trim(),
              body: skillForm.body,
            },
            { projectId },
          );
          setEditor(null);
          await refreshSkills();
        },
        `Updated @${skillForm.name.trim()}.`,
      );
      return;
    }
    if (!formNameValid) return;
    const name = skillForm.name.trim();
    void withPending(
      `create:${projectId}:${name}`,
      async () => {
        await createSkill({
          project_id: projectId,
          name,
          trigger_description: skillForm.triggerDescription.trim(),
          body: skillForm.body,
          enabled: true,
        });
        setEditor(null);
        await refreshSkills();
      },
      `Created @${name}. Mention it in chat to load it.`,
    );
  }, [editor, formNameValid, refreshSkills, selectedProjectIdForCreate, skillForm, withPending]);

  function setEditingTarget(_skill: ScopedSkillRecord | null) {
    // placeholder to keep openCreateEditor signature simple; no-op
  }

  return (
    <section className="files-panel context-pane--tools flex h-full w-full flex-col overflow-hidden">
      <div className="files-panel__header flex flex-col gap-3 border-b border-[var(--app-border)] p-3">
        <div className="route-inline files-panel__project-switcher" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {scopeButtons.map((entry, index) => (
            <span className="route-inline" key={entry.id} style={{ gap: 8 }}>
              {index > 0 ? <span aria-hidden="true" className="files-panel__project-divider">|</span> : null}
              <button
                aria-pressed={entry.id === selectedScopeId}
                className={`route-btn route-btn--small flex items-center justify-center gap-1.5 ${entry.id === selectedScopeId ? "route-btn--primary" : "route-btn--secondary"}`}
                onClick={() => setSelectedScopeId(entry.id)}
                type="button"
              >
                <span>{entry.label}</span>
              </button>
            </span>
          ))}
        </div>

        <input
          aria-label={`Search ${selectedScopeLabel.toLowerCase()} skills`}
          className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder={`Search ${selectedScopeLabel.toLowerCase()} skills...`}
          type="search"
          value={searchTerm}
        />

        {lastActionStatus ? (
          <span className="route-chip" role="status" aria-live="polite">{lastActionStatus}</span>
        ) : null}
      </div>

      <div className="flex-1 overflow-auto p-3">
        {error ? (
          <p className="route-error">{error}</p>
        ) : loading ? (
          <p className="route-empty">Loading skills...</p>
        ) : (
          <div className="route-stack" style={{ gap: 14 }}>
            <section className="route-stack context-tool-scope-section" style={{ gap: 8 }}>
              <div className="context-tool-collection-header route-inline">
                <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                  <h3 className="route-card-title">
                    {selectedScopeId === FORA_SCOPE_ID
                      ? "Fora built-in skills"
                      : `${selectedScopeLabel} skills`}
                  </h3>
                  <p className="route-empty">
                    {selectedScopeId === FORA_SCOPE_ID
                      ? "Shipped with fora — available in every project. A project skill with the same name overrides a builtin."
                      : selectedScopeId === ALL_SCOPE_ID
                        ? "Per-project skills across all projects."
                        : "Skills for this project. The agent sees enabled ones in its abilities; mention @name in chat to load the full body."}
                  </p>
                </div>
                <div className="route-inline context-tool-collection-header__count" style={{ gap: 6, justifyContent: "flex-end", flexWrap: "wrap" }}>
                  {selectedProjectIdForCreate && selectedScopeId !== FORA_SCOPE_ID ? (
                    <button className="route-btn route-btn--small route-btn--primary" onClick={openCreateEditor} type="button">
                      New
                    </button>
                  ) : null}
                  {summaryChips.map((entry) => (
                    <span className="route-chip" key={entry.label}>{entry.label} {entry.count}</span>
                  ))}
                </div>
              </div>
              {editor ? (
                <div className="route-stack border border-[var(--app-border)] p-3" style={{ gap: 10, borderRadius: 8 }}>
                  <div className="route-inline" style={{ justifyContent: "space-between", gap: 8 }}>
                    <h4 className="route-card-title">{editor.mode === "create" ? "New project skill" : `Edit @${skillForm.name}`}</h4>
                    <button className="route-btn route-btn--small route-btn--secondary" onClick={() => setEditor(null)} type="button">
                      Close
                    </button>
                  </div>
                  <div className="grid gap-2 md:grid-cols-2">
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Name (lowercase, used as @mention)
                      <input
                        className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px]"
                        disabled={editor.mode === "edit"}
                        onChange={(event) => setSkillForm((current) => ({ ...current, name: event.target.value }))}
                        placeholder="whatif"
                        value={skillForm.name}
                      />
                    </label>
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Trigger description (shown in abilities)
                      <input
                        className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px]"
                        onChange={(event) => setSkillForm((current) => ({ ...current, triggerDescription: event.target.value }))}
                        placeholder="file a strange idea upward"
                        value={skillForm.triggerDescription}
                      />
                    </label>
                  </div>
                  {editor.mode === "create" && skillForm.name.trim() && !formNameValid ? (
                    <p className="route-error">Use lowercase letters, digits, and hyphens only.</p>
                  ) : null}
                  <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                    Body (markdown, injected when mentioned)
                    <textarea
                      className="files-panel__search-input min-h-[160px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                      onChange={(event) => setSkillForm((current) => ({ ...current, body: event.target.value }))}
                      placeholder="# Skill rules..."
                      value={skillForm.body}
                    />
                  </label>
                  <div className="route-inline" style={{ justifyContent: "flex-end", gap: 8 }}>
                    <button
                      className="route-btn route-btn--small route-btn--primary"
                      disabled={
                        editor.mode === "edit"
                          ? pendingIds.has(`${editor.skill?.scopeProjectId ?? "fora"}:${editor.skill?.id}`)
                          : !formNameValid || pendingIds.has(`create:${selectedProjectIdForCreate}:${skillForm.name.trim()}`)
                      }
                      onClick={handleSubmit}
                      type="button"
                    >
                      {editor.mode === "edit" ? "Save changes" : "Create skill"}
                    </button>
                  </div>
                </div>
              ) : null}
              {visibleSkills.length === 0 && !editor ? (
                <p className="route-empty">
                  {selectedScopeId === FORA_SCOPE_ID
                    ? "No built-in skills found."
                    : "No skills here yet."}
                </p>
              ) : null}
              {visibleSkills.map((skill) => (
                <SkillCard
                  key={`${skill.scopeProjectId ?? "fora"}:${skill.id}`}
                  onDelete={handleDelete}
                  onEdit={openEditEditor}
                  onToggle={handleToggle}
                  pendingIds={pendingIds}
                  skill={skill}
                />
              ))}
            </section>
          </div>
        )}
      </div>
    </section>
  );
}

function SkillCard({
  skill,
  onToggle,
  onEdit,
  onDelete,
  pendingIds,
}: {
  skill: ScopedSkillRecord;
  onToggle: (skill: ScopedSkillRecord) => void;
  onEdit: (skill: ScopedSkillRecord) => void;
  onDelete: (skill: ScopedSkillRecord) => void;
  pendingIds: Set<string>;
}) {
  const pendingKey = `${skill.scopeProjectId ?? "fora"}:${skill.id}`;
  const isPending = pendingIds.has(pendingKey);
  return (
    <article className="route-card route-stack" style={{ gap: 6, padding: 12 }}>
      <div className="route-inline" style={{ justifyContent: "space-between", gap: 8 }}>
        <div className="route-inline" style={{ gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <strong>@{skill.name}</strong>
          <span className="route-chip">{skill.builtin ? "built-in" : skill.enabled ? "enabled" : "disabled"}</span>
        </div>
        <div className="route-inline" style={{ gap: 6 }}>
          {skill.builtin ? (
            <span className="route-empty">Read-only — override with a project skill of the same name.</span>
          ) : (
            <>
              <button
                aria-pressed={skill.enabled}
                className={`route-btn route-btn--small ${skill.enabled ? "route-btn--secondary" : "route-btn--primary"}`}
                disabled={isPending}
                onClick={() => onToggle(skill)}
                type="button"
              >
                {skill.enabled ? "Disable" : "Enable"}
              </button>
              <button
                className="route-btn route-btn--small route-btn--secondary"
                disabled={isPending}
                onClick={() => onEdit(skill)}
                type="button"
              >
                Edit
              </button>
              <button
                aria-label={`Delete ${skill.name}`}
                className="route-btn route-btn--small route-btn--secondary text-[var(--danger)] disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                disabled={isPending}
                onClick={() => onDelete(skill)}
                title={`Delete ${skill.name}`}
                type="button"
              >
                Delete
              </button>
            </>
          )}
        </div>
      </div>
      {skill.scopeProjectName !== "Fora" ? (
        <span className="route-chip">{skill.scopeProjectName}</span>
      ) : null}
      {skill.trigger_description ? (
        <p className="route-empty">{skill.trigger_description}</p>
      ) : null}
      <details>
        <summary className="route-empty">Body preview</summary>
        <pre className="mt-2 overflow-auto rounded-lg border border-[var(--app-border)] p-2 font-mono text-[11px]" style={{ maxHeight: 200 }}>
          {skill.body || "(empty)"}
        </pre>
      </details>
    </article>
  );
}
