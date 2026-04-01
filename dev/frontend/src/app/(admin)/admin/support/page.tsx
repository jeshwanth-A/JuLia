"use client";

import { useState } from "react";

import { cleanupStorage, getAccountOperations, lookupOrder, repairUsage } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export default function AdminSupportPage() {
  const [queryId, setQueryId] = useState("");
  const [lookupType, setLookupType] = useState<"order" | "account">("account");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [runningAction, setRunningAction] = useState<"cleanup" | "repair" | null>(null);

  const trimmedId = queryId.trim();

  const handleLookup = async () => {
    if (!trimmedId) {
      setError("Enter an account or order ID first.");
      return;
    }
    setIsLoading(true);
    setError(null);
    setResult(null);
    try {
      const response =
        lookupType === "order"
          ? await lookupOrder(trimmedId)
          : await getAccountOperations(trimmedId);
      setResult(response);
    } catch (cause) {
      setError(getErrorMessage(cause, "Lookup failed."));
    } finally {
      setIsLoading(false);
    }
  };

  const handleAccountAction = async (action: "cleanup" | "repair") => {
    if (!trimmedId) {
      setError("Enter an account ID before running an account repair.");
      return;
    }
    setRunningAction(action);
    setError(null);
    try {
      const response =
        action === "cleanup"
          ? await cleanupStorage(trimmedId)
          : await repairUsage(trimmedId, { recompute: true });
      setResult(response);
      toast.success(action === "cleanup" ? "Storage cleanup triggered." : "Usage repair triggered.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Support action failed.");
      setError(message);
      toast.error(message);
    } finally {
      setRunningAction(null);
    }
  };

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-3">
        <article className="route-card route-stack">
          <span className="route-label">Lookup mode</span>
          <h1 className="route-card-title" style={{ marginBottom: 0 }}>{lookupType === "account" ? "Account operations" : "Order lookup"}</h1>
          <p className="route-empty">Switch between account support and order resolution without leaving the console.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Current target</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{trimmedId || "No id entered"}</h2>
          <p className="route-empty">Use platform ids only. Free-form searches are not supported here.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Operator status</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{isLoading ? "Searching" : runningAction ? "Applying fix" : "Ready"}</h2>
          <p className="route-empty">{error || "Lookups and repair actions return raw backend payloads for verification."}</p>
        </article>
      </section>

      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Support search</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Lookup account or order</h2>
          <div className="route-grid-2">
            <label className="route-field">
              <span className="route-label">Lookup type</span>
              <select
                className="route-select"
                onChange={(event) => setLookupType(event.target.value as "order" | "account")}
                value={lookupType}
              >
                <option value="account">Account / user id</option>
                <option value="order">Order id</option>
              </select>
            </label>

            <label className="route-field">
              <span className="route-label">Target id</span>
              <input
                className="route-input"
                onChange={(event) => setQueryId(event.target.value)}
                placeholder={lookupType === "account" ? "user_12345" : "order_12345"}
                value={queryId}
              />
            </label>
          </div>

          <div className="route-inline">
            <button className="route-btn route-btn--primary" disabled={isLoading} onClick={() => void handleLookup()} type="button">
              {isLoading ? "Searching..." : "Run lookup"}
            </button>
            {lookupType === "account" ? (
              <>
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  disabled={runningAction !== null}
                  onClick={() => void handleAccountAction("cleanup")}
                  type="button"
                >
                  {runningAction === "cleanup" ? "Cleaning..." : "Clean storage"}
                </button>
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  disabled={runningAction !== null}
                  onClick={() => void handleAccountAction("repair")}
                  type="button"
                >
                  {runningAction === "repair" ? "Repairing..." : "Repair usage"}
                </button>
              </>
            ) : null}
          </div>
        </article>

        <article className="route-card route-stack">
          <span className="route-label">Response payload</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{result ? "Latest lookup" : "No lookup yet"}</h2>
          {result ? (
            <pre
              className="app-border"
              style={{
                margin: 0,
                padding: 16,
                borderRadius: 0,
                overflowX: "auto",
                background: "var(--app-bg-inset)",
                whiteSpace: "pre-wrap",
              }}
            >
              {JSON.stringify(result, null, 2)}
            </pre>
          ) : (
            <div className="ops-empty-panel">Run a lookup to inspect the full support payload here.</div>
          )}
        </article>
      </section>
    </section>
  );
}
