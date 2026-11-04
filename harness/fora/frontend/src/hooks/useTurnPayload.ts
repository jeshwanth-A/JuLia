"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { previewTurnPayload, type TurnInjectionPayload } from "@/lib/api";

export function useTurnPayload(projectId?: string | null, autoFetch = true) {
  const [payload, setPayload] = useState<TurnInjectionPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const requestIdRef = useRef(0);

  const fetchPayload = useCallback(async () => {
    const requestId = ++requestIdRef.current;
    try {
      setLoading(true);
      setError(null);
      const res = await previewTurnPayload(projectId ? { project_id: projectId } : {});
      if (requestId !== requestIdRef.current) return;
      setPayload(res);
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to preview turn payload"));
    } finally {
      if (requestId === requestIdRef.current) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    if (!autoFetch) return;
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void fetchPayload();
    }
    return () => controller.abort();
  }, [fetchPayload, autoFetch]);

  return { payload, loading, error, refetch: fetchPayload };
}
