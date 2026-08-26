"use client";

import { useCallback, useEffect, useState } from "react";
import {
  getPersonalizationConvergenceReport,
  type PersonalizationConvergenceReport,
} from "@/lib/api";

export function usePersonalizationConvergence(projectId?: string | null) {
  const [report, setReport] = useState<PersonalizationConvergenceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setLoading(true);
        const data = await getPersonalizationConvergenceReport(
          projectId ? { project_id: projectId } : undefined,
          signal,
        );
        setReport(data);
        setError(null);
      } catch (err) {
        if (err instanceof Error && err.name === "AbortError") return;
        setError(
          err instanceof Error
            ? err
            : new Error("Failed to load personalization convergence report"),
        );
      } finally {
        setLoading(false);
      }
    },
    [projectId],
  );

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void refresh(controller.signal);
    }
    return () => controller.abort();
  }, [refresh]);

  return {
    report,
    loading,
    error,
    refresh,
  };
}
