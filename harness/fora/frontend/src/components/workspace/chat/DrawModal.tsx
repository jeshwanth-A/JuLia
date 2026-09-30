import React, { useRef, useEffect, useState, useCallback } from "react";
import {
  Pin,
  Pencil,
  Square,
  Circle,
  Minus,
  ArrowRight,
  Eraser,
  RotateCcw,
  Undo2,
  Redo2,
  Plus,
  X,
} from "lucide-react";

import type { DrawTarget } from "../WorkspaceEventContexts";
import type { DrawSessionOption, DrawTab, DrawTool } from "./useDrawModal";
import { DRAW_FILTER_ALL, makeShape, type DrawFilterState, type DrawShape } from "@/lib/drawings";
import type { FocusRecord, ProjectRecord } from "@/lib/api";

export interface DrawModalProps {
  onClose: () => void;
  drawTarget: DrawTarget;
  drawModalRef?: React.RefObject<HTMLDivElement | null>;
  drawCloseButtonRef?: React.RefObject<HTMLButtonElement | null>;
  drawCanvasRef?: React.RefObject<HTMLCanvasElement | null>;
  clearDrawCanvas?: () => void;
  attachDrawToQuery?: () => void;
  saveDrawToFiles?: () => void;
  drawingRef?: React.MutableRefObject<boolean>;
  drawLastPointRef?: React.MutableRefObject<{ x: number; y: number } | null>;
  drawStartPointRef?: React.MutableRefObject<{ x: number; y: number } | null>;
  snapshotRef?: React.MutableRefObject<ImageData | null>;
  drawLine?: (x0: number, y0: number, x1: number, y1: number) => void;
  tabs?: DrawTab[];
  visibleTabs?: DrawTab[];
  activeTabId?: string;
  onSelectTab?: (id: string) => void;
  onAddTab?: () => void;
  onCloseTab?: (id: string) => void;
  onTogglePinTab?: (id: string) => void;
  onRenameTab?: (id: string, name: string) => void;
  onToggleSelectTab?: (id: string) => void;
  onCommitShape?: (shape: DrawShape) => void;
  onUndo?: () => void;
  onRedo?: () => void;
  filter?: DrawFilterState;
  onFilterProject?: (value: string) => void;
  onFilterFocus?: (value: string) => void;
  onFilterSession?: (value: string) => void;
  projects?: ProjectRecord[];
  focuses?: FocusRecord[];
  sessions?: DrawSessionOption[];
  activeTool?: DrawTool;
  setActiveTool?: (tool: DrawTool) => void;
  strokeColor?: string;
  setStrokeColor?: (color: string) => void;
  strokeWidth?: number;
  setStrokeWidth?: (width: number) => void;
  history?: unknown[];
  historyIndex?: number;
  setHistory?: React.Dispatch<React.SetStateAction<unknown[]>>;
  setHistoryIndex?: React.Dispatch<React.SetStateAction<number>>;
}

const COLOR_PALETTE = [
  { name: "White", value: "#ffffff" },
  { name: "Gray", value: "#9ca3af" },
  { name: "Red", value: "#ef4444" },
  { name: "Orange", value: "#f97316" },
  { name: "Yellow", value: "#eab308" },
  { name: "Green", value: "#22c55e" },
  { name: "Cyan", value: "#06b6d4" },
  { name: "Blue", value: "#3b82f6" },
  { name: "Purple", value: "#a855f7" },
  { name: "Pink", value: "#ec4899" },
];

const STROKE_SIZES = [
  { label: "Thin", size: 2 },
  { label: "Med", size: 4 },
  { label: "Thick", size: 8 },
];

export function DrawModal({
  onClose,
  drawTarget: _drawTarget,
  drawModalRef,
  drawCloseButtonRef,
  drawCanvasRef: externalCanvasRef,
  clearDrawCanvas: externalClear,
  attachDrawToQuery,
  saveDrawToFiles,
  drawingRef: externalDrawingRef,
  drawLastPointRef: externalLastPointRef,
  drawStartPointRef: externalStartPointRef,
  snapshotRef: externalSnapshotRef,
  drawLine,
  tabs: propTabs,
  visibleTabs: propVisibleTabs,
  activeTabId: propActiveTabId,
  onSelectTab,
  onAddTab,
  onCloseTab,
  onTogglePinTab,
  onRenameTab,
  onToggleSelectTab,
  onCommitShape,
  onUndo,
  onRedo,
  filter,
  onFilterProject,
  onFilterFocus,
  onFilterSession,
  projects = [],
  focuses = [],
  sessions = [],
  activeTool: propActiveTool,
  setActiveTool: propSetActiveTool,
  strokeColor: propStrokeColor,
  setStrokeColor: propSetStrokeColor,
  strokeWidth: propStrokeWidth,
  setStrokeWidth: propSetStrokeWidth,
  history: propHistory,
  historyIndex: propHistoryIndex,
  setHistory: propSetHistory,
  setHistoryIndex: propSetHistoryIndex,
}: DrawModalProps) {
  // Fallbacks for local state if props are not provided
  const internalCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const canvasRef = externalCanvasRef ?? internalCanvasRef;

  const internalDrawingRef = useRef(false);
  const drawingRef = externalDrawingRef ?? internalDrawingRef;

  const internalLastPointRef = useRef<{ x: number; y: number } | null>(null);
  const lastPointRef = externalLastPointRef ?? internalLastPointRef;

  const internalStartPointRef = useRef<{ x: number; y: number } | null>(null);
  const startPointRef = externalStartPointRef ?? internalStartPointRef;

  const internalSnapshotRef = useRef<ImageData | null>(null);
  const snapshotRef = externalSnapshotRef ?? internalSnapshotRef;

  const [localTool, setLocalTool] = useState<DrawTool>("pen");
  const activeTool = propActiveTool ?? localTool;
  const setActiveTool = propSetActiveTool ?? setLocalTool;

  const [localColor, setLocalColor] = useState<string>("#ffffff");
  const strokeColor = propStrokeColor ?? localColor;
  const setStrokeColor = propSetStrokeColor ?? setLocalColor;

  const [localWidth, setLocalWidth] = useState<number>(3);
  const strokeWidth = propStrokeWidth ?? localWidth;
  const setStrokeWidth = propSetStrokeWidth ?? setLocalWidth;

  const [localTabs, setLocalTabs] = useState<DrawTab[]>([
    { id: "tab-1", name: "Tab 1", imageDataUrl: null, isPinned: false },
  ]);
  const tabs = propVisibleTabs ?? propTabs ?? localTabs;

  const [localActiveTabId, setLocalActiveTabId] = useState<string>("tab-1");
  const activeTabId = propActiveTabId ?? localActiveTabId;

  const [localHistory, setLocalHistory] = useState<unknown[]>([]);
  const history = propHistory ?? localHistory;
  const setHistory = propSetHistory ?? setLocalHistory;

  const [localHistoryIndex, setLocalHistoryIndex] = useState<number>(-1);
  const historyIndex = propHistoryIndex ?? localHistoryIndex;
  const setHistoryIndex = propSetHistoryIndex ?? setLocalHistoryIndex;

  const [renamingTabId, setRenamingTabId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const strokePointsRef = useRef<Array<[number, number]>>([]);

  const isFilesTarget = _drawTarget === "files";
  const selectedCount = tabs.filter((tab) => tab.selected).length;
  const primaryAction = isFilesTarget ? saveDrawToFiles : attachDrawToQuery;
  const primaryLabel = isFilesTarget
    ? "Save to Files"
    : selectedCount > 1
      ? `Attach ${selectedCount} to Query`
      : "Attach to Query";

  // Helper to load image onto canvas
  const restoreCanvasImage = useCallback((dataUrl: string | null) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    if (dataUrl) {
      const img = new Image();
      img.onload = () => {
        ctx.fillStyle = "#0b0b0b";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0);
      };
      img.src = dataUrl;
    } else {
      ctx.fillStyle = "#0b0b0b";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }
  }, [canvasRef]);

  // Push current canvas to undo history
  const pushHistoryState = useCallback(() => {
    // History is managed via DrawShape[][] in useDrawModal
  }, []);

  // Undo
  const handleUndo = useCallback(() => {
    if (onUndo) {
      onUndo();
      return;
    }
    if (historyIndex > 0) {
      const prevIndex = historyIndex - 1;
      const targetState = history[prevIndex];
      restoreCanvasImage(typeof targetState === "string" ? targetState : null);
      setHistoryIndex(prevIndex);
    } else if (historyIndex === 0) {
      restoreCanvasImage(null);
      setHistoryIndex(-1);
    }
  }, [history, historyIndex, onUndo, restoreCanvasImage, setHistoryIndex]);

  // Redo
  const handleRedo = useCallback(() => {
    if (onRedo) {
      onRedo();
      return;
    }
    if (historyIndex < history.length - 1) {
      const nextIndex = historyIndex + 1;
      const targetState = history[nextIndex];
      restoreCanvasImage(typeof targetState === "string" ? targetState : null);
      setHistoryIndex(nextIndex);
    }
  }, [history, historyIndex, onRedo, restoreCanvasImage, setHistoryIndex]);

  // Clear Canvas
  const handleClear = useCallback(() => {
    if (externalClear) {
      externalClear();
    } else {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.fillStyle = "#0b0b0b";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      pushHistoryState();
    }
  }, [externalClear, canvasRef, pushHistoryState]);

  // Pointer coordinate calculation
  const getCanvasCoords = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = e.currentTarget;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / (rect.width || 1);
    const scaleY = canvas.height / (rect.height || 1);
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { x, y } = getCanvasCoords(e);
    drawingRef.current = true;
    startPointRef.current = { x, y };
    lastPointRef.current = { x, y };
    strokePointsRef.current = [[x, y]];

    const canvas = e.currentTarget;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    try {
      snapshotRef.current = ctx.getImageData(0, 0, canvas.width, canvas.height);
    } catch {
      snapshotRef.current = null;
    }

    if (activeTool === "pen" || activeTool === "eraser") {
      ctx.beginPath();
      ctx.moveTo(x, y);
    }

    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current) return;
    const { x, y } = getCanvasCoords(e);
    const canvas = e.currentTarget;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    if (activeTool === "pen") {
      const prev = lastPointRef.current ?? { x, y };
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = strokeWidth;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      if (drawLine) {
        drawLine(prev.x, prev.y, x, y);
      } else {
        ctx.beginPath();
        ctx.moveTo(prev.x, prev.y);
        ctx.lineTo(x, y);
        ctx.stroke();
      }
      lastPointRef.current = { x, y };
      strokePointsRef.current.push([x, y]);
    } else if (activeTool === "eraser") {
      const prev = lastPointRef.current ?? { x, y };
      ctx.strokeStyle = "#0b0b0b";
      ctx.lineWidth = Math.max(strokeWidth * 4, 16);
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.beginPath();
      ctx.moveTo(prev.x, prev.y);
      ctx.lineTo(x, y);
      ctx.stroke();
      lastPointRef.current = { x, y };
      strokePointsRef.current.push([x, y]);
    } else if (activeTool === "rectangle") {
      if (snapshotRef.current) {
        ctx.putImageData(snapshotRef.current, 0, 0);
      }
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = strokeWidth;
      ctx.lineCap = "square";
      ctx.lineJoin = "miter";
      const sx = startPointRef.current?.x ?? x;
      const sy = startPointRef.current?.y ?? y;
      let w = x - sx;
      let h = y - sy;
      if (e.shiftKey) {
        const size = Math.max(Math.abs(w), Math.abs(h));
        w = (w >= 0 ? 1 : -1) * size;
        h = (h >= 0 ? 1 : -1) * size;
      }
      ctx.strokeRect(sx, sy, w, h);
    } else if (activeTool === "circle") {
      if (snapshotRef.current) {
        ctx.putImageData(snapshotRef.current, 0, 0);
      }
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = strokeWidth;
      const sx = startPointRef.current?.x ?? x;
      const sy = startPointRef.current?.y ?? y;
      let rx = Math.abs(x - sx) / 2;
      let ry = Math.abs(y - sy) / 2;
      if (e.shiftKey) {
        rx = Math.max(rx, ry);
        ry = rx;
      }
      const cx = (sx + x) / 2;
      const cy = (sy + y) / 2;
      ctx.beginPath();
      ctx.ellipse(cx, cy, Math.max(rx, 0.1), Math.max(ry, 0.1), 0, 0, Math.PI * 2);
      ctx.stroke();
    } else if (activeTool === "line") {
      if (snapshotRef.current) {
        ctx.putImageData(snapshotRef.current, 0, 0);
      }
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = strokeWidth;
      ctx.lineCap = "round";
      const sx = startPointRef.current?.x ?? x;
      const sy = startPointRef.current?.y ?? y;
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.lineTo(x, y);
      ctx.stroke();
    } else if (activeTool === "arrow") {
      if (snapshotRef.current) {
        ctx.putImageData(snapshotRef.current, 0, 0);
      }
      ctx.strokeStyle = strokeColor;
      ctx.fillStyle = strokeColor;
      ctx.lineWidth = strokeWidth;
      ctx.lineCap = "round";
      const sx = startPointRef.current?.x ?? x;
      const sy = startPointRef.current?.y ?? y;

      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.lineTo(x, y);
      ctx.stroke();

      const angle = Math.atan2(y - sy, x - sx);
      const headLen = Math.max(14, strokeWidth * 3.5);
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(
        x - headLen * Math.cos(angle - Math.PI / 6),
        y - headLen * Math.sin(angle - Math.PI / 6),
      );
      ctx.lineTo(
        x - headLen * Math.cos(angle + Math.PI / 6),
        y - headLen * Math.sin(angle + Math.PI / 6),
      );
      ctx.closePath();
      ctx.fill();
    }
  };

  const commitCurrentStroke = (end?: { x: number; y: number }) => {
    if (!onCommitShape) {
      pushHistoryState();
      return;
    }
    const start = startPointRef.current ?? end;
    const last = end ?? lastPointRef.current ?? start;
    if (!start || !last) return;
    if (activeTool === "pen" || activeTool === "eraser") {
      const points = strokePointsRef.current.length > 0
        ? strokePointsRef.current
        : [[start.x, start.y] as [number, number], [last.x, last.y] as [number, number]];
      onCommitShape(makeShape({
        type: activeTool,
        color: strokeColor,
        stroke_width: strokeWidth,
        points,
      }));
      return;
    }
    if (activeTool === "rectangle") {
      let w = last.x - start.x;
      let h = last.y - start.y;
      let x = start.x;
      let y = start.y;
      if (w < 0) {
        x += w;
        w = Math.abs(w);
      }
      if (h < 0) {
        y += h;
        h = Math.abs(h);
      }
      onCommitShape(makeShape({
        type: "rectangle",
        color: strokeColor,
        stroke_width: strokeWidth,
        x,
        y,
        w: Math.max(w, 1),
        h: Math.max(h, 1),
      }));
      return;
    }
    if (activeTool === "circle") {
      onCommitShape(makeShape({
        type: "circle",
        color: strokeColor,
        stroke_width: strokeWidth,
        cx: (start.x + last.x) / 2,
        cy: (start.y + last.y) / 2,
        rx: Math.max(Math.abs(last.x - start.x) / 2, 0.5),
        ry: Math.max(Math.abs(last.y - start.y) / 2, 0.5),
      }));
      return;
    }
    onCommitShape(makeShape({
      type: activeTool,
      color: strokeColor,
      stroke_width: strokeWidth,
      x1: start.x,
      y1: start.y,
      x2: last.x,
      y2: last.y,
    }));
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (drawingRef.current) {
      const end = getCanvasCoords(e);
      drawingRef.current = false;
      commitCurrentStroke(end);
      snapshotRef.current = null;
      startPointRef.current = null;
      lastPointRef.current = null;
      strokePointsRef.current = [];
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // ignore
      }
    }
  };

  const handlePointerLeave = () => {
    if (drawingRef.current) {
      drawingRef.current = false;
      commitCurrentStroke();
      snapshotRef.current = null;
      startPointRef.current = null;
      lastPointRef.current = null;
      strokePointsRef.current = [];
    }
  };

  // Keyboard shortcut listener for tools & undo/redo
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) {
          handleRedo();
        } else {
          handleUndo();
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        handleRedo();
        return;
      }

      const key = e.key.toLowerCase();
      if (key === "p") setActiveTool("pen");
      else if (key === "r" || key === "s") setActiveTool("rectangle");
      else if (key === "c" || key === "o") setActiveTool("circle");
      else if (key === "l") setActiveTool("line");
      else if (key === "a") setActiveTool("arrow");
      else if (key === "e") setActiveTool("eraser");
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleUndo, handleRedo, setActiveTool]);

  return (
    <div
      className="fixed inset-0 bg-black/80 flex items-center justify-center z-[9999]"
      onClick={onClose}
    >
      <div
        aria-label="Draw"
        aria-modal="true"
        role="dialog"
        ref={drawModalRef}
        tabIndex={-1}
        className="bg-[var(--app-surface)] border border-[var(--app-border)] rounded-[10px] p-4 max-w-[920px] w-[95%] shadow-2xl flex flex-col gap-3"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-col gap-2 border-b border-[var(--app-border-subtle)] pb-2.5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 min-w-0">
              <span className="font-semibold text-sm text-[var(--app-text)] shrink-0 select-none">
                Draw
              </span>
              <div className="flex items-center gap-1.5">
                <label className="sr-only" htmlFor="draw-filter-project">Project</label>
                <select
                  id="draw-filter-project"
                  aria-label="Filter drawings by project"
                  value={filter?.projectId ?? DRAW_FILTER_ALL}
                  onChange={(event) => onFilterProject?.(event.target.value)}
                  className="h-7 max-w-[150px] rounded-md border border-[var(--app-border)] bg-[var(--app-surface-muted)] px-1.5 text-[11px] text-[var(--app-text)]"
                >
                  <option value={DRAW_FILTER_ALL}>All projects</option>
                  {projects.map((project) => (
                    <option key={project.id} value={project.id}>
                      {project.name || project.id}
                    </option>
                  ))}
                </select>
                <label className="sr-only" htmlFor="draw-filter-focus">Focus</label>
                <select
                  id="draw-filter-focus"
                  aria-label="Filter drawings by focus"
                  value={filter?.focusId ?? DRAW_FILTER_ALL}
                  onChange={(event) => onFilterFocus?.(event.target.value)}
                  disabled={(filter?.projectId ?? DRAW_FILTER_ALL) === DRAW_FILTER_ALL}
                  className="h-7 max-w-[140px] rounded-md border border-[var(--app-border)] bg-[var(--app-surface-muted)] px-1.5 text-[11px] text-[var(--app-text)] disabled:opacity-50"
                >
                  <option value={DRAW_FILTER_ALL}>All focuses</option>
                  {focuses.map((focus) => (
                    <option key={focus.id} value={focus.id}>
                      {focus.name || focus.id}
                    </option>
                  ))}
                </select>
                <label className="sr-only" htmlFor="draw-filter-session">Session</label>
                <select
                  id="draw-filter-session"
                  aria-label="Filter drawings by session"
                  value={filter?.sessionId ?? DRAW_FILTER_ALL}
                  onChange={(event) => onFilterSession?.(event.target.value)}
                  className="h-7 max-w-[150px] rounded-md border border-[var(--app-border)] bg-[var(--app-surface-muted)] px-1.5 text-[11px] text-[var(--app-text)]"
                >
                  <option value={DRAW_FILTER_ALL}>All sessions</option>
                  {sessions.map((session) => (
                    <option key={session.id} value={session.id}>
                      {session.title || session.id}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <button
              ref={drawCloseButtonRef}
              aria-label="Close draw modal"
              onClick={onClose}
              title="Close"
              type="button"
              className="p-1 rounded-[6px] text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-[var(--app-surface-hover)] transition-colors border-none bg-transparent cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            >
              <X aria-hidden="true" className="w-4 h-4" />
            </button>
          </div>

          <div className="flex items-center gap-3 overflow-x-auto py-0.5">
            <div className="flex items-center gap-1.5 overflow-x-auto">
              {tabs.map((tab) => {
                const isActive = tab.id === activeTabId;
                return (
                  <div
                    key={tab.id}
                    onClick={() => {
                      if (onSelectTab) onSelectTab(tab.id);
                      else setLocalActiveTabId(tab.id);
                    }}
                    className={`group flex items-center gap-1 px-2.5 py-1 text-xs rounded-md border transition-all cursor-pointer select-none ${
                      isActive
                        ? "bg-[var(--app-surface-panel)] border-[var(--theme-surface-tint)] text-[var(--app-text)] font-medium shadow-sm"
                        : "bg-[var(--app-surface-muted)] border-transparent text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-[var(--app-surface-hover)]"
                    }`}
                    title={tab.isPinned ? `${tab.name} (Pinned)` : `${tab.name} · ${tab.scope ?? "workspace"}`}
                  >
                    <input
                      type="checkbox"
                      aria-label={`Attach ${tab.name}`}
                      checked={Boolean(tab.selected)}
                      onChange={() => onToggleSelectTab?.(tab.id)}
                      onClick={(event) => event.stopPropagation()}
                      className="w-3 h-3 accent-[var(--app-accent)]"
                    />
                    <button
                      type="button"
                      aria-label={tab.isPinned ? "Unpin tab" : "Pin tab"}
                      title={tab.isPinned ? "Pinned tab (Click to unpin)" : "Pin tab"}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (onTogglePinTab) {
                          onTogglePinTab(tab.id);
                        } else {
                          setLocalTabs((prev) =>
                            prev.map((t) =>
                              t.id === tab.id ? { ...t, isPinned: !t.isPinned } : t,
                            ),
                          );
                        }
                      }}
                      className={`p-0.5 rounded transition-colors ${
                        tab.isPinned
                          ? "text-amber-400 hover:text-amber-300"
                          : "text-[var(--app-text-muted)] opacity-50 hover:opacity-100 hover:text-[var(--app-text)]"
                      }`}
                    >
                      {tab.isPinned ? (
                        <Pin className="w-3 h-3 fill-amber-400/30" />
                      ) : (
                        <Pin className="w-3 h-3" />
                      )}
                    </button>

                    {renamingTabId === tab.id ? (
                      <input
                        value={renameValue}
                        aria-label={`Rename ${tab.name}`}
                        onClick={(event) => event.stopPropagation()}
                        onChange={(event) => setRenameValue(event.target.value)}
                        onBlur={() => {
                          onRenameTab?.(tab.id, renameValue);
                          setRenamingTabId(null);
                        }}
                        onKeyDown={(event) => {
                          if (event.key === "Enter") {
                            onRenameTab?.(tab.id, renameValue);
                            setRenamingTabId(null);
                          }
                          if (event.key === "Escape") setRenamingTabId(null);
                        }}
                        className="w-[88px] bg-transparent border-none text-xs text-[var(--app-text)] outline-none"
                        autoFocus
                      />
                    ) : (
                      <span
                        className="truncate max-w-[100px]"
                        onDoubleClick={(event) => {
                          event.stopPropagation();
                          setRenamingTabId(tab.id);
                          setRenameValue(tab.name);
                        }}
                      >
                        {tab.name}
                      </span>
                    )}
                    <span className="text-[10px] text-[var(--app-text-muted)]">
                      {tab.scope ?? "workspace"}
                    </span>

                    {/* Close Tab Button */}
                    {!tab.isPinned && (
                      <button
                        type="button"
                        aria-label={`Close ${tab.name}`}
                        title="Close tab"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (onCloseTab) {
                            onCloseTab(tab.id);
                          } else {
                            const remaining = localTabs.filter((t) => t.id !== tab.id);
                            if (remaining.length === 0) {
                              setLocalTabs([
                                {
                                  id: `tab-${Date.now()}`,
                                  name: "Tab 1",
                                  imageDataUrl: null,
                                  isPinned: false,
                                },
                              ]);
                            } else {
                              setLocalTabs(remaining);
                              if (activeTabId === tab.id) {
                                setLocalActiveTabId(remaining[remaining.length - 1].id);
                              }
                            }
                          }
                        }}
                        className="p-0.5 rounded text-[var(--app-text-muted)] opacity-50 group-hover:opacity-100 hover:bg-white/10 hover:text-[var(--app-text)] transition-all ml-0.5"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                );
              })}

              {/* Add New Tab Button */}
              <button
                type="button"
                aria-label="Add new tab"
                title="New drawing tab"
                onClick={() => {
                  if (onAddTab) {
                    onAddTab();
                  } else {
                    const newTab: DrawTab = {
                      id: `tab-${Date.now()}`,
                      name: `Tab ${localTabs.length + 1}`,
                      imageDataUrl: null,
                      isPinned: false,
                    };
                    setLocalTabs((prev) => [...prev, newTab]);
                    setLocalActiveTabId(newTab.id);
                  }
                }}
                className="p-1 rounded-md bg-[var(--app-surface-muted)] hover:bg-[var(--app-surface-hover)] border border-transparent text-[var(--app-text-muted)] hover:text-[var(--app-text)] transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
              </button>
            </div>
            {tabs.length === 0 ? (
              <span className="text-[11px] text-[var(--app-text-muted)]">
                No drawings in this filter. + creates one here.
              </span>
            ) : null}
          </div>
        </div>

        {/* Drawing Canvas Area */}
        <div className="relative border border-[var(--app-border)] rounded-lg overflow-hidden bg-[#0b0b0b] flex items-center justify-center shadow-inner">
          <canvas
            ref={canvasRef}
            width={860}
            height={460}
            className="w-full h-auto max-w-[860px] cursor-crosshair touch-none select-none block"
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerLeave={handlePointerLeave}
          />
        </div>

        {/* Bottom Toolbar: Clear now, Shapes/Tools, Colors, Stroke Width, Undo/Redo, Attach/Save */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          {/* Left: Clear Now */}
          <button
            type="button"
            onClick={handleClear}
            title="Clear canvas"
            aria-label="Clear canvas"
            className="px-3 py-1.5 rounded-lg border border-[var(--app-border)] bg-transparent hover:bg-red-500/10 hover:border-red-500/40 text-[var(--app-text-muted)] hover:text-red-400 cursor-pointer flex items-center gap-1.5 text-xs font-medium transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Clear now</span>
          </button>

          {/* Center: Tools & Shapes Toolbar */}
          <div className="flex items-center gap-2 bg-[var(--app-surface-muted)] p-1 rounded-lg border border-[var(--app-border-subtle)]">
            {/* Shape / Tool selection */}
            <div className="flex items-center gap-0.5">
              <button
                type="button"
                aria-label="Pen tool"
                title="Pen (P)"
                aria-pressed={activeTool === "pen"}
                onClick={() => setActiveTool("pen")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "pen"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <Pencil className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Square / Rectangle tool"
                title="Square / Rectangle (R)"
                aria-pressed={activeTool === "rectangle"}
                onClick={() => setActiveTool("rectangle")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "rectangle"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <Square className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Circle / Ellipse tool"
                title="Circle / Ellipse (C)"
                aria-pressed={activeTool === "circle"}
                onClick={() => setActiveTool("circle")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "circle"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <Circle className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Line tool"
                title="Line (L)"
                aria-pressed={activeTool === "line"}
                onClick={() => setActiveTool("line")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "line"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <Minus className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Arrow tool"
                title="Arrow (A)"
                aria-pressed={activeTool === "arrow"}
                onClick={() => setActiveTool("arrow")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "arrow"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <ArrowRight className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Eraser tool"
                title="Eraser (E)"
                aria-pressed={activeTool === "eraser"}
                onClick={() => setActiveTool("eraser")}
                className={`p-1.5 rounded-md transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                  activeTool === "eraser"
                    ? "bg-[var(--app-accent)] text-white shadow-sm"
                    : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                }`}
              >
                <Eraser className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="w-px h-4 bg-[var(--app-border)]" />

            {/* Colors */}
            <div className="flex items-center gap-1">
              {COLOR_PALETTE.map((c) => (
                <button
                  key={c.value}
                  type="button"
                  aria-label={`Color ${c.name}`}
                  title={c.name}
                  onClick={() => setStrokeColor(c.value)}
                  className={`w-4 h-4 rounded-full transition-transform cursor-pointer ${
                    strokeColor === c.value
                      ? "ring-2 ring-white ring-offset-1 ring-offset-[#0b0b0b] scale-110"
                      : "opacity-80 hover:opacity-100 hover:scale-105"
                  }`}
                  style={{ backgroundColor: c.value }}
                />
              ))}
            </div>

            <div className="w-px h-4 bg-[var(--app-border)]" />

            {/* Stroke Widths */}
            <div className="flex items-center gap-1">
              {STROKE_SIZES.map((sw) => (
                <button
                  key={sw.size}
                  type="button"
                  aria-label={`Stroke ${sw.label}`}
                  title={`Stroke ${sw.label} (${sw.size}px)`}
                  onClick={() => setStrokeWidth(sw.size)}
                  className={`px-1.5 py-0.5 text-[10px] rounded transition-colors cursor-pointer ${
                    strokeWidth === sw.size
                      ? "bg-[var(--app-accent)] text-white font-semibold"
                      : "text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5"
                  }`}
                >
                  {sw.label}
                </button>
              ))}
            </div>

            <div className="w-px h-4 bg-[var(--app-border)]" />

            {/* Undo / Redo */}
            <div className="flex items-center gap-0.5">
              <button
                type="button"
                aria-label="Undo"
                title="Undo (Ctrl+Z)"
                onClick={handleUndo}
                disabled={historyIndex < 0}
                className="p-1.5 rounded-md text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5 disabled:opacity-30 disabled:cursor-not-allowed transition-colors cursor-pointer"
              >
                <Undo2 className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                aria-label="Redo"
                title="Redo (Ctrl+Y)"
                onClick={handleRedo}
                disabled={historyIndex >= history.length - 1}
                className="p-1.5 rounded-md text-[var(--app-text-muted)] hover:text-[var(--app-text)] hover:bg-white/5 disabled:opacity-30 disabled:cursor-not-allowed transition-colors cursor-pointer"
              >
                <Redo2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Right: Attach / Save */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={primaryAction}
              className="px-4 py-1.5 rounded-lg border-none bg-[var(--app-accent)] hover:brightness-110 text-white cursor-pointer text-xs font-semibold shadow-sm transition-all flex items-center gap-1.5"
            >
              <span>{primaryLabel}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
