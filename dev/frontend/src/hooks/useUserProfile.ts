"use client";

import { useCallback, useEffect, useState } from "react";
import { getUserProfile, updateUserProfile, resetUserProfile, type UserProfile } from "@/lib/api";

export function useUserProfile() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchProfile = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      const data = await getUserProfile(signal);
      setProfile(data);
      setError(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to fetch user profile"));
    } finally {
      setLoading(false);
    }
  }, []);

  const updateProfile = useCallback(async (changes: Partial<UserProfile>) => {
    try {
      const data = await updateUserProfile(changes);
      setProfile(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to update user profile"));
      throw err;
    }
  }, []);

  const resetProfile = useCallback(async () => {
    try {
      setLoading(true);
      const data = await resetUserProfile();
      setProfile(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error("Failed to reset user profile"));
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void fetchProfile(controller.signal);
    }
    return () => controller.abort();
  }, [fetchProfile]);

  return {
    profile,
    loading,
    error,
    fetchProfile,
    updateProfile,
    resetProfile,
  };
}
