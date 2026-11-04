"use client";

import { useEffect, useRef, useState } from "react";

import { HighlightedCode } from "@/components/common/HighlightedCode";

interface CodePreviewCardProps {
  code: string;
  language?: string;
  pending?: boolean;
  onRun?: () => void;
}

function formatLanguage(value: string | undefined): string {
  const token = String(value ?? "").trim();
  return token || "text";
}

export function CodePreviewCard({ code, language, pending = false, onRun }: CodePreviewCardProps) {
  const [copyLabel, setCopyLabel] = useState("Copy");
  const timerRef = useRef<number | null>(null);
  const mountedRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleCopy = async () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setCopyLabel("Copy");
    try {
      await navigator.clipboard.writeText(code);
      if (!mountedRef.current) return;
      setCopyLabel("Copied");
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
      timerRef.current = window.setTimeout(() => {
        timerRef.current = null;
        setCopyLabel("Copy");
      }, 1200);
    } catch {
      if (mountedRef.current) setCopyLabel("Copy");
    }
  };

  return (
    <article className="ui-block-card">
      <div className="flex items-center justify-between gap-2">
        <h4 className="ui-block-title">Code Preview</h4>
        <span className="route-chip">
          {formatLanguage(language)}
        </span>
      </div>
      <HighlightedCode className="ui-code-panel ui-code-panel--highlighted mt-2" code={code} language={language} />
      <div className="ui-actions">
        <button
          className="route-btn route-btn--small route-btn--secondary"
          onClick={() => void handleCopy()}
          type="button"
        >
          {copyLabel}
        </button>
        <span className="sr-only" role="status" aria-live="polite">
          {copyLabel === "Copied" ? "Copied code to clipboard" : ""}
        </span>
        {onRun && (
          <button
            className="route-btn route-btn--small route-btn--primary"
            disabled={pending}
            onClick={onRun}
            type="button"
          >
            {pending ? "Running..." : "Run"}
          </button>
        )}
      </div>
    </article>
  );
}
