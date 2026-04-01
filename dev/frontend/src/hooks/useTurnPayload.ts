"use client";

import { useCallback, useEffect, useState } from "react";
import { previewTurnPayload, type TurnInjectionPayload } from "@/lib/api";

export function useTurnPayload(projectId?: string | null, autoFetch = true) {
  const [payload, setPayload] = useState<TurnInjectionPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetchPayload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await previewTurnPayload(projectId ? { project_id: projectId } : {});
      // since previewTurnPayload does not accept a signal in its types (we pass it anyway or omit it to avoid breaking types) Let's omit signal for now since it's a POST
      setPayload(res);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to preview turn payload"));
    } finally {
      setLoading(false);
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
