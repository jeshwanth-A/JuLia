"use client";

import { useCallback, useEffect, useState } from "react";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  useAgents,
  type AgentDefinition,
  type AdapterManifest,
  type AdapterSettingsSchema,
  type AdapterSchemaResponse,
} from "@/hooks/useAgents";

// ─── Icons ────────────────────────────────────────────────────────────────────

const RefreshIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="23 4 23 10 17 10" /><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
  </svg>
);

const TrashIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
  </svg>
);

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);

const EditIcon = () => (
  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
  </svg>
);

const WarnIcon = () => (
  <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
    <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

// ─── Health Badge ─────────────────────────────────────────────────────────────

const CONNECTION_STATE_STYLES: Record<string, { bg: string; color: string; label: string }> = {
  ok: { bg: "rgba(34,197,94,0.12)", color: "rgb(34,197,94)", label: "OK" },
  connected: { bg: "rgba(34,197,94,0.12)", color: "rgb(34,197,94)", label: "Connected" },
  degraded: { bg: "rgba(234,179,8,0.14)", color: "rgb(234,179,8)", label: "Degraded" },
  misconfigured: { bg: "rgba(239,68,68,0.12)", color: "rgb(239,68,68)", label: "Misconfigured" },
  unauthorized: { bg: "rgba(239,68,68,0.12)", color: "rgb(239,68,68)", label: "Unauthorized" },
  unavailable: { bg: "rgba(239,68,68,0.12)", color: "rgb(239,68,68)", label: "Unavailable" },
  disabled: { bg: "rgba(148,163,184,0.12)", color: "rgb(148,163,184)", label: "Disabled" },
};

function normalizeAdapterSettingsSchema(
  schema: AdapterSchemaResponse["settings_schema"] | null | undefined
): AdapterSettingsSchema {
  if (!schema || typeof schema !== "object") return {};

  const record = schema as Record<string, unknown>;
  const properties = record.properties;
  if (properties && typeof properties === "object") {
    return properties as AdapterSettingsSchema;
  }

  return record as AdapterSettingsSchema;
}

function HealthBadge({ agent }: { agent: AgentDefinition }) {
  const rawState = (agent.connection_state || "").toLowerCase().trim();
  // If agent is disabled AND has a more specific failure state, prefer the failure state.
  // Only fall back to "disabled" when there is no richer connection_state.
  const specificFailureStates = new Set(["misconfigured", "unauthorized", "unavailable", "degraded"]);
  const effectiveState =
    !agent.enabled && !specificFailureStates.has(rawState)
      ? "disabled"
      : rawState || (!agent.enabled ? "disabled" : "unknown");
  const style = CONNECTION_STATE_STYLES[effectiveState];

  if (!style) {
    return (
      <span
        data-testid="health-badge"
        data-connection-state={effectiveState}
        style={{
          fontSize: "0.65rem",
          padding: "0.1rem 0.35rem",
          borderRadius: 4,
          background: "rgba(148,163,184,0.1)",
          color: "var(--app-text-muted)",
        }}
      >
        {effectiveState}
      </span>
    );
  }

  return (
    <span
      data-testid="health-badge"
      data-connection-state={effectiveState}
      style={{
        fontSize: "0.65rem",
        padding: "0.1rem 0.35rem",
        borderRadius: 4,
        background: style.bg,
        color: style.color,
        fontWeight: 600,
        letterSpacing: "0.02em",
      }}
    >
      {style.label}
    </span>
  );
}

// ─── Adapter selector (backend-driven) ───────────────────────────────────────

function AdapterSelect({
  value,
  onChange,
  manifests,
  manifestsLoading,
}: {
  value: string;
  onChange: (v: string) => void;
  manifests: AdapterManifest[];
  manifestsLoading: boolean;
}) {
  if (manifestsLoading) {
    return (
      <input
        aria-label="Adapter ID"
        className="sidebar-filter-input"
        placeholder="Adapter ID (loading manifests…)"
        value={value}
        onChange={e => onChange(e.target.value)}
        data-testid="adapter-input-fallback"
      />
    );
  }

  if (manifests.length === 0) {
    return (
      <input
        aria-label="Adapter ID"
        className="sidebar-filter-input"
        placeholder="Adapter ID"
        value={value}
        onChange={e => onChange(e.target.value)}
        data-testid="adapter-input-fallback"
      />
    );
  }

  return (
    <select
      aria-label="Adapter"
      className="sidebar-filter-input"
      value={value}
      onChange={e => onChange(e.target.value)}
      data-testid="adapter-select"
    >
      <option value="">— choose adapter —</option>
      {manifests.map(m => (
        <option key={m.adapter_id} value={m.adapter_id}>
          {m.label || m.adapter_id}
          {m.mode ? ` (${m.mode})` : ""}
        </option>
      ))}
    </select>
  );
}

// ─── Settings schema form ─────────────────────────────────────────────────────

function SettingsSchemaForm({
  schema,
  secretFields,
  values,
  onChange,
}: {
  schema: AdapterSettingsSchema;
  secretFields: string[];
  values: Record<string, unknown>;
  onChange: (key: string, value: unknown) => void;
}) {
  const entries = Object.entries(schema);
  if (entries.length === 0) return null;

  return (
    <div style={{ marginTop: "0.5rem" }}>
      <div style={{ fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.3rem", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em" }}>
        Adapter Settings
      </div>
      {entries.map(([key, field]) => {
        const isSecret =
          secretFields.includes(key) ||
          field.secret === true ||
          field["x-secret"] === true ||
          field.format === "password";
        const currentValue = values[key] ?? field.default ?? "";

        if (field.type === "boolean") {
          return (
            <label key={key} style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.75rem", cursor: "pointer", marginBottom: "0.3rem" }}>
              <input
                type="checkbox"
                checked={Boolean(currentValue)}
                onChange={e => onChange(key, e.target.checked)}
                data-testid={`settings-field-${key}`}
              />
              {key}
              {field.description && <span style={{ color: "var(--app-text-muted)" }}>— {field.description}</span>}
            </label>
          );
        }

        if (field.enum && field.enum.length > 0) {
          return (
            <div key={key} style={{ marginBottom: "0.3rem" }}>
              <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.15rem" }}>{key}</label>
              <select
                className="sidebar-filter-input"
                value={String(currentValue)}
                onChange={e => onChange(key, e.target.value)}
                data-testid={`settings-field-${key}`}
              >
                {field.enum!.map((opt: string) => <option key={opt} value={opt}>{opt}</option>)}
              </select>
            </div>
          );
        }

        return (
          <div key={key} style={{ marginBottom: "0.3rem" }}>
            <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.15rem" }}>
              {key}
              {isSecret && <span style={{ color: "rgb(234,179,8)", marginLeft: "0.3rem" }}>🔑 secret</span>}
            </label>
            <input
              className="sidebar-filter-input"
              type={isSecret ? "password" : (field.type === "number" || field.type === "integer") ? "number" : "text"}
              placeholder={isSecret ? "••••••••" : (field.description || key)}
              value={isSecret ? "" : String(currentValue)}
              onChange={e => onChange(key, field.type === "number" || field.type === "integer" ? Number(e.target.value) : e.target.value)}
              autoComplete="off"
              data-testid={`settings-field-${key}`}
              data-secret={isSecret ? "true" : undefined}
            />
          </div>
        );
      })}
    </div>
  );
}

// ─── Edit Form (per-agent) ────────────────────────────────────────────────────

interface AgentEditFormProps {
  agent: AgentDefinition;
  manifests: AdapterManifest[];
  manifestsLoading: boolean;
  fetchAdapterSettingsSchema: (id: string) => Promise<AdapterSchemaResponse | null>;
  onSave: (updates: Partial<AgentDefinition> & { settings?: Record<string, unknown> }) => Promise<void>;
  onCancel: () => void;
}

function AgentEditForm({
  agent,
  manifests,
  manifestsLoading,
  fetchAdapterSettingsSchema,
  onSave,
  onCancel,
}: AgentEditFormProps) {
  const [name, setName] = useState(agent.name);
  const [description, setDescription] = useState(agent.description || "");
  const [adapter, setAdapter] = useState(agent.adapter);
  const [adapterRef, setAdapterRef] = useState(agent.adapter_ref || "");
  const [profile, setProfile] = useState(agent.profile || "");
  const [settingsRef, setSettingsRef] = useState(agent.settings_ref || "");
  const [capabilities, setCapabilities] = useState<Record<string, boolean>>(
    Object.fromEntries(Object.entries(agent.capabilities || {}).map(([k, v]) => [k, Boolean(v)]))
  );
  const [settingsValues, setSettingsValues] = useState<Record<string, unknown>>({});
  const [schema, setSchema] = useState<AdapterSchemaResponse | null>(null);
  const [schemaLoading, setSchemaLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Load schema when adapter changes
  useEffect(() => {
    if (!adapter) { setSchema(null); setSchemaLoading(false); return; }
    let cancelled = false;
    setSchemaLoading(true);
    fetchAdapterSettingsSchema(adapter)
      .then(s => { if (!cancelled) setSchema(s); })
      .catch(() => { if (!cancelled) setSchema(null); })
      .finally(() => { if (!cancelled) setSchemaLoading(false); });
    return () => { cancelled = true; };
  }, [adapter, fetchAdapterSettingsSchema]);

  const handleSave = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      const updates: Partial<AgentDefinition> & { settings?: Record<string, unknown> } = {
        name: name.trim() || agent.name,
        description,
        adapter,
        capabilities,
        adapter_ref: adapterRef || undefined,
        profile: profile || undefined,
        settings_ref: settingsRef || undefined,
      };
      if (Object.keys(settingsValues).length > 0) {
        updates.settings = settingsValues;
      }
      await onSave(updates);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Save failed");
      setSaving(false);
    }
  };

  const secretFields = schema?.secret_fields ?? [];
  const schemaFields = normalizeAdapterSettingsSchema(schema?.settings_schema);

  return (
    <div
      style={{ padding: "0.5rem", borderBottom: "1px solid var(--app-border)", background: "rgba(255,255,255,0.02)" }}
      data-testid="agent-edit-form"
    >
      {/* Name */}
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Name</label>
        <input aria-label="Agent name" className="sidebar-filter-input" value={name} onChange={e => setName(e.target.value)} placeholder="Agent name" />
      </div>

      {/* Description */}
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Description</label>
        <input aria-label="Agent description" className="sidebar-filter-input" value={description} onChange={e => setDescription(e.target.value)} placeholder="Optional description" />
      </div>

      {/* Adapter */}
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Adapter</label>
        <AdapterSelect value={adapter} onChange={setAdapter} manifests={manifests} manifestsLoading={manifestsLoading} />
      </div>

      {/* Adapter ref / profile / settings ref */}
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Adapter Ref</label>
        <input aria-label="Adapter ref" className="sidebar-filter-input" value={adapterRef} onChange={e => setAdapterRef(e.target.value)} placeholder="Optional adapter ref" />
      </div>
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Profile</label>
        <input aria-label="Adapter profile" className="sidebar-filter-input" value={profile} onChange={e => setProfile(e.target.value)} placeholder="Optional profile" />
      </div>
      <div style={{ marginBottom: "0.35rem" }}>
        <label style={{ display: "block", fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.1rem" }}>Settings Ref</label>
        <input className="sidebar-filter-input" type="password" value={settingsRef} onChange={e => setSettingsRef(e.target.value)} placeholder="Optional settings ref (secret)" autoComplete="off" data-testid="settings-ref-field" data-secret="true" />
      </div>

      {/* Capabilities */}
      <div style={{ marginBottom: "0.35rem" }}>
        <div style={{ fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.2rem", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em" }}>Capabilities</div>
        {Object.entries(capabilities).map(([cap, val]) => (
          <label key={cap} style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.75rem", cursor: "pointer", marginBottom: "0.2rem" }}>
            <input
              type="checkbox"
              checked={val}
              onChange={e => setCapabilities(prev => ({ ...prev, [cap]: e.target.checked }))}
            />
            {cap}
          </label>
        ))}
      </div>

      {/* Settings schema fields */}
      {schemaLoading && (
        <div style={{ fontSize: "0.7rem", color: "var(--app-text-muted)", marginBottom: "0.3rem" }}>Loading settings schema…</div>
      )}
      {!schemaLoading && Object.keys(schemaFields).length > 0 && (
        <SettingsSchemaForm
          schema={schemaFields}
          secretFields={secretFields}
          values={settingsValues}
          onChange={(key, value) => setSettingsValues(prev => ({ ...prev, [key]: value }))}
        />
      )}

      {saveError && (
        <div style={{ fontSize: "0.72rem", color: "rgb(239,68,68)", marginBottom: "0.3rem" }}>{saveError}</div>
      )}

      <div style={{ display: "flex", gap: "0.4rem", marginTop: "0.4rem" }}>
        <button className="sidebar-bulk-btn" onClick={handleSave} disabled={saving} data-testid="edit-save-btn">
          {saving ? "Saving…" : "Save"}
        </button>
        <button className="sidebar-bulk-btn" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </div>
  );
}

// ─── Create Form ──────────────────────────────────────────────────────────────

function CreateAgentForm({
  manifests,
  manifestsLoading,
  onSpawn,
  onCancel,
}: {
  manifests: AdapterManifest[];
  manifestsLoading: boolean;
  onSpawn: (payload: Partial<AgentDefinition>) => Promise<void>;
  onCancel: () => void;
}) {
  const [newAgentId, setNewAgentId] = useState("");
  const [newAdapterId, setNewAdapterId] = useState("");
  const [spawning, setSpawning] = useState(false);
  const [spawnError, setSpawnError] = useState<string | null>(null);

  // Preselect first manifest once loaded
  useEffect(() => {
    if (!newAdapterId && manifests.length > 0) {
      setNewAdapterId(manifests[0].adapter_id);
    }
  }, [manifests, newAdapterId]);

  const handleSpawn = async () => {
    if (!newAgentId.trim()) return;
    if (!newAdapterId.trim()) {
      setSpawnError("Choose an adapter before spawning.");
      return;
    }
    setSpawning(true);
    setSpawnError(null);
    try {
      await onSpawn({
        agent_id: newAgentId.trim(),
        adapter: newAdapterId,
        name: newAgentId.trim(),
        capabilities: {
          can_manage_files: true,
          can_manage_visions: true,
          can_register_tools: true,
        },
      });
      onCancel();
    } catch (err) {
      setSpawnError(err instanceof Error ? err.message : "Failed to spawn agent");
      setSpawning(false);
    }
  };

  const selectedManifest = manifests.find(m => m.adapter_id === newAdapterId);

  return (
    <div style={{ padding: "0.5rem", borderBottom: "1px solid var(--app-border)" }} data-testid="create-agent-form">
      <input
        aria-label="Agent ID"
        className="sidebar-filter-input"
        style={{ marginBottom: "0.4rem" }}
        placeholder="Agent ID"
        value={newAgentId}
        onChange={e => setNewAgentId(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter") handleSpawn(); }}
        data-testid="new-agent-id-input"
      />
      <div style={{ marginBottom: "0.4rem" }}>
        <AdapterSelect
          value={newAdapterId}
          onChange={setNewAdapterId}
          manifests={manifests}
          manifestsLoading={manifestsLoading}
        />
      </div>

      {selectedManifest && selectedManifest.connection_state && !["ok", "connected", ""].includes(selectedManifest.connection_state) && (
        <div style={{ fontSize: "0.7rem", color: "rgb(234,179,8)", marginBottom: "0.35rem", display: "flex", alignItems: "center", gap: "0.3rem" }}>
          <WarnIcon /> Adapter health: {selectedManifest.connection_state}
        </div>
      )}

      {spawnError && (
        <div style={{ fontSize: "0.72rem", color: "rgb(239,68,68)", marginBottom: "0.3rem" }}>{spawnError}</div>
      )}

      <div style={{ display: "flex", gap: "0.4rem" }}>
        <button className="sidebar-bulk-btn" onClick={handleSpawn} disabled={spawning} data-testid="spawn-btn">
          {spawning ? "Spawning…" : "Spawn"}
        </button>
        <button className="sidebar-bulk-btn" onClick={onCancel} disabled={spawning}>
          Cancel
        </button>
      </div>
    </div>
  );
}

// ─── Agent Card ───────────────────────────────────────────────────────────────

function AgentCard({
  agent,
  activeAgentId,
  manifests,
  manifestsLoading,
  fetchAdapterSettingsSchema,
  switchAgent,
  enableAgent,
  disableAgent,
  deleteAgent,
  updateAgent,
}: {
  agent: AgentDefinition;
  activeAgentId: string | null;
  manifests: AdapterManifest[];
  manifestsLoading: boolean;
  fetchAdapterSettingsSchema: (id: string) => Promise<AdapterSchemaResponse | null>;
  switchAgent: (id: string) => Promise<void>;
  enableAgent: (id: string) => Promise<void>;
  disableAgent: (id: string) => Promise<void>;
  deleteAgent: (id: string) => Promise<void>;
  updateAgent: (id: string, updates: Partial<AgentDefinition>) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(false);

  const isActive = agent.agent_id === activeAgentId;
  const isKnownAdapter = manifests.length === 0 || manifests.some(m => m.adapter_id === agent.adapter);

  const doAction = useCallback(async (fn: () => Promise<void>) => {
    setBusy(true);
    try { await fn(); } finally { setBusy(false); }
  }, []);

  const handleSave = async (updates: Partial<AgentDefinition>) => {
    await updateAgent(agent.agent_id, updates);
    setEditing(false);
  };

  const adapterLabel = (() => {
    const m = manifests.find(x => x.adapter_id === agent.adapter);
    if (m) return `${m.label || m.adapter_id}${m.mode ? ` · ${m.mode}` : ""}`;
    return agent.adapter || "unknown";
  })();

  return (
    <div
      data-testid={`agent-card-${agent.agent_id}`}
      className={`work-item-card agent-card ${isActive ? "work-item-card--selected" : ""}`}
    >
      <div className="agent-card__header">
        <div className="agent-card__identity">
          <div className="agent-card__title-row">
            <span className="work-item-card-title agent-card__title">
              {agent.name || agent.agent_id}
            </span>
            <HealthBadge agent={agent} />
            {!isKnownAdapter && (
              <span
                data-testid="unsupported-adapter-badge"
                className="agent-card__unsupported"
              >
                <WarnIcon /> Unsupported adapter
              </span>
            )}
          </div>
          <div className="agent-card__adapter">
            {adapterLabel}
          </div>
        </div>

        <div className="agent-card__actions">
          {!isActive && (
            <button
              onClick={() => doAction(() => switchAgent(agent.agent_id))}
              className="sidebar-bulk-btn agent-card__action"
              disabled={busy}
              data-testid={`switch-btn-${agent.agent_id}`}
            >
              Switch
            </button>
          )}
          <button
            aria-label={agent.enabled ? `Disable ${agent.name || agent.agent_id}` : `Enable ${agent.name || agent.agent_id}`}
            onClick={() => doAction(() => agent.enabled ? disableAgent(agent.agent_id) : enableAgent(agent.agent_id))}
            className="sidebar-bulk-btn agent-card__action"
            disabled={busy}
            data-testid={`toggle-btn-${agent.agent_id}`}
          >
            {agent.enabled ? "Disable" : "Enable"}
          </button>
          <button
            aria-expanded={editing}
            aria-label={`Edit ${agent.name || agent.agent_id}`}
            onClick={() => setEditing(e => !e)}
            className={`sidebar-icon-btn agent-card__icon-action${editing ? " sidebar-icon-btn--active" : ""}`}
            title="Edit agent"
            data-testid={`edit-btn-${agent.agent_id}`}
          >
            <EditIcon />
          </button>
          <button
            aria-label={`Delete ${agent.name || agent.agent_id}`}
            onClick={() => setPendingDelete(true)}
            className="sidebar-icon-btn agent-card__icon-action agent-card__icon-action--danger"
            disabled={busy}
            title={`Delete ${agent.agent_id}`}
            data-testid={`delete-btn-${agent.agent_id}`}
          >
            <TrashIcon />
          </button>
        </div>
      </div>

      <div className="agent-card__id-row">
        <span className="agent-card__id">{agent.agent_id}</span>
        {isActive && <span className="agent-card__active-badge">Active</span>}
      </div>

      {pendingDelete && (
        <ConfirmDialog
          cancelLabel="Keep agent"
          confirmLabel={busy ? "Deleting…" : "Delete agent"}
          description={`This permanently deletes "${agent.name || agent.agent_id}" (${agent.agent_id}).`}
          isPending={busy}
          onCancel={() => setPendingDelete(false)}
          onConfirm={() => {
            setPendingDelete(false);
            void doAction(() => deleteAgent(agent.agent_id));
          }}
          open
          title="Delete this agent?"
          tone="danger"
        />
      )}

      {/* Edit form — shown below the card header, independent of lifecycle buttons */}
      {editing && (
        <AgentEditForm
          agent={agent}
          manifests={manifests}
          manifestsLoading={manifestsLoading}
          fetchAdapterSettingsSchema={fetchAdapterSettingsSchema}
          onSave={handleSave}
          onCancel={() => setEditing(false)}
        />
      )}
    </div>
  );
}

// ─── Panel ────────────────────────────────────────────────────────────────────

export function AgentsPanel() {
  const {
    agents,
    activeAgentId,
    loading,
    error,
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
  } = useAgents();

  const [isCreating, setIsCreating] = useState(false);

  const activeAgent = agents.find(a => a.agent_id === activeAgentId);
  const otherAgents = [...agents].filter(a => a.agent_id !== activeAgentId).sort((a, b) => {
    if (a.enabled && !b.enabled) return -1;
    if (!a.enabled && b.enabled) return 1;
    return a.name.localeCompare(b.name);
  });

  return (
    <div className="sidebar-panel">
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Agents</h3>
        <div className="sidebar-header-actions">
          <button
            aria-expanded={isCreating}
            aria-label={isCreating ? "Close agent creator" : "Spawn agent"}
            className={`sidebar-icon-btn${isCreating ? " sidebar-icon-btn--active" : ""}`}
            onClick={() => setIsCreating(c => !c)}
            title="Spawn Agent"
            type="button"
            data-testid="spawn-toggle-btn"
          >
            <PlusIcon />
          </button>
          <button
            aria-label="Refresh agents"
            className="sidebar-icon-btn"
            onClick={() => fetchAgents()}
            title="Refresh"
            type="button"
          >
            <RefreshIcon />
          </button>
        </div>
      </div>

      {isCreating && (
        <CreateAgentForm
          manifests={adapterManifests}
          manifestsLoading={manifestsLoading}
          onSpawn={spawnAgent}
          onCancel={() => setIsCreating(false)}
        />
      )}

      <div className="sidebar-list">
        {loading && agents.length === 0 ? (
          <div className="sidebar-empty" role="status">Loading agents…</div>
        ) : error ? (
          <div className="sidebar-empty sidebar-empty--error" role="alert">
            {error.message}
            <button className="sidebar-empty__action" onClick={() => fetchAgents()} type="button">
              Retry
            </button>
          </div>
        ) : agents.length === 0 ? (
          <div className="sidebar-empty sidebar-empty--actionable">
            <p className="sidebar-empty__title">No agents yet</p>
            <p className="sidebar-empty__copy">Spawn an agent to give this workspace a second brain.</p>
            <button className="sidebar-empty__action" onClick={() => setIsCreating(true)} type="button">
              Spawn agent
            </button>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
            {activeAgent && (
              <div>
                <div style={{ fontSize: "0.75rem", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--app-text-muted)", marginBottom: "0.5rem", padding: "0 0.5rem" }}>
                  Active Brain
                </div>
                <AgentCard
                  key={activeAgent.agent_id}
                  agent={activeAgent}
                  activeAgentId={activeAgentId}
                  manifests={adapterManifests}
                  manifestsLoading={manifestsLoading}
                  fetchAdapterSettingsSchema={fetchAdapterSettingsSchema}
                  switchAgent={switchAgent}
                  enableAgent={enableAgent}
                  disableAgent={disableAgent}
                  deleteAgent={deleteAgent}
                  updateAgent={updateAgent}
                />
              </div>
            )}
            {otherAgents.length > 0 && (
              <div>
                <div style={{ fontSize: "0.75rem", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--app-text-muted)", marginBottom: "0.5rem", padding: "0 0.5rem" }}>
                  Available Brains
                </div>
                {otherAgents.map(agent => (
                  <AgentCard
                    key={agent.agent_id}
                    agent={agent}
                    activeAgentId={activeAgentId}
                    manifests={adapterManifests}
                    manifestsLoading={manifestsLoading}
                    fetchAdapterSettingsSchema={fetchAdapterSettingsSchema}
                    switchAgent={switchAgent}
                    enableAgent={enableAgent}
                    disableAgent={disableAgent}
                    deleteAgent={deleteAgent}
                    updateAgent={updateAgent}
                  />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
