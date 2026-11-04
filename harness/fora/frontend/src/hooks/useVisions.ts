"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { request } from "@/lib/api";

export interface VisionRecord {
  vision_id: string;
  kind: string;
  title: string;
  source: string;
  location: string;
  preview: string;
  description: string;
  notes: string;
  role: string;
  thumbnail_ref: string;
  tags: string[];
  favorite: boolean;
  archived: boolean;
  project_id?: string | null;
  created_at: string;
  updated_at: string;
}

type VisionRecordsResponse = {
  visions?: VisionRecord[];
  items?: VisionRecord[];
};

export function useVisions(projectId?: string | null) {
  const [visions, setVisions] = useState<VisionRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const requestSeq = useRef(0);

  const fetchVisions = useCallback(async () => {
    const seq = ++requestSeq.current;
    try {
      setLoading(true);
      const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
      const data = await request<VisionRecordsResponse | VisionRecord[]>(`/api/visions${query}`);
      if (seq !== requestSeq.current) return;
      const records = Array.isArray(data) ? data : data.visions ?? data.items ?? [];
      setVisions(records);
      setError(null);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error ? err : new Error("Failed to fetch visions"));
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [projectId]);

  const deleteVision = useCallback(async (visionId: string, deleteFile = true) => {
    const query = [
      projectId ? `project_id=${encodeURIComponent(projectId)}` : "",
      `delete_file=${deleteFile}`
    ].filter(Boolean).join("&");

    await request(`/api/visions/${encodeURIComponent(visionId)}?${query}`, { method: "DELETE" });
    await fetchVisions();
  }, [fetchVisions, projectId]);

  const updateVision = useCallback(async (visionId: string, payload: Partial<VisionRecord>) => {
    const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    await request(`/api/visions/${encodeURIComponent(visionId)}${query}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    });
    await fetchVisions();
  }, [fetchVisions, projectId]);

  const promoteItem = useCallback(async (payload: Record<string, unknown>) => {
    await request("/api/visions/promote", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    await fetchVisions();
  }, [fetchVisions]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      fetchVisions();
    }
  }, [fetchVisions]);

  return {
    visions,
    loading,
    error,
    fetchVisions,
    deleteVision,
    updateVision,
    promoteItem,
  };
}
