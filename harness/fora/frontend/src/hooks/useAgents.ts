"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { request } from "@/lib/api";
import {
  type AgentDefinition,
  type AgentHealth,
  type AgentLifecycleResponse,
} from "@/lib/generated/contracts";

export type { AgentDefinition, AgentHealth, AgentLifecycleResponse };

export interface AdapterSettingsSchemaField {
  type?: string;
  description?: string;
  default?: unknown;
  enum?: string[];
  format?: string;
  minimum?: number;
  maximum?: number;
  secret?: boolean;
  "x-secret"?: boolean;
  [key: string]: unknown;
}

export type AdapterSettingsSchema = Record<string, AdapterSettingsSchemaField>;

export interface AdapterManifest {
  adapter_id: string;
  label?: string;
  mode?: string;
  description?: string | null;
  settings_schema?: Record<string, unknown>;
  health?: AgentHealth;
  connection_state?: string;
  feature_flags?: Record<string, boolean> | null;
  metadata?: Record<string, unknown> | null;
  [key: string]: unknown;
}

interface AdapterManifestListResponse {
  adapters?: AdapterManifest[];
  manifests?: AdapterManifest[];
  count?: number;
}

export interface AdapterSchemaResponse {
  adapter_id?: string;
  settings_schema?: Record<string, unknown>;
  secret_fields?: string[];
  [key: string]: unknown;
}

export function useAgents() {
  const [agents, setAgents] = useState<AgentDefinition[]>([]);
  const [activeAgentId, setActiveAgentId] = useState<string | null>(null);
  const [adapterManifests, setAdapterManifests] = useState<AdapterManifest[]>([]);
  const [loading, setLoading] = useState(true);
  const [manifestsLoading, setManifestsLoading] = useState(true);
  const [agentsError, setAgentsError] = useState<Error | null>(null);
  const [manifestsError, setManifestsError] = useState<Error | null>(null);
  const agentsRequestId = useRef(0);

  const fetchAgents = useCallback(async () => {
    const requestId = ++agentsRequestId.current;
    try {
      setLoading(true);
      const data = await request<AgentLifecycleResponse>("/api/agent/lifecycle");
      if (requestId !== agentsRequestId.current) return;
      setAgents(data.agents || []);
      setActiveAgentId(data.active_agent_id || null);
      setAgentsError(null);
    } catch (err) {
      if (requestId !== agentsRequestId.current) return;
      setAgentsError(err instanceof Error ? err : new Error("Failed to fetch agents"));
    } finally {
      if (requestId === agentsRequestId.current) setLoading(false);
    }
  }, []);

  const fetchAdapterManifests = useCallback(async (signal?: AbortSignal) => {
    try {
      setManifestsLoading(true);
      const data = await request<AdapterManifestListResponse>("/api/agent/adapters", { signal });
      const adapters = Array.isArray(data?.adapters) ? data.adapters : [];
      const manifests = Array.isArray(data?.manifests) ? data.manifests : [];
      setAdapterManifests(adapters.length > 0 ? adapters : manifests);
      setManifestsError(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        return;
      }
      setManifestsError(err instanceof Error ? err : new Error("Failed to load adapter manifests"));
    } finally {
      if (!signal?.aborted) setManifestsLoading(false);
    }
  }, []);

  const refresh = useCallback(async () => {
    await Promise.all([fetchAgents(), fetchAdapterManifests()]);
  }, [fetchAdapterManifests, fetchAgents]);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof window !== "undefined") {
      void fetchAgents();
      void fetchAdapterManifests(controller.signal);
    }
    return () => controller.abort();
  }, [fetchAdapterManifests, fetchAgents]);

  const spawnAgent = useCallback(
    async (payload: Partial<AgentDefinition> & { settings?: Record<string, unknown> }) => {
      await request<Record<string, unknown>>("/api/agent/register", {
        method: "POST",
        body: JSON.stringify({
          agent_id: payload.agent_id ?? payload.name ?? "",
          adapter: payload.adapter ?? "",
          name: payload.name ?? payload.agent_id ?? "",
          description: payload.description ?? "",
          capabilities: payload.capabilities ?? {},
          enabled: payload.enabled ?? true,
          metadata: payload.metadata ?? {},
          adapter_settings: payload.settings,
          adapter_ref: payload.adapter_ref,
          profile: payload.profile,
          settings_ref: payload.settings_ref,
          status: payload.status,
          health: payload.health ?? {},
        }),
      });
      await refresh();
    },
    [refresh],
  );

  const updateAgent = useCallback(
    async (agentId: string, updates: Partial<AgentDefinition> & { settings?: Record<string, unknown> }) => {
      await request<Record<string, unknown>>(`/api/agent/${encodeURIComponent(agentId)}`, {
        method: "PATCH",
        body: JSON.stringify((({ settings, ...fields }) => ({
          ...fields,
          ...(settings !== undefined ? { adapter_settings: settings } : {}),
        }))(updates)),
      });
      await refresh();
    },
    [refresh],
  );

  const deleteAgent = useCallback(
    async (agentId: string) => {
      await request<Record<string, unknown>>(`/api/agent/${encodeURIComponent(agentId)}`, {
        method: "DELETE",
      });
      await refresh();
    },
    [refresh],
  );

  const enableAgent = useCallback(
    async (agentId: string) => {
      await request<Record<string, unknown>>("/api/agent/enable", {
        method: "POST",
        body: JSON.stringify({ agent_id: agentId }),
      });
      await refresh();
    },
    [refresh],
  );

  const disableAgent = useCallback(
    async (agentId: string) => {
      await request<Record<string, unknown>>("/api/agent/disable", {
        method: "POST",
        body: JSON.stringify({ agent_id: agentId }),
      });
      await refresh();
    },
    [refresh],
  );

  const switchAgent = useCallback(
    async (agentId: string) => {
      await request<Record<string, unknown>>("/api/agent/switch", {
        method: "POST",
        body: JSON.stringify({ agent_id: agentId }),
      });
      await refresh();
    },
    [refresh],
  );

  const fetchAdapterSettingsSchema = useCallback(async (adapterId: string) => {
    if (!adapterId.trim()) {
      return null;
    }
    return request<AdapterSchemaResponse>(`/api/agent/adapters/${encodeURIComponent(adapterId)}/settings-schema`);
  }, []);

  return {
    agents,
    activeAgentId,
    loading,
    error: agentsError ?? manifestsError,
    fetchAgents,
    spawnAgent,
    updateAgent,
    deleteAgent,
    enableAgent,
    disableAgent,
    switchAgent,
    adapterManifests,
    manifestsLoading,
    fetchAdapterSettingsSchema,
  };
}
