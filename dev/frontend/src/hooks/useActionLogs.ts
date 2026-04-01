"use client";

import { useCallback, useEffect, useState } from "react";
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

  const fetchLogs = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const res = await listActionLogs(options, signal);
      setLogs(res.actions);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to fetch action logs"));
    } finally {
      setLoading(false);
    }
  }, [options]); // 'options' is used directly in listActionLogs, so it must be a dependency

  useEffect(() => {
    if (options?.autoFetch === false) return;
    const controller = new AbortController();
    void fetchLogs(controller.signal);
    return () => controller.abort();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fetchLogs]);

  const approveLog = useCallback(async (actionId: string, approved: boolean) => {
    try {
      await approveActionLog(actionId, approved);
      // Optimistically update the UI if possible or just refetch
      const updatedLog = await getActionLog(actionId);
      setLogs((current) => current.map((l) => (l.action_id === actionId ? updatedLog : l)));
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to approve action"));
      throw err;
    }
  }, []);

  return { logs, loading, error, refetch: fetchLogs, approveLog };
}
