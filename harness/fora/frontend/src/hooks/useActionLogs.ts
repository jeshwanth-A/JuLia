"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type ActionLogRecord, listActionLogs, getActionLog, approveActionLog } from "@/lib/api";

export function useActionLogs(options?: {
  limit?: number;
  tool_name?: string;
  status?: string;
  autoFetch?: boolean;
}) {
  const [logs, setLogs] = useState<ActionLogRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const requestIdRef = useRef(0);
  const { limit, tool_name, status, autoFetch = true } = options ?? {};

  const fetchLogs = useCallback(async (signal?: AbortSignal) => {
    const requestId = ++requestIdRef.current;
    try {
      setLoading(true);
      setError(null);
      const res = await listActionLogs({ limit, tool_name, status }, signal);
      if (requestIdRef.current !== requestId || signal?.aborted) return;
      setLogs(res.actions);
    } catch (err) {
      if (signal?.aborted || requestIdRef.current !== requestId) return;
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to fetch action logs"));
    } finally {
      if (requestIdRef.current === requestId) setLoading(false);
    }
  }, [limit, tool_name, status]);

  useEffect(() => {
    if (autoFetch === false) return;
    const controller = new AbortController();
    void fetchLogs(controller.signal);
    return () => controller.abort();
  }, [autoFetch, fetchLogs]);

  const refetch = useCallback(() => fetchLogs(), [fetchLogs]);

  const approveLog = useCallback(async (actionId: string, approved: boolean) => {
    try {
      await approveActionLog(actionId, approved);
      setLogs((current) => current.map((l) =>
        l.action_id === actionId ? { ...l, status: approved ? "approved" : "blocked" } : l,
      ));
      try {
        const updatedLog = await getActionLog(actionId);
        setLogs((current) => current.map((l) => (l.action_id === actionId ? updatedLog : l)));
      } catch {}
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to approve action"));
      throw err;
    }
  }, []);

  return { logs, loading, error, refetch, approveLog };
}
