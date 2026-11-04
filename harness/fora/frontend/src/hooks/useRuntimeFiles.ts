"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  createRuntimeFile,
  deleteRuntimeFile,
  listRuntimeFiles,
  updateRuntimeFile,
  type RuntimeFileRecord,
} from "@/lib/api";
import { RUNTIME_FILES_CHANGED_EVENT, type RuntimeFilesChangedDetail } from "@/components/workspace/WorkspaceEventContexts";

export function useRuntimeFiles(projectId?: string | null) {
  const [files, setFiles] = useState<RuntimeFileRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const requestSeqRef = useRef(0);

  const refreshFiles = useCallback(async (signal?: AbortSignal) => {
    if (!projectId) {
      setFiles([]);
      setError(null);
      setLoading(false);
      return;
    }
    const seq = ++requestSeqRef.current;
    const isLatest = () => seq === requestSeqRef.current && !signal?.aborted;
    try {
      setLoading(true);
      const response = await listRuntimeFiles({ limit: 500, projectId }, signal);
      if (!isLatest()) return;
      setFiles(response.files ?? []);
      setError(null);
    } catch (cause) {
      if (cause instanceof Error && cause.name === "AbortError") {
        return;
      }
      if (!isLatest()) return;
      setError(cause instanceof Error ? cause : new Error("Failed to fetch files"));
    } finally {
      if (isLatest()) {
        setLoading(false);
      }
    }
  }, [projectId]);

  const toggleFavorite = useCallback(async (fileId: string, favorite: boolean) => {
    const updated = await updateRuntimeFile(fileId, { project_id: projectId, favorite });
    setFiles((current) => current.map((file) => (file.file_id === fileId ? updated : file)));
    return updated;
  }, [projectId]);

  const removeFile = useCallback(async (fileId: string) => {
    await deleteRuntimeFile(fileId, { projectId, deleteFile: true });
    setFiles((current) => current.filter((file) => file.file_id !== fileId));
  }, [projectId]);

  const createFile = useCallback(async (payload: {
    filename?: string;
    content?: string;
    content_base64?: string;
    media_type?: string;
    path?: string;
    title?: string;
    description?: string;
    notes?: string;
    tags?: string[];
    role?: string;
    favorite?: boolean;
    archived?: boolean;
    source?: string;
    query_id?: string | null;
    related_vision_ids?: string[];
    source_tool_name?: string;
  }) => {
    const created = await createRuntimeFile({
      ...payload,
      project_id: projectId,
    });
    setFiles((current) => [created, ...current.filter((file) => file.file_id !== created.file_id)]);
    return created;
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined" && projectId) {
      void refreshFiles(controller.signal);
    } else {
      setFiles([]);
      setLoading(false);
      setError(null);
    }
    return () => controller.abort();
  }, [projectId, refreshFiles]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const handleFilesChanged = (event: Event) => {
      const detail = (event as CustomEvent<RuntimeFilesChangedDetail>).detail;
      const changedProjectId = detail?.projectId ?? null;
      if ((projectId ?? null) !== changedProjectId) {
        return;
      }
      void refreshFiles();
    };
    window.addEventListener(RUNTIME_FILES_CHANGED_EVENT, handleFilesChanged as EventListener);
    return () => {
      window.removeEventListener(RUNTIME_FILES_CHANGED_EVENT, handleFilesChanged as EventListener);
    };
  }, [projectId, refreshFiles]);

  return {
    files,
    loading,
    error,
    refreshFiles,
    createFile,
    toggleFavorite,
    removeFile,
  };
}
