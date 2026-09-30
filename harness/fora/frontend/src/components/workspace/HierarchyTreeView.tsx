"use client";

import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Circle, StopCircle } from "lucide-react";

import type { HierarchyNode, HierarchyRun } from "@/types/hierarchyAgent";
import { stopSuperMultiAgentRun } from "@/lib/api";

type Props = {
  run: HierarchyRun;
  compact?: boolean;
};

function statusClass(status: string): string {
  const t = status.toLowerCase();
  if (["done", "complete", "completed"].includes(t)) return "good";
  if (["running", "queued", "idle", "waiting_user", "waiting"].includes(t)) return "live";
  if (["blocked", "stopped"].includes(t)) return "warn";
  if (["failed", "error", "deleted"].includes(t)) return "bad";
  return "muted";
}

function roleLabel(role: string): string {
  const t = role.toLowerCase();
  if (t === "god") return "God";
  if (t === "parent") return "Parent";
  return "Child";
}

function short(text: string, limit = 220): string {
  const s = text.replace(/\s+/g, " ").trim();
  if (s.length <= limit) return s;
  return `${s.slice(0, limit - 3).trimEnd()}...`;
}

function shortModel(token?: string): string {
  const t = String(token || "").trim();
  if (!t) return "";
  const parts = t.split("/");
  return parts[parts.length - 1] || t;
}

function TreeNode({
  node,
  childrenOf,
  depth,
}: {
  node: HierarchyNode;
  childrenOf: Map<string, HierarchyNode[]>;
  depth: number;
}) {
  const kids = (childrenOf.get(node.node_id) || []).filter((n) => n.status !== "deleted");
  const [open, setOpen] = useState(true);
  const tone = statusClass(node.status);

  return (
    <li className={`hierarchy-tree__node hierarchy-tree__node--${tone}`}>
      <div className="hierarchy-tree__row" style={{ paddingLeft: depth * 14 }}>
        {kids.length > 0 ? (
          <button
            aria-expanded={open}
            aria-label={open ? "Collapse" : "Expand"}
            className="hierarchy-tree__toggle focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            onClick={() => setOpen((v) => !v)}
            title={open ? "Collapse" : "Expand"}
            type="button"
          >
            {open ? <ChevronDown aria-hidden="true" size={14} /> : <ChevronRight aria-hidden="true" size={14} />}
          </button>
        ) : (
          <span className="hierarchy-tree__toggle hierarchy-tree__toggle--empty">
            <Circle aria-hidden="true" size={8} />
          </span>
        )}
        <span className={`hierarchy-tree__role hierarchy-tree__role--${node.role}`}>
          {roleLabel(node.role)}
        </span>
        <span className="hierarchy-tree__heading">{node.heading}</span>
        {node.model_token ? (
          <span className="hierarchy-tree__model" title={node.model_token}>
            {shortModel(node.model_token)}
          </span>
        ) : null}
        <span className={`hierarchy-tree__status hierarchy-tree__status--${tone}`}>
          {node.status}
        </span>
      </div>
      {node.summary ? (
        <p className="hierarchy-tree__summary" style={{ paddingLeft: depth * 14 + 28 }}>
          {short(node.summary)}
        </p>
      ) : null}
      {open && kids.length > 0 ? (
        <ul className="hierarchy-tree__list">
          {kids.map((kid) => (
            <TreeNode
              childrenOf={childrenOf}
              depth={depth + 1}
              key={kid.node_id}
              node={kid}
            />
          ))}
        </ul>
      ) : null}
    </li>
  );
}

export function HierarchyTreeView({ run, compact = false }: Props) {
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const childrenOf = useMemo(() => {
    const map = new Map<string, HierarchyNode[]>();
    for (const node of run.nodes) {
      if (!node.boss_id) continue;
      const list = map.get(node.boss_id) || [];
      list.push(node);
      map.set(node.boss_id, list);
    }
    return map;
  }, [run.nodes]);

  const roots = useMemo(() => {
    const root = run.nodes.find((n) => n.node_id === run.root_id);
    if (root) return [root];
    return run.nodes.filter((n) => !n.boss_id);
  }, [run.nodes, run.root_id]);

  const modeLabel =
    run.mode === "god" || run.hierarchy_mode === "god"
      ? "God"
      : run.mode === "parent" || run.hierarchy_mode === "parent"
        ? "Parent"
        : "Child";

  async function onStop() {
    setStopping(true);
    setError(null);
    try {
      await stopSuperMultiAgentRun(run.run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Stop failed");
    } finally {
      setStopping(false);
    }
  }

  const live =
    ["running", "idle", "queued", "waiting_user", "waiting"].includes(run.status.toLowerCase()) ||
    run.nodes.some((n) => ["running", "queued"].includes(n.status.toLowerCase()));

  return (
    <section
      aria-label={`${modeLabel} hierarchy`}
      className={`hierarchy-tree ${compact ? "hierarchy-tree--compact" : ""}`}
    >
      <header className="hierarchy-tree__header">
        <div className="hierarchy-tree__title">
          <strong>{modeLabel}</strong>
          <span className={`hierarchy-tree__status hierarchy-tree__status--${statusClass(run.status)}`}>
            {run.status}
          </span>
        </div>
        <div className="hierarchy-tree__meta">
          <span className="hierarchy-tree__run-id font-mono">{run.run_id}</span>
          {live ? (
            <button
              className="hierarchy-tree__stop focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              disabled={stopping}
              onClick={() => void onStop()}
              type="button"
            >
              <StopCircle aria-hidden="true" size={14} />
              {stopping ? "Stopping…" : "Stop"}
            </button>
          ) : null}
        </div>
      </header>

      {run.objective ? (
        <p className="hierarchy-tree__objective">{short(run.objective, 280)}</p>
      ) : null}

      <ul className="hierarchy-tree__list hierarchy-tree__list--root">
        {roots.map((node) => (
          <TreeNode childrenOf={childrenOf} depth={0} key={node.node_id} node={node} />
        ))}
      </ul>

      {run.messages.length > 0 && !compact ? (
        <details className="hierarchy-tree__mail">
          <summary>Messages ({run.messages.length})</summary>
          <ul>
            {run.messages.slice(-20).map((m) => (
              <li key={m.message_id}>
                <code>
                  {m.timestamp} {m.direction} {m.crud}/{m.blueprint}
                </code>
                <span>
                  {m.from_id} → {m.to_id}
                </span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {error ? <p className="hierarchy-tree__error">{error}</p> : null}
    </section>
  );
}
