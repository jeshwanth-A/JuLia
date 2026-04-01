"use client";

import { useCallback, useEffect, useState } from "react";
import { getProjectProfile, updateProjectProfile, resetProjectProfile, previewTurnPayload, type ProjectProfile, type TurnInjectionPayload } from "@/lib/api";

export function useProjectProfile(projectId: string | null) {
  const [profile, setProfile] = useState<ProjectProfile | null>(null);
  const [mergedPolicy, setMergedPolicy] = useState<TurnInjectionPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const fetchProfile = useCallback(async (signal?: AbortSignal) => {
    if (!projectId) {
      setProfile(null);
      setMergedPolicy(null);
      return;
    }
    try {
      setLoading(true);
      const [profileData, policyData] = await Promise.all([
        getProjectProfile(projectId, signal),
        previewTurnPayload({ project_id: projectId }),
      ]);
      setProfile(profileData);
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to fetch project profile"));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  const updateProfile = useCallback(async (changes: Partial<ProjectProfile>) => {
    if (!projectId) return;
    try {
      const data = await updateProjectProfile(projectId, changes);
      setProfile(data);
      // Re-fetch merged policy to reflect updates
      const policyData = await previewTurnPayload({ project_id: projectId });
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to update project profile"));
      throw err;
    }
  }, [projectId]);

  const resetProfile = useCallback(async () => {
    if (!projectId) return;
    try {
      setLoading(true);
      const data = await resetProjectProfile(projectId);
      setProfile(data);
      const policyData = await previewTurnPayload({ project_id: projectId });
      setMergedPolicy(policyData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to reset project profile"));
      throw err;
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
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
