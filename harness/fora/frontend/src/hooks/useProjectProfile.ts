"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getProjectProfile, updateProjectProfile, resetProjectProfile, previewTurnPayload, type ProjectProfile, type TurnInjectionPayload } from "@/lib/api";

export function useProjectProfile(projectId: string | null) {
  const [profile, setProfile] = useState<ProjectProfile | null>(null);
  const [mergedPolicy, setMergedPolicy] = useState<TurnInjectionPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const requestIdRef = useRef(0);
  const currentProjectIdRef = useRef(projectId);
  currentProjectIdRef.current = projectId;

  const fetchProfile = useCallback(async (signal?: AbortSignal) => {
    const requestId = ++requestIdRef.current;
    if (!projectId) {
      setProfile(null);
      setMergedPolicy(null);
      setError(null);
      setLoading(false);
      return;
    }
    try {
      setLoading(true);
      const [profileData, policyData] = await Promise.all([
        getProjectProfile(projectId, signal),
        previewTurnPayload({ project_id: projectId }),
      ]);
      if (signal?.aborted || requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setProfile(profileData);
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      if (signal?.aborted || requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setError(err instanceof Error ? err : new Error("Failed to fetch project profile"));
    } finally {
      if (!signal?.aborted && requestId === requestIdRef.current && currentProjectIdRef.current === projectId) {
        setLoading(false);
      }
    }
  }, [projectId]);

  const updateProfile = useCallback(async (changes: Partial<ProjectProfile>) => {
    if (!projectId) return;
    const requestId = ++requestIdRef.current;
    setLoading(false);
    try {
      const data = await updateProjectProfile(projectId, changes);
      if (requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setProfile(data);
      // Re-fetch merged policy to reflect updates
      const policyData = await previewTurnPayload({ project_id: projectId });
      if (requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      if (requestId === requestIdRef.current && currentProjectIdRef.current === projectId) {
        setError(err instanceof Error ? err : new Error("Failed to update project profile"));
      }
      throw err;
    }
  }, [projectId]);

  const resetProfile = useCallback(async () => {
    if (!projectId) return;
    const requestId = ++requestIdRef.current;
    try {
      setLoading(true);
      const data = await resetProjectProfile(projectId);
      if (requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setProfile(data);
      const policyData = await previewTurnPayload({ project_id: projectId });
      if (requestId !== requestIdRef.current || currentProjectIdRef.current !== projectId) return;
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      if (requestId === requestIdRef.current && currentProjectIdRef.current === projectId) {
        setError(err instanceof Error ? err : new Error("Failed to reset project profile"));
      }
      throw err;
    } finally {
      if (requestId === requestIdRef.current && currentProjectIdRef.current === projectId) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    setProfile(null);
    setMergedPolicy(null);
    setError(null);
    setLoading(false);
    if (typeof window !== "undefined" && projectId) {
      void fetchProfile(controller.signal);
    }
    return () => controller.abort();
  }, [fetchProfile, projectId]);

  return {
    profile,
    mergedPolicy,
    loading,
    error,
    fetchProfile,
    updateProfile,
    resetProfile,
  };
}
