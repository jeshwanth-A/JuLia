"use client";

import { useCallback, useEffect, useState } from "react";
import {
  acceptPreferenceLearningProposal,
  listPreferenceLearningEvents,
  listPreferenceLearningProposals,
  rejectPreferenceLearningProposal,
  revertPreferenceLearningEvent,
  type PreferenceLearningEvent,
  type PreferenceLearningProposal,
} from "@/lib/api";

export function usePreferenceLearning() {
  const [proposals, setProposals] = useState<PreferenceLearningProposal[]>([]);
  const [events, setEvents] = useState<PreferenceLearningEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      const [proposalData, eventData] = await Promise.all([
        listPreferenceLearningProposals(signal),
        listPreferenceLearningEvents(25, signal),
      ]);
      setProposals(proposalData.proposals);
      setEvents(eventData.events);
      setError(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err : new Error("Failed to load preference learning data"));
    } finally {
      setLoading(false);
    }
  }, []);

  const acceptProposal = useCallback(async (proposalId: string) => {
    await acceptPreferenceLearningProposal(proposalId);
    await refresh();
  }, [refresh]);

  const rejectProposal = useCallback(async (proposalId: string) => {
    await rejectPreferenceLearningProposal(proposalId);
    await refresh();
  }, [refresh]);

  const revertEvent = useCallback(async (eventId: string) => {
    await revertPreferenceLearningEvent(eventId);
    await refresh();
  }, [refresh]);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void refresh(controller.signal);
    }
    return () => controller.abort();
  }, [refresh]);

  return {
    proposals,
    events,
    loading,
    error,
    refresh,
    acceptProposal,
    rejectProposal,
    revertEvent,
  };
}
