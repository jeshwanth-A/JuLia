"use client";

import type { SettingsPayload } from "@/lib/api";
import {
  type OpenCodeProviderAuthMethod,
  type OpenCodeProviderDirectoryItem,
} from "@/hooks/OpenCodeProvider";
import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

import { getAtPath } from "./settingsUtils";
import type {
  McpType,
  PermissionState,
  SaveState,
  TaskRoutingHeading,
} from "./settingsTypes";

interface CompactionSettingsSectionProps {
  settings: SettingsPayload;
  onUpdateValue: (path: string, value: unknown) => void;
}

export function CompactionSettingsSection({
  settings,
  onUpdateValue,
}: CompactionSettingsSectionProps) {
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Compaction</h3>
          <p className="route-copy" style={{ margin: 0 }}>Configure context window token management limits.</p>
        </div>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        <div className="route-grid-2">
          <label className="route-field">
            <span className="route-label">Auto compaction</span>
            <select
              className="route-select"
              onChange={(event) => onUpdateValue("plugin.tools.compaction.auto", event.target.value === "true")}
              value={String(Boolean(getAtPath(settings, "plugin.tools.compaction.auto")))}
            >
              <option value="true">enabled</option>
              <option value="false">disabled</option>
            </select>
          </label>
          <label className="route-field" style={{ gridColumn: "1 / -1" }}>
            <span className="route-label">Reserved tokens</span>
            <input
              className="route-input"
              min={0}
              onChange={(event) => onUpdateValue("plugin.tools.compaction.reserved", Number(event.target.value || "0"))}
              type="number"
              value={String(Number(getAtPath(settings, "plugin.tools.compaction.reserved") ?? 2048))}
            />
          </label>
        </div>
      </div>
    </section>
  );
}

export interface ProviderWithStatus {
  provider: OpenCodeProviderDirectoryItem;
  connected: boolean;
  detail: string;
  manageable: boolean;
}

interface OpenCodeProviderSettingsSectionProps {
  runtimeConnected: boolean;
  saveState: SaveState;
  error: string | null;
  providerError: string | null;
  providers: OpenCodeProviderDirectoryItem[];
  selectedProviderId: string;
  selectedMethods: OpenCodeProviderAuthMethod[];
  selectedMethodIndex: number;
  selectedMethod: OpenCodeProviderAuthMethod | null;
  apiKey: string;
  busyProviderId: string | null;
  oauthCompleting: boolean;
  loading: boolean;
  allProviderStatuses: ProviderWithStatus[];
  onRefresh: () => void;
  onSelectProvider: (providerId: string) => void;
  onSelectMethod: (methodIndex: number) => void;
  onChangeApiKey: (value: string) => void;
  onConnect: () => void;
  onDisconnect: (providerId: string) => void;
  onReconnect: (providerId: string) => void;
  onRequestDelete: (provider: OpenCodeProviderDirectoryItem) => void;
}

export function OpenCodeProviderSettingsSection({
  runtimeConnected,
  saveState,
  error,
  providerError,
  providers,
  selectedProviderId,
  selectedMethods,
  selectedMethodIndex,
  selectedMethod,
  apiKey,
  busyProviderId,
  oauthCompleting,
  loading,
  allProviderStatuses,
  onRefresh,
  onSelectProvider,
  onSelectMethod,
  onChangeApiKey,
  onConnect,
  onDisconnect,
  onReconnect,
  onRequestDelete,
}: OpenCodeProviderSettingsSectionProps) {
  const connectedProviderCount = allProviderStatuses.filter((entry) => entry.connected).length;

  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Provider &amp; Model Runtime</h3>
        </div>
        {saveState === "idle" ? null : (
          <span className={`settings-save-indicator settings-save-indicator--${saveState}`} role="status" aria-live="polite">
            {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Save failed"}
          </span>
        )}
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        {error ? <p className="route-error">{error}</p> : null}
        <div className="route-stack">
          <div className="route-card" style={{ padding: 12 }}>
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <div className="ui-block-title">{JULIA_RUNTIME_COPY.providerSettingsTitle}</div>
                <p className="route-empty" style={{ marginTop: 4 }}>
                  {JULIA_RUNTIME_COPY.providerSettingsDescription}
                </p>
                {allProviderStatuses.length > 0 && (
                  <p className="route-empty" style={{ marginTop: 4 }}>
                    Connected: {connectedProviderCount} / {allProviderStatuses.length}
                  </p>
                )}
              </div>
              <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
                <span
                  className="route-chip"
                  style={{
                    background: runtimeConnected
                      ? "rgba(34, 197, 94, 0.1)"
                      : "rgba(239, 68, 68, 0.1)",
                    color: runtimeConnected ? "#166534" : "#b91c1c",
                    borderColor: runtimeConnected
                      ? "rgba(34, 197, 94, 0.24)"
                      : "rgba(239, 68, 68, 0.22)",
                  }}
                >
                  {runtimeConnected ? "Runtime Online" : "Runtime Offline"}
                </span>
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  onClick={onRefresh}
                  type="button"
                >
                  Refresh
                </button>
              </div>
            </div>

            {providerError && (
              <div
                className="app-border"
                style={{ marginTop: 8, padding: "10px 12px", background: "rgba(239, 68, 68, 0.06)", borderColor: "rgba(239, 68, 68, 0.18)" }}
              >
                <p className="route-error" style={{ margin: 0 }}>{providerError}</p>
                {!runtimeConnected && (
                  <p className="route-empty" style={{ margin: "6px 0 0", fontSize: "0.78rem" }}>
                    The Forge runtime engine is not reachable. Make sure it is running, then click Refresh.
                  </p>
                )}
              </div>
            )}

            <div className="route-grid-2" style={{ marginTop: 8 }}>
              <label className="route-field">
                <span className="route-label">Provider</span>
                <select
                  className="route-select"
                  value={selectedProviderId}
                  onChange={(event) => onSelectProvider(event.target.value)}
                >
                  {providers.length === 0 ? <option value="">No Forge chat providers available</option> : null}
                  {providers.map((provider) => (
                    <option key={provider.id} value={provider.id}>
                      {provider.name} ({provider.id})
                    </option>
                  ))}
                </select>
              </label>

              <label className="route-field">
                <span className="route-label">Auth method</span>
                <select
                  className="route-select"
                  value={String(selectedMethodIndex)}
                  onChange={(event) => onSelectMethod(Number(event.target.value))}
                >
                  {selectedMethods.map((method, index) => (
                    <option key={`${method.type}-${index}`} value={String(index)}>
                      {method.label || method.type}
                    </option>
                  ))}
                </select>
              </label>

              <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                <span className="route-label">API key</span>
                <input
                  className="route-input"
                  type="password"
                  placeholder={
                    selectedMethod?.type === "api"
                      ? "sk-..."
                      : "This method uses browser sign-in instead of an API key."
                  }
                  value={apiKey}
                  onChange={(event) => onChangeApiKey(event.target.value)}
                  disabled={selectedMethod?.type !== "api"}
                />
              </label>
            </div>

            {selectedMethod?.type === "oauth" && (
              <p className="route-empty" style={{ marginTop: 8 }}>
                Browser sign-in is supported here. Forge will open the provider flow and finish the connection in-place.
              </p>
            )}

            <div className="route-inline" style={{ justifyContent: "flex-end", marginTop: 8 }}>
              <button
                className="route-btn route-btn--secondary route-btn--small"
                onClick={onConnect}
                disabled={!selectedProviderId || busyProviderId !== null || oauthCompleting}
                type="button"
              >
                {busyProviderId !== null || oauthCompleting
                  ? "Working..."
                  : selectedMethod?.type === "oauth"
                    ? "Continue in browser"
                    : "Connect"}
              </button>
            </div>

            {allProviderStatuses.length > 0 && (
              <div className="route-stack" style={{ marginTop: 12, gap: 6 }}>
                {allProviderStatuses.map(({ provider, connected, detail, manageable }) => (
                  <div
                    className="route-inline"
                    key={`opencode-${provider.id}`}
                    style={{
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                      padding: "8px 10px",
                      borderRadius: 6,
                      background: connected
                        ? "rgba(34, 197, 94, 0.04)"
                        : "rgba(156, 163, 175, 0.04)",
                      border: `1px solid ${connected ? "rgba(34, 197, 94, 0.15)" : "rgba(156, 163, 175, 0.12)"}`,
                    }}
                  >
                    <div className="route-stack" style={{ gap: 2, flex: 1, minWidth: 0 }}>
                      <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
                        <span
                          style={{
                            width: 7,
                            height: 7,
                            borderRadius: "50%",
                            background: connected ? "#22c55e" : "#9ca3af",
                            flexShrink: 0,
                          }}
                        />
                        <span className="route-label" style={{ margin: 0 }}>
                          {provider.name}
                        </span>
                      </div>
                      <span className="route-empty" style={{ paddingLeft: 15 }}>{detail}</span>
                    </div>
                    <div className="route-inline" style={{ gap: 6, flexShrink: 0 }}>
                      {connected && manageable && (
                        <>
                          <button
                            className="route-btn route-btn--secondary route-btn--small"
                            onClick={() => onDisconnect(provider.id)}
                            disabled={busyProviderId === provider.id}
                            type="button"
                          >
                            {busyProviderId === provider.id ? "..." : "Disconnect"}
                          </button>
                          <button
                            className="route-btn route-btn--secondary route-btn--small"
                            onClick={() => onRequestDelete(provider)}
                            disabled={busyProviderId === provider.id}
                            type="button"
                            style={{ color: "var(--danger, #ef4444)" }}
                          >
                            Delete
                          </button>
                        </>
                      )}
                      {connected && !manageable && (
                        <span className="route-empty" style={{ fontSize: "0.72rem" }}>Managed externally</span>
                      )}
                      {!connected && (
                        <>
                          <button
                            className="route-btn route-btn--secondary route-btn--small"
                            onClick={() => onReconnect(provider.id)}
                            disabled={busyProviderId === provider.id}
                            type="button"
                          >
                            {busyProviderId === provider.id ? "..." : "Connect"}
                          </button>
                          {manageable && provider.disconnected && (
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              onClick={() => onRequestDelete(provider)}
                              disabled={busyProviderId === provider.id}
                              type="button"
                              style={{ color: "var(--danger, #ef4444)" }}
                            >
                              Delete
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
            {allProviderStatuses.length === 0 && !loading && (
              <p className="route-empty" style={{ marginTop: 8 }}>{JULIA_RUNTIME_COPY.providerSettingsEmpty}</p>
            )}
            {loading && allProviderStatuses.length === 0 && (
              <p className="route-empty" style={{ marginTop: 8 }}>Loading providers...</p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

interface PermissionsSettingsSectionProps {
  defaultPermission: PermissionState;
  permissionOptions: PermissionState[];
  permissionToolIds: string[];
  permissionFor: (toolId: string) => PermissionState;
  formatToolLabel: (toolId: string) => string;
  onChangeDefaultPermission: (permission: PermissionState) => void;
  onChangePermission: (toolId: string, permission: PermissionState) => void;
}

export function PermissionsSettingsSection({
  defaultPermission,
  permissionOptions,
  permissionToolIds,
  permissionFor,
  formatToolLabel,
  onChangeDefaultPermission,
  onChangePermission,
}: PermissionsSettingsSectionProps) {
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Permissions</h3>
          <p className="route-copy" style={{ margin: 0 }}>Configure default approval modes for Forge actions.</p>
        </div>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        <div className="route-stack">
          <div className="route-inline" style={{ justifyContent: "space-between" }}>
            <span className="route-label" style={{ margin: 0 }}>Default</span>
            <div className="route-inline">
              {permissionOptions.map((option) => (
                <button
                  className={`route-chip${defaultPermission === option ? " plugin-filter-chip--active" : ""}`}
                  key={`default-${option}`}
                  onClick={() => onChangeDefaultPermission(option)}
                  type="button"
                >
                  {option}
                </button>
              ))}
            </div>
          </div>
          {permissionToolIds.length > 0 ? (
            permissionToolIds.map((toolId) => {
              const current = permissionFor(toolId);
              return (
                <div className="route-inline" key={toolId} style={{ justifyContent: "space-between" }}>
                  <span className="route-label" style={{ margin: 0 }}>{formatToolLabel(toolId)}</span>
                  <div className="route-inline">
                    {permissionOptions.map((option) => (
                      <button
                        className={`route-chip${current === option ? " plugin-filter-chip--active" : ""}`}
                        key={`${toolId}-${option}`}
                        onClick={() => onChangePermission(toolId, option)}
                        type="button"
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })
          ) : (
            <p className="route-empty">No key permission controls available.</p>
          )}
        </div>
      </div>
    </section>
  );
}

interface McpServersSectionProps {
  entries: Array<[string, Record<string, unknown>]>;
  newName: string;
  newType: McpType;
  newCommand: string;
  newUrl: string;
  onSetNewName: (value: string) => void;
  onSetNewType: (value: McpType) => void;
  onSetNewCommand: (value: string) => void;
  onSetNewUrl: (value: string) => void;
  onToggleEnabled: (name: string, enabled: boolean) => void;
  onRemove: (name: string) => void;
  onAdd: () => void;
}

export function McpServersSection({
  entries,
  newName,
  newType,
  newCommand,
  newUrl,
  onSetNewName,
  onSetNewType,
  onSetNewCommand,
  onSetNewUrl,
  onToggleEnabled,
  onRemove,
  onAdd,
}: McpServersSectionProps) {
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>MCP Servers</h3>
          <p className="route-copy" style={{ margin: 0 }}>Connect local and remote servers for extended Agent context.</p>
        </div>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        <div className="route-stack">
          {entries.length === 0 ? (
            <p className="route-empty">No MCP servers configured.</p>
          ) : (
            entries.map(([name, entry]) => (
              <div className="route-inline" key={name} style={{ justifyContent: "space-between" }}>
                <div>
                  <div className="ui-block-title">{name}</div>
                  <p className="route-empty">{String(entry.type ?? "local")}</p>
                </div>
                <div className="route-inline">
                  <button
                    className="route-btn route-btn--secondary route-btn--small"
                    onClick={() => onToggleEnabled(name, !Boolean(entry.enabled))}
                    type="button"
                  >
                    {Boolean(entry.enabled) ? "Disable" : "Enable"}
                  </button>
                  <button
                    className="route-btn route-btn--secondary route-btn--small"
                    onClick={() => onRemove(name)}
                    type="button"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))
          )}
          <div className="route-grid-2">
            <label className="route-field">
              <span className="route-label">Server name</span>
              <input
                className="route-input"
                onChange={(event) => onSetNewName(event.target.value)}
                placeholder="filesystem"
                type="text"
                value={newName}
              />
            </label>
            <label className="route-field">
              <span className="route-label">Type</span>
              <select
                className="route-select"
                onChange={(event) => onSetNewType(event.target.value === "remote" ? "remote" : "local")}
                value={newType}
              >
                <option value="local">local</option>
                <option value="remote">remote</option>
              </select>
            </label>
            {newType === "local" ? (
              <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                <span className="route-label">Command</span>
                <input
                  className="route-input"
                  onChange={(event) => onSetNewCommand(event.target.value)}
                  type="text"
                  value={newCommand}
                />
              </label>
            ) : (
              <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                <span className="route-label">URL</span>
                <input
                  className="route-input"
                  onChange={(event) => onSetNewUrl(event.target.value)}
                  placeholder="https://example.com/mcp"
                  type="url"
                  value={newUrl}
                />
              </label>
            )}
          </div>
          <button className="route-btn route-btn--secondary" onClick={onAdd} type="button">
            Add MCP server
          </button>
        </div>
      </div>
    </section>
  );
}

interface TaskRoutingSectionProps {
  headings: TaskRoutingHeading[];
  modelOptions?: string[];
  onAdd: () => void;
  onPatch: (index: number, patch: Partial<TaskRoutingHeading>) => void;
  onRemove: (index: number) => void;
}

export function TaskRoutingSection({
  headings,
  modelOptions,
  onAdd,
  onPatch,
  onRemove,
}: TaskRoutingSectionProps) {
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Task Routing</h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Define task headings and their default models for delegated work.
          </p>
        </div>
        <button
          className="route-btn route-btn--secondary route-btn--small"
          onClick={onAdd}
          type="button"
          title="Add heading"
        >
          +
        </button>
      </div>
      <div className="route-stack" style={{ marginTop: 12, gap: 6 }}>
        {headings.length === 0 ? (
          <p className="route-empty">No routing headings configured. Click + to add one.</p>
        ) : (
          headings.map((heading, index) => (
            <div
              className="route-inline"
              key={`${heading.name}-${index}`}
              style={{
                gap: 8,
                alignItems: "center",
                padding: "8px 10px",
                borderRadius: 6,
                background: "rgba(156, 163, 175, 0.04)",
                border: "1px solid rgba(156, 163, 175, 0.12)",
              }}
            >
              <input
                className="route-input"
                onChange={(event) => onPatch(index, { name: event.target.value })}
                type="text"
                value={heading.name}
                placeholder="Heading name"
                style={{ flex: 1, minWidth: 100 }}
              />
              {modelOptions && modelOptions.length > 0 ? (
                <select
                  className="route-select"
                  value={heading.default_model}
                  onChange={(event) => onPatch(index, { default_model: event.target.value })}
                  style={{ flex: 1, minWidth: 140 }}
                >
                  {!modelOptions.includes(heading.default_model) && heading.default_model && (
                    <option value={heading.default_model}>{heading.default_model}</option>
                  )}
                  {modelOptions.map((token) => (
                    <option key={token} value={token}>{token}</option>
                  ))}
                </select>
              ) : (
                <input
                  className="route-input"
                  onChange={(event) => onPatch(index, { default_model: event.target.value })}
                  placeholder="provider/model"
                  type="text"
                  value={heading.default_model}
                  style={{ flex: 1, minWidth: 140 }}
                />
              )}
              <button
                className="route-btn route-btn--secondary route-btn--small"
                onClick={() => onRemove(index)}
                type="button"
                title="Remove heading"
                style={{
                  padding: "4px 8px",
                  fontSize: "0.8rem",
                  color: "var(--text-muted, #9ca3af)",
                  flexShrink: 0,
                }}
              >
                ×
              </button>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
