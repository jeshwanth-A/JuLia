import React from "react";

import type { DrawTarget } from "../WorkspaceEventContexts";

interface DrawModalProps {
  onClose: () => void;
  drawTarget: DrawTarget;
  drawModalRef: React.RefObject<HTMLDivElement | null>;
  drawCloseButtonRef: React.RefObject<HTMLButtonElement | null>;
  drawCanvasRef: React.RefObject<HTMLCanvasElement | null>;
  clearDrawCanvas: () => void;
  attachDrawToQuery: () => void;
  saveDrawToFiles: () => void;
  drawingRef: React.MutableRefObject<boolean>;
  drawLastPointRef: React.MutableRefObject<{ x: number; y: number } | null>;
  drawLine: (x0: number, y0: number, x1: number, y1: number) => void;
}

export function DrawModal({
  onClose,
  drawTarget: _drawTarget,
  drawModalRef,
  drawCloseButtonRef,
  drawCanvasRef,
  clearDrawCanvas,
  attachDrawToQuery,
  saveDrawToFiles,
  drawingRef,
  drawLastPointRef,
  drawLine,
}: DrawModalProps) {
  void _drawTarget;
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
        className="bg-[var(--app-surface)] rounded-xl p-5 max-w-[900px] w-[95%]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-between mb-3">
          <span className="font-semibold">Draw</span>
          <button
            ref={drawCloseButtonRef}
            aria-label="Close draw modal"
            onClick={onClose}
            className="bg-transparent border-none cursor-pointer text-xl"
          >
            ×
          </button>
        </div>
        <canvas
          ref={drawCanvasRef}
          width={860}
          height={500}
          className="border border-[var(--app-border)] rounded-lg cursor-crosshair touch-none w-full max-w-[860px]"
          onPointerDown={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const scaleX = e.currentTarget.width / rect.width;
            const scaleY = e.currentTarget.height / rect.height;
            const x = (e.clientX - rect.left) * scaleX;
            const y = (e.clientY - rect.top) * scaleY;
            drawingRef.current = true;
            drawLastPointRef.current = { x, y };
            const ctx = e.currentTarget.getContext("2d");
            if (!ctx) return;
            ctx.beginPath();
            ctx.moveTo(x, y);
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (!drawingRef.current) return;
            const rect = e.currentTarget.getBoundingClientRect();
            const scaleX = e.currentTarget.width / rect.width;
            const scaleY = e.currentTarget.height / rect.height;
            const x = (e.clientX - rect.left) * scaleX;
            const y = (e.clientY - rect.top) * scaleY;
            const prev = drawLastPointRef.current;
            if (!prev) {
              drawLastPointRef.current = { x, y };
              return;
            }
            drawLine(prev.x, prev.y, x, y);
            drawLastPointRef.current = { x, y };
          }}
          onPointerUp={(e) => {
            drawingRef.current = false;
            drawLastPointRef.current = null;
            e.currentTarget.releasePointerCapture(e.pointerId);
          }}
          onPointerLeave={() => {
            drawingRef.current = false;
            drawLastPointRef.current = null;
          }}
        />
        <div className="flex gap-2 mt-3 justify-between">
          <button
            onClick={clearDrawCanvas}
            title="Clear canvas"
            className="px-3 py-2 rounded-lg border border-[var(--app-border)] bg-transparent cursor-pointer flex items-center gap-1.5"
          >
            Clear
          </button>
          <div className="flex gap-2">
            <button
              onClick={attachDrawToQuery}
              className="px-4 py-2 rounded-lg border border-[var(--app-border)] bg-transparent cursor-pointer font-medium"
            >
              Attach to Query
            </button>
            <button
              onClick={saveDrawToFiles}
              className="px-4 py-2 rounded-lg border-none bg-[var(--app-accent)] text-white cursor-pointer font-semibold"
            >
              Save to Files
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
