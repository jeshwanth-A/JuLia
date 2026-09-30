"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Brain,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  Maximize2,
  Minus,
  Plus,
  RotateCcw,
  Zap,
} from "lucide-react";

import { letterEdgePath, layoutLetterTree } from "./letterTreeLayout";
import {
  formatNodeTokenShare,
  nodeTokens,
  totalTokens,
  type LetterRuntime,
} from "./letterRuntime";

type Props = {
  runtime: LetterRuntime;
  selectedId: string | null;
  onSelect: (nodeId: string) => void;
};

export function LetterTreeView({ runtime, selectedId, onSelect }: Props) {
  const paneRef = useRef<HTMLDivElement | null>(null);
  const [size, setSize] = useState({ width: 960, height: 640 });
  const [zoom, setZoom] = useState(1);

  useEffect(() => {
    const pane = paneRef.current;
    if (!pane) {
      return;
    }
    const update = () => {
      setSize({
        width: Math.max(pane.clientWidth || 0, 160),
        height: Math.max(pane.clientHeight || 0, 160),
      });
    };
    update();
    if (typeof ResizeObserver === "undefined") {
      return;
    }
    const observer = new ResizeObserver(update);
    observer.observe(pane);
    return () => observer.disconnect();
  }, [runtime.nodes.length]);

  const layout = useMemo(
    () => layoutLetterTree(runtime.nodes, size.width, size.height),
    [runtime.nodes, size.height, size.width],
  );
  const placedById = useMemo(
    () => Object.fromEntries(layout.nodes.map((node) => [node.id, node])),
    [layout.nodes],
  );
  const nodesById = useMemo(
    () => Object.fromEntries(runtime.nodes.map((node) => [node.id, node])),
    [runtime.nodes],
  );
  const treeTokens = useMemo(() => totalTokens(runtime), [runtime]);

  const getRoleIcon = (role: string) => {
    switch (role.toLowerCase()) {
      case "node":
        return <Cpu size={11} className="letter-tree-card__role-icon letter-tree-card__role-icon--child" />;
      case "harness":
        return <Zap size={11} className="letter-tree-card__role-icon letter-tree-card__role-icon--harness" />;
      default:
        return <Cpu size={11} className="letter-tree-card__role-icon letter-tree-card__role-icon--child" />;
    }
  };

  const getStatusBadge = (status: string) => {
    const s = (status || "idle").toLowerCase();
    const isActive = s === "running" || s === "activating";
    const isDone = s === "done" || s === "completed";
    return (
      <span className={`letter-tree-card__status-pill letter-tree-card__status-pill--${s}`}>
        {isActive ? <span aria-hidden="true" className="letter-tree-card__status-pulse" /> : null}
        {!isActive && !isDone ? (
          <span
            aria-hidden="true"
            className={`inline-block size-1.5 shrink-0 rounded-full ${
              s === "blocked" || s === "error" || s === "failed" ? "bg-[var(--danger)]" : "bg-current opacity-60"
            }`}
          />
        ) : null}
        {isDone ? <CheckCircle2 aria-hidden="true" size={10} className="letter-tree-card__status-icon" /> : null}
        {status}
      </span>
    );
  };

  return (
    <div className="letter-tree-view" ref={paneRef}>
      <div className="letter-tree-view__controls">
        <button
          type="button"
          className="letter-tree-view__control-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          onClick={() => setZoom((z) => Math.min(1.5, Number((z + 0.1).toFixed(1))))}
          title="Zoom in"
          aria-label="Zoom in"
        >
          <Plus aria-hidden="true" size={13} />
        </button>
        <span className="letter-tree-view__zoom-level tabular-nums">{zoom.toFixed(1)}x</span>
        <button
          type="button"
          className="letter-tree-view__control-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.1).toFixed(1))))}
          title="Zoom out"
          aria-label="Zoom out"
        >
          <Minus aria-hidden="true" size={13} />
        </button>
        {zoom !== 1 ? (
          <button
            type="button"
            className="letter-tree-view__control-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            onClick={() => setZoom(1)}
            title="Reset zoom"
            aria-label="Reset zoom"
          >
            <RotateCcw aria-hidden="true" size={12} />
          </button>
        ) : null}
      </div>

      <div
        aria-label="Work tree"
        className="letter-tree-view__board"
        role="region"
        style={{
          transform: zoom !== 1 ? `scale(${zoom})` : undefined,
          transformOrigin: "top center",
          transition: "transform 0.2s cubic-bezier(0.16, 1, 0.3, 1)",
        }}
      >
        {layout.nodes.length === 0 ? null : (
          <>
            <svg
              aria-hidden="true"
              className="letter-tree-view__edges"
              height={layout.height}
              viewBox={`0 0 ${layout.width} ${layout.height}`}
              width={layout.width}
            >
              <defs>
                <linearGradient id="edgeGradient" x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#e8b86d" stopOpacity="0.85" />
                  <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.85" />
                </linearGradient>
                <linearGradient id="edgeGradientActive" x1="0%" y1="0%" x2="0%" y2="100%">
                  <stop offset="0%" stopColor="#e8b86d" />
                  <stop offset="50%" stopColor="#38bdf8" />
                  <stop offset="100%" stopColor="#34d399" />
                </linearGradient>
                <filter id="edgeGlow" x="-20%" y="-20%" width="140%" height="140%">
                  <feGaussianBlur stdDeviation="2.5" result="blur" />
                  <feComposite in="SourceGraphic" in2="blur" operator="over" />
                </filter>
                <filter id="arrowGlow" x="-30%" y="-30%" width="160%" height="160%">
                  <feGaussianBlur stdDeviation="1.5" result="blur" />
                  <feComposite in="SourceGraphic" in2="blur" operator="over" />
                </filter>

                {/* Cute rounded arrow markers for edge ends */}
                <marker
                  id="edgeArrowIdle"
                  markerWidth="8"
                  markerHeight="8"
                  refX="6"
                  refY="4"
                  orient="auto"
                  markerUnits="userSpaceOnUse"
                >
                  <path
                    d="M 1 1.5 L 6 4 L 1 6.5"
                    fill="none"
                    stroke="rgba(232,184,109,0.45)"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </marker>
                <marker
                  id="edgeArrowActive"
                  markerWidth="10"
                  markerHeight="10"
                  refX="7"
                  refY="5"
                  orient="auto"
                  markerUnits="userSpaceOnUse"
                >
                  <path
                    d="M 1.5 2 L 7.5 5 L 1.5 8"
                    fill="none"
                    stroke="#38bdf8"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </marker>
                <marker
                  id="edgeArrowDone"
                  markerWidth="8"
                  markerHeight="8"
                  refX="6"
                  refY="4"
                  orient="auto"
                  markerUnits="userSpaceOnUse"
                >
                  <path
                    d="M 1 1.5 L 6 4 L 1 6.5"
                    fill="none"
                    stroke="rgba(56,189,248,0.5)"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </marker>
              </defs>
              {layout.edges.map((edge) => {
                const from = placedById[edge.from];
                const to = placedById[edge.to];
                if (!from || !to) {
                  return null;
                }
                const isToActive =
                  (to.status || "").toLowerCase() === "running" ||
                  (to.status || "").toLowerCase() === "activating";
                const isToDone =
                  (to.status || "").toLowerCase() === "done" ||
                  (to.status || "").toLowerCase() === "completed";
                const edgeD = letterEdgePath(from, to);
                const markerId = isToActive
                  ? "url(#edgeArrowActive)"
                  : isToDone
                  ? "url(#edgeArrowDone)"
                  : "url(#edgeArrowIdle)";

                return (
                  <g key={`${edge.from}-${edge.to}`}>
                    {/* Glow backdrop for active edges */}
                    {isToActive ? (
                      <path
                        d={edgeD}
                        fill="none"
                        className="letter-tree-view__edge-glow"
                        stroke="rgba(56, 189, 248, 0.22)"
                        strokeWidth="5"
                        strokeLinecap="round"
                      />
                    ) : null}

                    {/* Main connector path with arrowhead marker */}
                    <path
                      d={edgeD}
                      fill="none"
                      className={`letter-tree-view__edge-path${isToActive ? " letter-tree-view__edge-path--active" : ""}`}
                      stroke={isToActive ? "url(#edgeGradientActive)" : isToDone ? "rgba(56,189,248,0.42)" : "rgba(232,184,109,0.38)"}
                      strokeWidth={isToActive ? "2.4" : "1.8"}
                      strokeLinecap="round"
                      markerEnd={markerId}
                    />

                    {/* Cute animated traveling arrow chevrons along active edges */}
                    {isToActive ? (
                      <g className="letter-tree-view__flow-arrows">
                        {/* Primary cute chevron */}
                        <path
                          d="M -4.5 -3.5 L 0 1.5 L 4.5 -3.5"
                          fill="none"
                          stroke="#38bdf8"
                          strokeWidth="2.2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          filter="url(#arrowGlow)"
                          className="letter-tree-view__flow-chevron"
                        >
                          <animateMotion
                            path={edgeD}
                            dur="2.2s"
                            repeatCount="indefinite"
                            rotate="auto"
                          />
                        </path>

                        {/* Secondary trailing golden chevron */}
                        <path
                          d="M -3.5 -3 L 0 1.2 L 3.5 -3"
                          fill="none"
                          stroke="#e8b86d"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          className="letter-tree-view__flow-chevron-secondary"
                        >
                          <animateMotion
                            path={edgeD}
                            dur="2.2s"
                            begin="1.1s"
                            repeatCount="indefinite"
                            rotate="auto"
                          />
                        </path>
                      </g>
                    ) : null}
                  </g>
                );
              })}
            </svg>
            <div className="letter-tree-view__cards" style={{ width: layout.width, height: layout.height }}>
              {layout.nodes.map((node) => {
                const selected = selectedId === node.id;
                const role = node.role || "node";
                const source = nodesById[node.id];
                const showTokens =
                  Boolean(source) && treeTokens > 0 && (role !== "harness" || nodeTokens(source) > 0);
                const isActive = (node.status || "").toLowerCase() === "running" || (node.status || "").toLowerCase() === "activating";

                return (
                  <button
                    aria-label={node.id}
                    aria-pressed={selected}
                    className={`letter-tree-card letter-tree-card--${role}${selected ? " letter-tree-card--selected" : ""}${isActive ? " letter-tree-card--active" : ""} focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                    key={node.id}
                    onClick={() => onSelect(node.id)}
                    style={{ left: node.x, top: node.y, width: node.w, height: node.h }}
                    type="button"
                  >
                    <div className="letter-tree-card__top">
                      <span className="letter-tree-card__id-badge">
                        {getRoleIcon(role)}
                        <span className="letter-tree-card__id font-mono">{node.id}</span>
                      </span>
                      {getStatusBadge(node.status)}
                    </div>

                    <div className="letter-tree-card__meta-line">
                      <span className="letter-tree-card__role-label">{role}</span>
                      {node.model_token ? (
                        <span className="letter-tree-card__model" title={`${node.model_token}${node.thinking ? ` (${node.thinking})` : ""}`}>
                          {node.model_token.split("/").pop()}
                          {node.thinking ? <span className="letter-tree-card__thinking-pill">{node.thinking}</span> : null}
                        </span>
                      ) : null}
                    </div>

                    {node.title ? <span className="letter-tree-card__heading" title={node.title}>{node.title}</span> : null}

                    {showTokens && source ? (
                      <div className="letter-tree-card__tokens-bar">
                        <span className="letter-tree-card__tokens tabular-nums">{formatNodeTokenShare(source, treeTokens)}</span>
                      </div>
                    ) : null}

                    {node.summary ? <span className="letter-tree-card__summary" title={node.summary}>{node.summary}</span> : null}
                    {Array.isArray(runtime.trains?.[node.id]) && (runtime.trains?.[node.id]?.length ?? 0) > 0 ? (
                      <span className="letter-tree-card__summary tabular-nums" title="Waiting behind this think">
                        train: {runtime.trains?.[node.id]?.length} waiting
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
