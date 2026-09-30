"use client";

import { useState } from "react";
import type { SettingsPayload } from "@/lib/api";
import { SearchableDropdown, type DropdownOption } from "@/components/ui/SearchableDropdown";
import {
  type OpenCodeProviderAuthMethod,
  type OpenCodeProviderDirectoryItem,
} from "@/hooks/OpenCodeProvider";
import { formatModelLabelWithToolCapability, formatProviderLabel, JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
import { Plus, X } from "lucide-react";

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
  compact?: boolean;
}

export function CompactionSettingsSection({
  settings,
  onUpdateValue,
  compact = false,
}: CompactionSettingsSectionProps) {
  const autoSummarize =
    getAtPath(settings, "plugin.tools.compaction.auto") !== false &&
    getAtPath(settings, "plugin.tools.summarize_memory") !== false;

  const updateAutoSummarize = (enabled: boolean) => {
    onUpdateValue("plugin.tools.compaction.auto", enabled);
    onUpdateValue("plugin.tools.summarize_memory", enabled);
    onUpdateValue("plugin.memory.strategy", enabled ? "summarized" : "sliding_window");
  };

  const content = (
    <div className="route-grid-2">
      <label className="route-field">
        <span className="route-label">Auto summarize old context</span>
        <select
          className="route-select"
          onChange={(event) => updateAutoSummarize(event.target.value === "true")}
          value={String(autoSummarize)}
        >
          <option value="true">enabled</option>
          <option value="false">disabled</option>
        </select>
      </label>
    </div>
  );

  if (compact) {
    return content;
  }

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
        {content}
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

function buildProviderOptions(providers: OpenCodeProviderDirectoryItem[]): DropdownOption[] {
  if (providers.length === 0) {
    return [{ label: "No Forge chat providers available", value: "", disabled: true }];
  }
  return providers.map((provider) => ({
    label: `${provider.name} (${formatProviderLabel(provider.id)})`,
    value: provider.id,
    description: provider.id,
  }));
}

function buildAuthMethodOptions(methods: OpenCodeProviderAuthMethod[]): DropdownOption[] {
  if (methods.length === 0) {
    return [{ label: "No auth methods available", value: "0", disabled: true }];
  }
  return methods.map((method, index) => ({
    label: method.label || (method.type === "api" ? "API key" : method.type),
    value: String(index),
    description: method.type,
  }));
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
  const connectReady = Boolean(selectedProviderId)
    && Boolean(selectedMethod)
    && busyProviderId === null
    && !oauthCompleting
    && (selectedMethod?.type !== "api" || Boolean(apiKey.trim()));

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
        {error ? <p className="route-error" role="alert">{error}</p> : null}
        <div className="route-stack">
          <div className="route-card provider-runtime-card" style={{ padding: 12 }}>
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
                    color: runtimeConnected ? "var(--app-success, #166534)" : "var(--app-error, #b91c1c)",
                    borderColor: runtimeConnected
                      ? "rgba(34, 197, 94, 0.24)"
                      : "rgba(239, 68, 68, 0.22)",
                  }}
                >
                  {runtimeConnected ? "Runtime Online" : "Runtime Offline"}
                </span>
                <button
                  className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
                role="alert"
                style={{ marginTop: 8, padding: "10px 12px", borderRadius: 8, background: "rgba(239, 68, 68, 0.06)", borderColor: "rgba(239, 68, 68, 0.18)" }}
              >
                <p className="route-error" style={{ margin: 0 }}>{providerError}</p>
                {!runtimeConnected && (
                  <p className="route-empty" style={{ margin: "6px 0 0", fontSize: "0.78rem" }}>
                    The Forge runtime engine is not reachable. Make sure it is running, then click Refresh.
                  </p>
                )}
              </div>
            )}

            <form
              autoComplete="off"
              onSubmit={(event) => {
                event.preventDefault();
                if (connectReady) {
                  onConnect();
                }
              }}
            >
              <div className="route-grid-2 provider-runtime-form-grid" style={{ marginTop: 8 }}>
                <label className="route-field">
                  <span className="route-label">Provider</span>
                  <SearchableDropdown
                    aria-label="Provider"
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={onSelectProvider}
                    options={buildProviderOptions(providers)}
                    placeholder="Select provider"
                    preferUpward={false}
                    searchPlaceholder="Search providers..."
                    showSearch={providers.length > 8}
                    style={{ width: "100%" }}
                    value={selectedProviderId}
                  />
                </label>

                <label className="route-field">
                  <span className="route-label">Auth method</span>
                  <SearchableDropdown
                    aria-label="Auth method"
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onSelectMethod(Number(value))}
                    options={buildAuthMethodOptions(selectedMethods)}
                    placeholder="Select auth method"
                    preferUpward={false}
                    searchPlaceholder="Search auth methods..."
                    showSearch={selectedMethods.length > 4}
                    style={{ width: "100%" }}
                    value={String(selectedMethodIndex)}
                  />
                </label>

                <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                  <span className="route-label">API key</span>
                  <input
                    autoComplete="off"
                    className="route-input"
                    name="forge-provider-api-key"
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
                  Browser sign-in is supported here. Forge will open the provider flow; if the popup is blocked, use Open in this browser from the dialog.
                </p>
              )}

              <div className="route-inline" style={{ justifyContent: "flex-end", marginTop: 8 }}>
                <button
                  className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!connectReady}
                  title={selectedMethod?.type === "api" && !apiKey.trim() ? "Enter an API key before connecting" : undefined}
                  type="submit"
                >
                  {busyProviderId !== null || oauthCompleting
                    ? "Working..."
                    : selectedMethod?.type === "oauth"
                      ? "Continue in browser"
                      : "Connect"}
                </button>
              </div>
            </form>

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
                            className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
                            onClick={() => onDisconnect(provider.id)}
                            disabled={busyProviderId === provider.id}
                            type="button"
                          >
                            {busyProviderId === provider.id ? "..." : "Disconnect"}
                          </button>
                          <button
                            className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
                            className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
                            onClick={() => onReconnect(provider.id)}
                            disabled={busyProviderId === provider.id}
                            type="button"
                          >
                            {busyProviderId === provider.id ? "..." : "Connect"}
                          </button>
                          {manageable && provider.disconnected && (
                            <button
                              className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
  permissionPolicies: Array<{
    id: string;
    label: string;
    description: string;
    toolIds: readonly string[];
    mode: PermissionState | "mixed";
  }>;
  onChangeDefaultPermission: (permission: PermissionState) => void;
  onChangePermissionPolicy: (toolIds: readonly string[], permission: PermissionState) => void;
  /** Dev-only master switch: full tool allow + network + auto-approve gates. */
  ultimateAccess?: boolean;
  /** When false, Ultimate control is hidden (Publish). */
  ultimateAvailable?: boolean;
  onChangeUltimateAccess?: (enabled: boolean) => void;
}

export function PermissionsSettingsSection({
  defaultPermission,
  permissionOptions,
  permissionPolicies,
  onChangeDefaultPermission,
  onChangePermissionPolicy,
  ultimateAccess = false,
  ultimateAvailable = false,
  onChangeUltimateAccess,
}: PermissionsSettingsSectionProps) {
  const locked = Boolean(ultimateAccess && ultimateAvailable);
  const effectiveDefault: PermissionState = locked ? "allow" : defaultPermission;

  const renderModeButtons = (
    currentMode: PermissionState | "mixed",
    onChange: (permission: PermissionState) => void,
    keyPrefix: string,
    policyLabel: string,
  ) => (
    <div className="settings-permission-row__options">
      {currentMode === "mixed" && !locked ? <span className="settings-permission-row__mixed">Mixed</span> : null}
      {permissionOptions.map((option) => (
        <button
          aria-label={`Set ${policyLabel} action policy to ${option}`}
          aria-pressed={currentMode === option}
          className={`route-chip focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed${currentMode === option ? " plugin-filter-chip--active" : ""}`}
          disabled={locked}
          key={`${keyPrefix}-${option}`}
          onClick={() => onChange(option)}
          title={locked ? "Locked by Ultimate — turn Ultimate off to edit" : `Set ${policyLabel} to ${option}`}
          type="button"
        >
          {option}
        </button>
      ))}
    </div>
  );

  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Action Policy</h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Control the Forge actions that affect privacy, files, network access, installs, generated assets, and agents.
          </p>
        </div>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        {ultimateAvailable ? (
          <div
            className="settings-permission-row"
            style={{
              border: locked
                ? "1px solid rgba(34, 197, 94, 0.45)"
                : "1px solid rgba(148, 163, 184, 0.25)",
              borderRadius: 12,
              padding: 12,
              background: locked ? "rgba(34, 197, 94, 0.08)" : "transparent",
            }}
          >
            <div className="settings-permission-row__copy" style={{ flex: 1 }}>
              <span className="settings-permission-row__title">Ultimate</span>
              <span className="settings-permission-row__description">
                Unlimited Dev: every Action Policy row becomes <strong>allow</strong>, sandbox network on,
                cost auto-approved, Don&apos;t Stop on, create-tools and store on, and the letter kit keeps
                CRUD / register_tool / list_items. God/parent/child structure stays yours. Ignored in Publish.
              </span>
            </div>
            <label
              className="route-inline"
              style={{ gap: 8, alignItems: "center", cursor: "pointer", userSelect: "none" }}
            >
              <input
                aria-label="Ultimate access"
                checked={ultimateAccess}
                className="accent-[var(--primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                onChange={(event) => onChangeUltimateAccess?.(event.target.checked)}
                type="checkbox"
              />
              <span
                aria-hidden="true"
                className="route-chip plugin-filter-chip--active"
                style={{ opacity: ultimateAccess ? 1 : 0.55 }}
              >
                {ultimateAccess ? "ON" : "OFF"}
              </span>
            </label>
          </div>
        ) : null}

        {locked ? (
          <div
            className="settings-permission-list"
            style={{ opacity: 0.7 }}
            aria-label="Ultimate access locks"
          >
            <div className="settings-permission-row">
              <div className="settings-permission-row__copy">
                <span className="settings-permission-row__title">Access locks (Ultimate)</span>
                <span className="settings-permission-row__description">
                  These are access gates — locked full-open while Ultimate is on. Turn Ultimate off to edit.
                </span>
              </div>
              <div className="settings-permission-row__options" style={{ flexWrap: "wrap", gap: 6 }}>
                <span className="route-chip plugin-filter-chip--active">action policy: allow</span>
                <span className="route-chip plugin-filter-chip--active">network: on</span>
                <span className="route-chip plugin-filter-chip--active">cost gates: auto</span>
                <span className="route-chip plugin-filter-chip--active">tools: all enabled</span>
              </div>
            </div>
          </div>
        ) : null}

        <div
          className="settings-permission-list"
          style={locked ? { opacity: 0.45, pointerEvents: "none", filter: "grayscale(0.35)" } : undefined}
          aria-disabled={locked || undefined}
        >
          <div className="settings-permission-row">
            <div className="settings-permission-row__copy">
              <span className="settings-permission-row__title">Everything else</span>
              <span className="settings-permission-row__description">
                Fallback approval mode for lower-risk or newly installed tools that are not covered below.
              </span>
            </div>
            {renderModeButtons(effectiveDefault, onChangeDefaultPermission, "default", "Everything else")}
          </div>
          {permissionPolicies.map((policy) => (
            <div className="settings-permission-row" key={policy.id}>
              <div className="settings-permission-row__copy">
                <span className="settings-permission-row__title">{policy.label}</span>
                <span className="settings-permission-row__description">{policy.description}</span>
                <span className="settings-permission-row__meta">{policy.toolIds.length} linked runtime actions</span>
              </div>
              {renderModeButtons(
                locked ? "allow" : policy.mode,
                (permission) => onChangePermissionPolicy(policy.toolIds, permission),
                policy.id,
                policy.label,
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

interface GitHubSettingsSectionProps {
  token: string;
  tokenSaved: boolean;
  baseUrl: string;
  timeoutSeconds: number;
  defaultOwner: string;
  defaultRepo: string;
  onTokenChange: (value: string) => void;
  onTokenSave: () => void;
  onTokenClear: () => void;
  onBaseUrlChange: (value: string) => void;
  onTimeoutChange: (value: number) => void;
  onDefaultOwnerChange: (value: string) => void;
  onDefaultRepoChange: (value: string) => void;
}

export function GitHubSettingsSection({
  token,
  tokenSaved,
  baseUrl,
  timeoutSeconds,
  defaultOwner,
  defaultRepo,
  onTokenChange,
  onTokenSave,
  onTokenClear,
  onBaseUrlChange,
  onTimeoutChange,
  onDefaultOwnerChange,
  onDefaultRepoChange,
}: GitHubSettingsSectionProps) {
  const [revealed, setRevealed] = useState(false);
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>GitHub</h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Paste a personal access token once. Fine-grained PAT (repo access) or classic PAT with repo scope.
            Never commit it — it stays in your Fora settings.
          </p>
        </div>
        <span className="route-chip">{tokenSaved ? "Connected" : "Not connected"}</span>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        <label className="route-field">
          <span className="route-label">Personal access token</span>
          <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
            <input
              aria-label="GitHub personal access token"
              autoComplete="new-password"
              className="route-input"
              onChange={(event) => onTokenChange(event.target.value)}
              placeholder={tokenSaved ? "Saved — paste a new token to replace" : "ghp_... or github_pat_..."}
              type={revealed ? "text" : "password"}
              value={token}
              style={{ flex: 1 }}
            />
            <button
              aria-label={revealed ? "Hide GitHub token" : "Reveal GitHub token"}
              className="route-btn route-btn--small route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
              onClick={() => setRevealed((current) => !current)}
              type="button"
            >
              {revealed ? "Hide" : "Reveal"}
            </button>
          </div>
        </label>
        <div className="route-inline" style={{ gap: 8 }}>
          <button
            className="route-btn route-btn--small route-btn--primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={!token.trim()}
            onClick={onTokenSave}
            type="button"
          >
            Save token
          </button>
          {tokenSaved ? (
            <button
              className="route-btn route-btn--small route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
              onClick={onTokenClear}
              type="button"
            >
              Remove
            </button>
          ) : null}
        </div>
        <div className="route-grid-2">
          <label className="route-field">
            <span className="route-label">Default owner (optional)</span>
            <input
              className="route-input"
              onChange={(event) => onDefaultOwnerChange(event.target.value)}
              placeholder="octocat"
              type="text"
              value={defaultOwner}
            />
          </label>
          <label className="route-field">
            <span className="route-label">Default repo (optional)</span>
            <input
              className="route-input"
              onChange={(event) => onDefaultRepoChange(event.target.value)}
              placeholder="hello-world"
              type="text"
              value={defaultRepo}
            />
          </label>
          <label className="route-field">
            <span className="route-label">API base URL</span>
            <input
              className="route-input"
              onChange={(event) => onBaseUrlChange(event.target.value)}
              placeholder="https://api.github.com"
              type="text"
              value={baseUrl}
            />
          </label>
          <label className="route-field">
            <span className="route-label">Request timeout (s)</span>
            <input
              className="route-input"
              max={120}
              min={5}
              onChange={(event) => onTimeoutChange(Number(event.target.value))}
              step={1}
              type="number"
              value={timeoutSeconds}
            />
          </label>
        </div>
      </div>
    </section>
  );
}

export interface FigmaSettingsSectionProps {
  token: string;
  tokenSaved: boolean;
  baseUrl: string;
  defaultFileKey: string;
  timeoutSeconds: number;
  onTokenChange: (value: string) => void;
  onTokenSave: () => void;
  onTokenClear: () => void;
  onBaseUrlChange: (value: string) => void;
  onDefaultFileKeyChange: (value: string) => void;
  onTimeoutChange: (value: number) => void;
}

export function FigmaSettingsSection({
  token,
  tokenSaved,
  baseUrl,
  defaultFileKey,
  timeoutSeconds,
  onTokenChange,
  onTokenSave,
  onTokenClear,
  onBaseUrlChange,
  onDefaultFileKeyChange,
  onTimeoutChange,
}: FigmaSettingsSectionProps) {
  const [revealed, setRevealed] = useState(false);
  return (
    <section className="route-card">
      <div
        className="route-inline"
        style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
      >
        <div className="route-stack" style={{ gap: 6 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>Figma</h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Paste a Figma Personal Access Token (starts with figd_). Generate from Figma Account Settings &gt; Personal access tokens.
            Never commit it — it stays in your Fora settings.
          </p>
        </div>
        <span className="route-chip">{tokenSaved ? "Connected" : "Not connected"}</span>
      </div>
      <div className="route-stack" style={{ marginTop: 16 }}>
        <label className="route-field">
          <span className="route-label">Personal access token</span>
          <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
            <input
              aria-label="Figma personal access token"
              autoComplete="new-password"
              className="route-input"
              onChange={(event) => onTokenChange(event.target.value)}
              placeholder={tokenSaved ? "Saved — paste a new token to replace" : "figd_..."}
              type={revealed ? "text" : "password"}
              value={token}
              style={{ flex: 1 }}
            />
            <button
              aria-label={revealed ? "Hide Figma token" : "Reveal Figma token"}
              className="route-btn route-btn--small route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
              onClick={() => setRevealed((current) => !current)}
              type="button"
            >
              {revealed ? "Hide" : "Reveal"}
            </button>
          </div>
        </label>
        <div className="route-inline" style={{ gap: 8 }}>
          <button
            className="route-btn route-btn--small route-btn--primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={!token.trim()}
            onClick={onTokenSave}
            type="button"
          >
            Save token
          </button>
          {tokenSaved ? (
            <button
              className="route-btn route-btn--small route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
              onClick={onTokenClear}
              type="button"
            >
              Remove
            </button>
          ) : null}
        </div>
        <div className="route-grid-2">
          <label className="route-field">
            <span className="route-label">Default file key or URL (optional)</span>
            <input
              className="route-input"
              onChange={(event) => onDefaultFileKeyChange(event.target.value)}
              placeholder="e.g. 1a2b3c... or https://figma.com/design/..."
              type="text"
              value={defaultFileKey}
            />
          </label>
          <label className="route-field">
            <span className="route-label">API base URL</span>
            <input
              className="route-input"
              onChange={(event) => onBaseUrlChange(event.target.value)}
              placeholder="https://api.figma.com"
              type="text"
              value={baseUrl}
            />
          </label>
          <label className="route-field">
            <span className="route-label">Request timeout (s)</span>
            <input
              className="route-input"
              max={120}
              min={5}
              onChange={(event) => onTimeoutChange(Number(event.target.value))}
              step={1}
              type="number"
              value={timeoutSeconds}
            />
          </label>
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
  const canAdd = Boolean(newName.trim())
    && (newType === "local" ? Boolean(newCommand.trim()) : Boolean(newUrl.trim()));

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
                    className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
                    onClick={() => onToggleEnabled(name, !Boolean(entry.enabled))}
                    type="button"
                  >
                    {Boolean(entry.enabled) ? "Disable" : "Enable"}
                  </button>
                  <button
                    className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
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
          <button
            className="route-btn route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={!canAdd}
            onClick={onAdd}
            title={canAdd ? "Add MCP server" : "Enter a server name and connection details"}
            type="button"
          >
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

function buildTaskRoutingModelOptions(currentModel: string, modelOptions: string[] = []): DropdownOption[] {
  const seen = new Set<string>();
  const options: DropdownOption[] = [];
  const addToken = (token: string) => {
    const normalized = token.trim();
    if (!normalized || seen.has(normalized)) {
      return;
    }
    seen.add(normalized);
    options.push({ label: formatModelLabelWithToolCapability(normalized), value: normalized });
  };

  addToken(currentModel);
  modelOptions.forEach(addToken);
  return options;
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
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>
            Model specializations (legacy)
          </h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Prefer Options → Model availability: tick parent/child models and set specialization text there.
            This legacy list is no longer shown in Settings.
          </p>
        </div>
        <button
          aria-label="Add specialization row"
          className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
          onClick={onAdd}
          type="button"
          title="Add specialization row"
        >
          <Plus aria-hidden="true" size={14} strokeWidth={2.25} />
          <span>Add row</span>
        </button>
      </div>
      <div className="route-stack" style={{ marginTop: 12, gap: 6 }}>
        {headings.length === 0 ? (
          <p className="route-empty">No rows. Use Options → Model availability instead.</p>
        ) : (
          headings.map((heading, index) => (
            <div
              className="settings-guild-preset-row"
              key={`${heading.name}-${index}`}
            >
              <div className="settings-guild-preset-row__top">
                <input
                  aria-label={`Guild preset heading ${index + 1}`}
                  className="route-input"
                  onChange={(event) => onPatch(index, { name: event.target.value })}
                  type="text"
                  value={heading.name}
                  placeholder="Heading name"
                />
                {modelOptions && modelOptions.length > 0 ? (
                  <SearchableDropdown
                    aria-label={`Default model for ${heading.name || "guild preset"}`}
                    className="settings-task-routing-model"
                    label={`Default model for ${heading.name || "guild preset"}`}
                    value={heading.default_model}
                    onValueChange={(value) => onPatch(index, { default_model: value })}
                    options={buildTaskRoutingModelOptions(heading.default_model, modelOptions)}
                    placeholder="Select model"
                    searchPlaceholder="Search guild models..."
                    preferUpward={false}
                    style={{ flex: "1 1 220px", minWidth: 160 }}
                  />
                ) : (
                  <input
                    aria-label={`Default model for ${heading.name || "guild preset"}`}
                    className="route-input"
                    onChange={(event) => onPatch(index, { default_model: event.target.value })}
                    placeholder="provider/model"
                    type="text"
                    value={heading.default_model}
                  />
                )}
                <button
                  aria-label={`Remove ${heading.name || "guild preset"}`}
                  className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
                  onClick={() => onRemove(index)}
                  type="button"
                  title={`Remove ${heading.name || "guild preset"}`}
                  style={{
                    padding: "4px 8px",
                    fontSize: "0.8rem",
                    color: "var(--text-muted, #9ca3af)",
                    flexShrink: 0,
                  }}
                >
                  <X aria-hidden="true" size={14} strokeWidth={2.25} />
                </button>
              </div>
              <textarea
                aria-label={`Guidance for ${heading.name || "guild preset"}`}
                className="route-input settings-guild-preset-row__guidance"
                onChange={(event) => onPatch(index, { guidance: event.target.value })}
                placeholder="Optional child-agent guidance"
                rows={2}
                value={heading.guidance ?? ""}
              />
            </div>
          ))
        )}
      </div>
    </section>
  );
}
