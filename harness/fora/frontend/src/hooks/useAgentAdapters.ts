"use client";

import { useCallback, useEffect, useState } from "react";

import { request } from "@/lib/api";
import type { AdapterManifest } from "@/hooks/useAgents";

interface AdapterManifestListResponse {
  adapters?: AdapterManifest[];
  manifests?: AdapterManifest[];
  count?: number;
}

export function useAgentAdapters() {
  const [adapters, setAdapters] = useState<AdapterManifest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      const data = await request<AdapterManifestListResponse>("/api/agent/adapters", { signal });
      setAdapters(Array.isArray(data.adapters) ? data.adapters : Array.isArray(data.manifests) ? data.manifests : []);
      setError(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to load adapters"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void refresh(controller.signal);
    }
    return () => controller.abort();
  }, [refresh]);

  return {
    adapters,
    loading,
    error,
    refresh,
  };
}
