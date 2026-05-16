import { useState, useRef, useCallback, useEffect } from "react";
import { createRuntimeFile } from "@/lib/api";
import { toast } from "@/lib/toast";
import type { DrawTarget } from "../WorkspaceEventContexts";
import { QUERY_ATTACH_TOKEN_EVENT, RUNTIME_FILES_CHANGED_EVENT } from "../WorkspaceEventContexts";
import { dataUrlToBase64 } from "./agentChatHelpers";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => !element.hasAttribute("disabled") && element.getAttribute("aria-hidden") !== "true",
  );
}

export function useDrawModal() {
  const [showDrawModal, setShowDrawModal] = useState(false);
  const [drawTarget, setDrawTarget] = useState<DrawTarget>("query");
  const drawCanvasRef = useRef<HTMLCanvasElement>(null);
  const drawModalRef = useRef<HTMLDivElement>(null);
  const drawCloseButtonRef = useRef<HTMLButtonElement>(null);
  const drawRestoreFocusRef = useRef<HTMLElement | null>(null);
  const drawingRef = useRef(false);
  const drawLastPointRef = useRef<{ x: number; y: number } | null>(null);

  const openDrawModal = useCallback((target: DrawTarget = "query") => {
    setDrawTarget(target);
    setShowDrawModal(true);
    setTimeout(() => {
      const canvas = drawCanvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.fillStyle = "#0b0b0b";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 3;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
    }, 0);
  }, []);

  const closeDrawModal = useCallback(() => {
    setShowDrawModal(false);
  }, []);

  // Handle draw modal keyboard trap
  useEffect(() => {
    if (!showDrawModal) return;
    const modal = drawModalRef.current;
    if (!modal) return;

    drawRestoreFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const initialFocus = drawCloseButtonRef.current ?? getFocusableElements(modal)[0] ?? modal;
    requestAnimationFrame(() => initialFocus.focus());

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setShowDrawModal(false);
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = getFocusableElements(modal);
      if (!focusable.length) {
        event.preventDefault();
        modal.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const activeElement = document.activeElement;
      if (event.shiftKey && (activeElement === first || activeElement === modal)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      drawRestoreFocusRef.current?.focus();
      drawRestoreFocusRef.current = null;
    };
  }, [showDrawModal]);

  const clearDrawCanvas = useCallback(() => {
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#0b0b0b";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    drawLastPointRef.current = null;
  }, []);

  const attachDrawToQuery = useCallback(() => {
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    canvas.toBlob((blob) => {
      if (!blob) return;
      const file = new File([blob], `drawing-${Date.now()}.png`, { type: "image/png" });
      window.dispatchEvent(
        new CustomEvent(QUERY_ATTACH_TOKEN_EVENT, {
          detail: {
            token: file.name,
            fileName: file.name,
            file,
          },
        }),
      );
      setShowDrawModal(false);
    }, "image/png");
  }, []);

  const saveDrawToFiles = useCallback(async (projectId?: string | null) => {
    const targetProjectId = String(projectId ?? "").trim();
    if (!targetProjectId) {
      toast.error("Select a project before saving a drawing.");
      return;
    }
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    try {
      const fileName = `drawing-${Date.now()}.png`;
      const encoded = dataUrlToBase64(canvas.toDataURL("image/png"));
      await createRuntimeFile({
        project_id: targetProjectId,
        filename: fileName,
        title: fileName,
        content_base64: encoded.base64,
        media_type: encoded.mediaType,
        source: "draw",
        source_tool_name: "draw_canvas",
      });
      window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: targetProjectId } }));
      toast.success("Saved drawing to files.");
      setShowDrawModal(false);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to save drawing.");
    }
  }, []);

  const drawLine = useCallback((x0: number, y0: number, x1: number, y1: number) => {
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.stroke();
  }, []);

  return {
    showDrawModal,
    drawTarget,
    openDrawModal,
    closeDrawModal,
    drawCanvasRef,
    drawModalRef,
    drawCloseButtonRef,
    drawingRef,
    drawLastPointRef,
    clearDrawCanvas,
    attachDrawToQuery,
    saveDrawToFiles,
    drawLine,
  };
}
