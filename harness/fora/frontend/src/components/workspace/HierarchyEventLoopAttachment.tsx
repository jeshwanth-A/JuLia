"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { X } from "lucide-react";

import type { HierarchyNode, HierarchyRun } from "@/types/hierarchyAgent";

type Props = {
  run: HierarchyRun;
  live?: boolean;
};

type RoleKey = "god" | "parent" | "child";

function roleKey(role: string): RoleKey {
  const t = role.toLowerCase();
  if (t === "god") return "god";
  if (t === "parent") return "parent";
  return "child";
}

function roleWord(role: string): string {
  const k = roleKey(role);
  if (k === "god") return "God";
  if (k === "parent") return "Parent";
  return "Child";
}

function shortModel(token?: string): string {
  const t = String(token || "").trim();
  if (!t) return "—";
  const parts = t.split("/");
  return parts[parts.length - 1] || t;
}

function isLiveStatus(status: string): boolean {
  return ["running", "queued", "idle", "waiting_user", "waiting"].includes(status.toLowerCase());
}

function buildChildrenMap(nodes: HierarchyNode[]): Map<string, HierarchyNode[]> {
  const map = new Map<string, HierarchyNode[]>();
  for (const node of nodes) {
    if (!node.boss_id || node.status === "deleted") continue;
    const list = map.get(node.boss_id) || [];
    list.push(node);
    map.set(node.boss_id, list);
  }
  return map;
}

function NodeBubble({
  node,
  selected,
  onSelect,
}: {
  node: HierarchyNode;
  selected: boolean;
  onSelect: (node: HierarchyNode) => void;
}) {
  const role = roleKey(node.role);
  const live = isLiveStatus(node.status);
  return (
    <button
      aria-label={`${roleWord(node.role)}${node.heading ? `: ${node.heading}` : ""}`}
      aria-pressed={selected}
      className={`hmap-node hmap-node--${role}${selected ? " hmap-node--selected" : ""}${
        live ? " hmap-node--live" : ""
      } focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
      onClick={() => onSelect(node)}
      type="button"
    >
      <span className="hmap-node__dot" aria-hidden="true" />
      <span className="hmap-node__label">{roleWord(node.role)}</span>
    </button>
  );
}

function NodeBranch({
  node,
  childrenOf,
  selectedId,
  onSelect,
}: {
  node: HierarchyNode;
  childrenOf: Map<string, HierarchyNode[]>;
  selectedId: string | null;
  onSelect: (node: HierarchyNode) => void;
}) {
  const kids = (childrenOf.get(node.node_id) || []).filter((n) => n.status !== "deleted");
  return (
    <div className="hmap-branch">
      <NodeBubble
        node={node}
        onSelect={onSelect}
        selected={selectedId === node.node_id}
      />
      {kids.length > 0 ? (
        <div className="hmap-branch__kids">
          {kids.map((kid) => (
            <NodeBranch
              childrenOf={childrenOf}
              key={kid.node_id}
              node={kid}
              onSelect={onSelect}
              selectedId={selectedId}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function HierarchyEventLoopAttachment({ run, live = false }: Props) {
  const [open, setOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const titleId = useId();

  const nodes = useMemo(
    () => run.nodes.filter((n) => n.status !== "deleted"),
    [run.nodes],
  );
  const childrenOf = useMemo(() => buildChildrenMap(nodes), [nodes]);
  const roots = useMemo(() => {
    const root = nodes.find((n) => n.node_id === run.root_id);
    if (root) return [root];
    const orphans = nodes.filter((n) => !n.boss_id);
    return orphans.length > 0 ? orphans : nodes.slice(0, 1);
  }, [nodes, run.root_id]);

  const selected = useMemo(
    () => nodes.find((n) => n.node_id === selectedId) ?? null,
    [nodes, selectedId],
  );

  const isLive =
    live ||
    isLiveStatus(run.status) ||
    nodes.some((n) => isLiveStatus(n.status));

  // Prefer selecting root when opening / when selection vanishes.
  useEffect(() => {
    if (!open) return;
    if (selectedId && nodes.some((n) => n.node_id === selectedId)) return;
    setSelectedId(roots[0]?.node_id ?? null);
  }, [open, selectedId, nodes, roots]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  // Mini preview dots on the chip (god / parent / child colors, max 5)
  const previewDots = useMemo(() => {
    const order: RoleKey[] = ["god", "parent", "child"];
    const sorted = [...nodes].sort(
      (a, b) => order.indexOf(roleKey(a.role)) - order.indexOf(roleKey(b.role)),
    );
    return sorted.slice(0, 5);
  }, [nodes]);

  return (
    <div className="hmap">
      <button
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`Open map · ${nodes.length} nodes`}
        className={`hmap-chip${isLive ? " hmap-chip--live" : ""}`}
        onClick={() => setOpen(true)}
        type="button"
      >
        <span className="hmap-chip__dots" aria-hidden="true">
          {previewDots.map((n) => (
            <span className={`hmap-chip__dot hmap-chip__dot--${roleKey(n.role)}`} key={n.node_id} />
          ))}
          {nodes.length === 0 ? <span className="hmap-chip__dot hmap-chip__dot--child" /> : null}
        </span>
        <span className="hmap-chip__count tabular-nums">{nodes.length || "·"}</span>
      </button>

      {open ? (
        <div
          aria-labelledby={titleId}
          aria-modal="true"
          className="hmap-overlay"
          role="dialog"
        >
          <button
            aria-label="Close map"
            className="hmap-overlay__backdrop"
            onClick={() => setOpen(false)}
            type="button"
          />
          <div className="hmap-overlay__panel">
            <div className="hmap-overlay__top">
              <h3 className="hmap-overlay__title" id={titleId}>
                Map
                {isLive ? <span className="hmap-overlay__live" aria-label="live" /> : null}
              </h3>
              <button
                aria-label="Close"
                className="hmap-overlay__close focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                onClick={() => setOpen(false)}
                title="Close"
                type="button"
              >
                <X aria-hidden="true" size={16} strokeWidth={2.25} />
              </button>
            </div>

            <div className="hmap-overlay__body">
              <div className="hmap-canvas" aria-label="Hierarchy nodes">
                {roots.length === 0 ? (
                  <p className="hmap-empty">—</p>
                ) : (
                  roots.map((root) => (
                    <NodeBranch
                      childrenOf={childrenOf}
                      key={root.node_id}
                      node={root}
                      onSelect={(n) => setSelectedId(n.node_id)}
                      selectedId={selectedId}
                    />
                  ))
                )}
              </div>

              <aside className="hmap-detail" aria-live="polite">
                {selected ? (
                  <>
                    <span className={`hmap-detail__role hmap-detail__role--${roleKey(selected.role)}`}>
                      {roleWord(selected.role)}
                    </span>
                    <dl className="hmap-detail__fields">
                      <div>
                        <dt>Task</dt>
                        <dd>{selected.charter || selected.heading || "—"}</dd>
                      </div>
                      <div>
                        <dt>Model</dt>
                        <dd title={selected.model_token || undefined}>
                          {shortModel(selected.model_token)}
                        </dd>
                      </div>
                      <div>
                        <dt>Status</dt>
                        <dd>{selected.status || "—"}</dd>
                      </div>
                      {selected.summary ? (
                        <div>
                          <dt>Result</dt>
                          <dd>{selected.summary}</dd>
                        </div>
                      ) : null}
                    </dl>
                  </>
                ) : (
                  <p className="hmap-detail__hint">Tap a node</p>
                )}
              </aside>
            </div>

            <div className="hmap-legend" aria-hidden="true">
              <span className="hmap-legend__item hmap-legend__item--god">God</span>
              <span className="hmap-legend__item hmap-legend__item--parent">Parent</span>
              <span className="hmap-legend__item hmap-legend__item--child">Child</span>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
