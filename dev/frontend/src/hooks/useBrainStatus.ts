"use client";

import { useEffect, useState } from "react";

import { getBrainStatus, type BrainStatus } from "@/lib/api";

export function useBrainStatus() {
  const [brainStatus, setBrainStatus] = useState<BrainStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    void (async () => {
      try {
        setLoading(true);
        const payload = await getBrainStatus(controller.signal);
        if (!active || controller.signal.aborted) {
          return;
        }
        setBrainStatus(payload);
        setError(null);
      } catch (cause) {
        if (!active || controller.signal.aborted) {
          return;
        }
        setError(cause instanceof Error ? cause : new Error("Failed to load brain status."));
      } finally {
        if (active && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  return {
    brainStatus,
    loading,
    error,
  };
}
