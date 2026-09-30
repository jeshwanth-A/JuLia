import React, { useCallback, useEffect, useMemo, useState } from "react";

import {
  useOpenCodeContext,
  type OpenCodeProviderAuthMethod,
  type OpenCodeProviderDirectoryItem,
} from "@/hooks/OpenCodeProvider";
import {
  filterJuLiaCompatibleProviders,
  JULIA_RUNTIME_COPY,
  formatProviderLabel,
  resolveJuLiaProviderConnectionState,
} from "@/lib/juliaRuntime";
import { getErrorMessage } from "@/lib/utils";
import {
  closeProviderAuthorizationWindow,
  openProviderAuthorizationInCurrentTab,
  openProviderAuthorizationUrl,
  preopenProviderAuthorizationWindow,
} from "@/components/workspace/settings/providerAuthorizationWindow";

interface ProviderSetupDialogProps {
  onDismiss: () => void;
  onOpenSettings: () => void;
}

type SetupStep = "select" | "connect";

function iconForProvider(providerID: string): string {
  const id = providerID.toLowerCase();
  if (id.includes("openai")) return "OA";
  if (id.includes("anthropic")) return "AN";
  if (id.includes("google")) return "GO";
  if (id.includes("github")) return "GH";
  if (id.includes("openrouter")) return "OR";
  if (id.includes("mistral")) return "MI";
  if (id.includes("groq")) return "GQ";
  if (id.includes("xai")) return "XA";
  if (id.includes("together")) return "TG";
  return providerID.slice(0, 2).toUpperCase();
}

function extractAuthorizationCode(instructions: string): string {
  const trimmed = instructions.trim();
  if (!trimmed) {
    return "";
  }
  const deviceCodeMatch = trimmed.match(/[A-Z0-9]{4}-[A-Z0-9]{4,5}/);
  if (deviceCodeMatch) {
    return deviceCodeMatch[0];
  }
  const separatorIndex = trimmed.indexOf(":");
  if (separatorIndex >= 0) {
    return trimmed.slice(separatorIndex + 1).trim();
  }
  return trimmed;
}

export function ProviderSetupDialog({ onDismiss, onOpenSettings }: ProviderSetupDialogProps) {
  const {
    listAvailableProviders,
    listProviderAuthMethods,
    connectProviderApiKey,
    reconnectProvider,
    authorizeProviderOAuth,
    completeProviderOAuth,
  } = useOpenCodeContext();

  const [step, setStep] = useState<SetupStep>("select");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [providers, setProviders] = useState<OpenCodeProviderDirectoryItem[]>([]);
  const [connectedProviderIDs, setConnectedProviderIDs] = useState<Set<string>>(new Set());
  const [authMethods, setAuthMethods] = useState<Record<string, OpenCodeProviderAuthMethod[]>>({});

  const [selectedProvider, setSelectedProvider] = useState<OpenCodeProviderDirectoryItem | null>(null);
  const [selectedMethod, setSelectedMethod] = useState<{ index: number; method: OpenCodeProviderAuthMethod } | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [oauthCode, setOauthCode] = useState("");
  const [oauthInstructions, setOauthInstructions] = useState("");
  const [oauthUrl, setOauthUrl] = useState("");
  const [oauthMode, setOauthMode] = useState<"auto" | "code" | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const providerChoices = useMemo(() => {
    const preferred = [
      "openai",
      "anthropic",
      "google",
      "nvidia",
      "openrouter",
      "groq",
      "mistral",
      "xai",
      "together",
      "togetherai",
      "github-copilot",
    ];
    const compatible = filterJuLiaCompatibleProviders(providers);
    return [...compatible].sort((a, b) => {
      const aIdx = preferred.indexOf(a.id);
      const bIdx = preferred.indexOf(b.id);
      if (aIdx >= 0 && bIdx >= 0) return aIdx - bIdx;
      if (aIdx >= 0) return -1;
      if (bIdx >= 0) return 1;
      return a.name.localeCompare(b.name);
    });
  }, [providers]);

  const providerConnections = useMemo(
    () =>
      providerChoices.map((provider) => ({
        provider,
        connection: resolveJuLiaProviderConnectionState(
          provider,
          connectedProviderIDs,
          authMethods[provider.id]?.length ?? 0,
        ),
      })),
    [authMethods, connectedProviderIDs, providerChoices],
  );
  const connectedCount = providerConnections.filter((entry) => entry.connection.connected).length;

  const selectedMethods = useMemo(() => {
    if (!selectedProvider) return [];
    return authMethods[selectedProvider.id] ?? [{ type: "api" as const, label: "API key" }];
  }, [authMethods, selectedProvider]);
  const oauthDisplayCode = useMemo(
    () => (oauthMode === "auto" ? extractAuthorizationCode(oauthInstructions) : ""),
    [oauthInstructions, oauthMode],
  );

  const resetConnectionState = () => {
    setSelectedMethod(null);
    setApiKey("");
    setOauthCode("");
    setOauthInstructions("");
    setOauthUrl("");
    setOauthMode(null);
  };

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [directory, methods] = await Promise.all([
        listAvailableProviders(),
        listProviderAuthMethods(),
      ]);
      setProviders(directory.all ?? []);
      setConnectedProviderIDs(new Set(directory.connected ?? []));
      setAuthMethods(methods ?? {});
    } catch (cause) {
      setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.providerSetupLoadFailed));
    } finally {
      setLoading(false);
    }
  }, [listAvailableProviders, listProviderAuthMethods]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!selectedProvider) {
      return;
    }
    const nextSelected = providerChoices.find((provider) => provider.id === selectedProvider.id) ?? null;
    if (nextSelected === null) {
      setSelectedProvider(providerChoices[0] ?? null);
    }
  }, [providerChoices, selectedProvider]);

  const completeOAuthConnection = useCallback(
    async (providerID: string, methodIndex: number, code?: string) => {
      await completeProviderOAuth(providerID, methodIndex, code);
      await load();
      onDismiss();
    },
    [completeProviderOAuth, load, onDismiss],
  );

  const continueToConnect = async () => {
    if (!selectedProvider) {
      setError(JULIA_RUNTIME_COPY.providerSetupContinueError);
      return;
    }
    const selectedConnection = providerConnections.find((entry) => entry.provider.id === selectedProvider.id)?.connection;
    if (selectedConnection?.connected) {
      setError(JULIA_RUNTIME_COPY.providerAlreadyConnected(selectedProvider.name));
      return;
    }
    if (selectedProvider.disconnected) {
      setSubmitting(true);
      setError(null);
      try {
        await reconnectProvider(selectedProvider.id);
        await load();
        onDismiss();
      } catch (cause) {
        setError(getErrorMessage(cause, `Failed to connect ${selectedProvider.name}.`));
      } finally {
        setSubmitting(false);
      }
      return;
    }
    setError(null);
    resetConnectionState();
    setStep("connect");
  };

  const beginMethod = async (index: number, method: OpenCodeProviderAuthMethod) => {
    if (!selectedProvider) return;
    setSelectedMethod({ index, method });
    setError(null);
    setOauthCode("");
    setOauthInstructions("");
    setOauthUrl("");
    setOauthMode(null);

    if (method.type !== "oauth") {
      return;
    }

    setSubmitting(true);
    const authWindow = preopenProviderAuthorizationWindow();
    try {
      const authorization = await authorizeProviderOAuth(selectedProvider.id, index);
      setOauthInstructions(authorization?.instructions ?? "");
      setOauthUrl(authorization?.url ?? "");
      const nextMode = authorization?.method ?? "code";
      setOauthMode(nextMode);
      if (authorization?.url) {
        openProviderAuthorizationUrl(authorization.url, authWindow);
      } else {
        closeProviderAuthorizationWindow(authWindow);
      }
      if (nextMode === "auto") {
        await completeOAuthConnection(selectedProvider.id, index);
      }
    } catch (cause) {
      closeProviderAuthorizationWindow(authWindow);
      setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.providerSetupOauthFailed));
    } finally {
      setSubmitting(false);
    }
  };

  const connectSelected = async () => {
    if (!selectedProvider || !selectedMethod) {
      setError(JULIA_RUNTIME_COPY.providerAuthMethodRequired);
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      if (selectedMethod.method.type === "api") {
        if (!apiKey.trim()) {
          setError(JULIA_RUNTIME_COPY.providerApiKeyRequired);
          return;
        }
        await connectProviderApiKey(selectedProvider.id, apiKey.trim());
      } else {
        const code = oauthCode.trim();
        if (oauthMode !== "auto" && !code) {
          setError(JULIA_RUNTIME_COPY.providerOAuthCodeRequired);
          return;
        }
        await completeOAuthConnection(selectedProvider.id, selectedMethod.index, code || undefined);
      }

      if (selectedMethod.method.type === "api") {
        await load();
        onDismiss();
      }
    } catch (cause) {
      setError(getErrorMessage(cause, `Failed to connect ${selectedProvider.name}.`));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[9998]">
      <div
        aria-describedby="provider-setup-dialog-description"
        aria-labelledby="provider-setup-dialog-title"
        aria-modal="true"
        className="bg-[var(--app-surface)] rounded-[10px] border border-[var(--app-border)] w-[min(760px,95vw)] max-h-[85vh] shadow-[0_18px_52px_rgba(0,0,0,0.35)] flex flex-col"
        role="dialog"
      >
        <div className="px-5 py-4 border-b border-[var(--app-border)] flex items-start justify-between gap-4">
          <div>
            <h3 className="m-0 text-[1.1rem] font-semibold" id="provider-setup-dialog-title">{JULIA_RUNTIME_COPY.providerSetupTitle}</h3>
            <p className="m-0 mt-1 text-[var(--app-text-muted)] text-sm" id="provider-setup-dialog-description">
              {JULIA_RUNTIME_COPY.providerSetupDescription}
            </p>
          </div>
          <div className="text-xs text-[var(--app-text-muted)] pt-1">Connected: {connectedCount}</div>
        </div>

        <div className="px-5 py-4 overflow-y-auto flex flex-col gap-4">
          {loading ? (
            <p className="m-0 text-sm text-[var(--app-text-muted)]">{JULIA_RUNTIME_COPY.providerSetupLoading}</p>
          ) : (
            <>
              {step === "select" ? (
                <>
                  <div className="text-sm font-semibold">Choose a model provider</div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {providerChoices.map((provider) => {
                      const connection = providerConnections.find((entry) => entry.provider.id === provider.id)?.connection
                        ?? resolveJuLiaProviderConnectionState(provider, connectedProviderIDs, authMethods[provider.id]?.length ?? 0);
                      const isConnected = connection.connected;
                      const active = selectedProvider?.id === provider.id;
                      return (
                        <button
                          type="button"
                          aria-pressed={active}
                          key={provider.id}
                          onClick={() => {
                            setSelectedProvider(provider);
                            setError(null);
                          }}
                          className={`text-left rounded-[6px] border px-3 py-2.5 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] ${
                            active
                              ? "border-[var(--app-accent)] bg-[var(--app-accent-soft)]"
                              : "border-[var(--app-border)] bg-[var(--app-surface)] hover:bg-[var(--app-surface-hover)]"
                          }`}
                        >
                          <div className="flex items-center gap-2">
                            <span className="w-6 h-6 rounded-md bg-[var(--app-bg-subtle)] border border-[var(--app-border)] text-[10px] font-bold flex items-center justify-center">
                              {iconForProvider(provider.id)}
                            </span>
                            <span className="font-medium">{provider.name}</span>
                            {isConnected && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-600/40">
                                Connected
                              </span>
                            )}
                          </div>
                          <div className="mt-1 text-xs text-[var(--app-text-muted)]">
                            {formatProviderLabel(provider.id)} • {Object.keys(provider.models ?? {}).length} models • {provider.id}
                          </div>
                          <div className="mt-1 text-xs text-[var(--app-text-muted)]">{connection.detail}</div>
                        </button>
                      );
                    })}
                  </div>
                </>
              ) : (
                <>
                  <div className="route-inline" style={{ justifyContent: "space-between" }}>
                    <div className="text-sm font-semibold">Connect {selectedProvider?.name}</div>
                    <button
                      type="button"
                      className="route-chip"
                      onClick={() => {
                        setStep("select");
                        setError(null);
                      }}
                    >
                      Back
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {selectedMethods.map((method, index) => {
                      const active = selectedMethod?.index === index;
                      return (
                        <button
                          aria-pressed={active}
                          type="button"
                          key={`${method.type}-${index}`}
                          onClick={() => {
                            void beginMethod(index, method);
                          }}
                          className={`route-chip ${active ? "plugin-filter-chip--active" : ""}`}
                          disabled={submitting}
                        >
                          {method.label || (method.type === "api" ? "API key" : "OAuth")}
                        </button>
                      );
                    })}
                  </div>

                  {selectedMethod?.method.type === "api" && (
                    <label className="route-field">
                      <span className="route-label">API key</span>
                      <input
                        className="route-input"
                        type="password"
                        placeholder="sk-..."
                        value={apiKey}
                        onChange={(event) => setApiKey(event.target.value)}
                        autoFocus
                      />
                    </label>
                  )}

                  {selectedMethod?.method.type === "oauth" && (
                    <div className="route-stack">
                      <p className="route-empty">
                        {oauthInstructions || "Complete OAuth in the browser, then paste the code here if prompted."}
                      </p>
                      {oauthMode === "auto" && oauthDisplayCode && (
                        <div className="rounded-[6px] border border-[var(--app-border)] bg-[var(--app-bg-subtle)] px-3 py-2">
                          <div className="text-[11px] font-medium text-[var(--app-text-muted)]">
                            Confirmation code
                          </div>
                          <div className="mt-1 font-mono text-sm text-[var(--app-text)]">{oauthDisplayCode}</div>
                        </div>
                      )}
                      {oauthUrl && (
                        <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                          <button
                            className="route-btn route-btn--secondary route-btn--small"
                            onClick={() => openProviderAuthorizationInCurrentTab(oauthUrl)}
                            type="button"
                          >
                            Open in this browser
                          </button>
                          <button
                            className="route-chip"
                            onClick={() => openProviderAuthorizationUrl(oauthUrl)}
                            type="button"
                          >
                            Open new tab
                          </button>
                        </div>
                      )}
                      {oauthMode === "code" ? (
                        <label className="route-field">
                          <span className="route-label">Authorization code</span>
                          <input
                            className="route-input"
                            type="text"
                            placeholder="Paste code here"
                            value={oauthCode}
                            onChange={(event) => setOauthCode(event.target.value)}
                          />
                        </label>
                      ) : (
                        <div className="flex items-center gap-2 text-sm text-[var(--app-text-muted)]">
                          <span aria-hidden="true" className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--app-accent)]" />
                          Waiting for the provider to finish authorization...
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}

              {error && <p className="m-0 text-sm text-[var(--app-error)]">{error}</p>}
            </>
          )}
        </div>

        <div className="px-5 py-4 border-t border-[var(--app-border)] flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onDismiss}
            className="px-3 py-2 rounded-[6px] border border-[var(--app-border)] bg-transparent cursor-pointer hover:bg-[var(--app-surface-hover)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          >
            Later
          </button>
          <button
            type="button"
            onClick={onOpenSettings}
            className="px-3 py-2 rounded-[6px] border border-[var(--app-border)] bg-transparent cursor-pointer hover:bg-[var(--app-surface-hover)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          >
            Settings
          </button>
          <button
            type="button"
            onClick={() => {
              if (step === "select") {
                void continueToConnect();
                return;
              }
              void connectSelected();
            }}
            disabled={loading || submitting || (step === "connect" && !selectedMethod)}
            className="px-3 py-2 rounded-[6px] border-none bg-[var(--app-accent)] text-white cursor-pointer font-semibold hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          >
            {step === "select"
              ? selectedProvider?.disconnected
                ? "Connect"
                : "Continue"
              : submitting
                ? "Connecting..."
                : "Connect"}
          </button>
        </div>
      </div>
    </div>
  );
}
