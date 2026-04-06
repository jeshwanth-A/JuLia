"use client";

import { useEffect, useMemo, useState } from "react";

import { getInfrastructureMonitor, getPlatformHealth } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

function formatBytes(value: number): string {
  if (!Number.isFinite(value) || value <= 0) {
    return "0 B";
  }
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${size.toFixed(unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}

function statusLabel(value: boolean | string | undefined): string {
  if (typeof value === "boolean") {
    return value ? "Healthy" : "Needs attention";
  }
  return String(value ?? "Unknown");
}

export default function AdminMonitorPage() {
  const [monitor, setMonitor] = useState<Record<string, unknown> | null>(null);
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    Promise.allSettled([getInfrastructureMonitor(), getPlatformHealth()])
      .then((results) => {
        if (!mounted) {
          return;
        }
        const [monitorResult, healthResult] = results;
        if (monitorResult.status === "fulfilled") {
          setMonitor(monitorResult.value);
        }
        if (healthResult.status === "fulfilled") {
          setHealth(healthResult.value);
        }
        if (monitorResult.status === "rejected") {
          setError(getErrorMessage(monitorResult.reason, "Failed to load infrastructure monitor."));
        } else {
          setError(null);
        }
      })
      .finally(() => {
        if (mounted) {
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const persistence = useMemo(
    () => (monitor?.persistence && typeof monitor.persistence === "object" ? monitor.persistence as Record<string, unknown> : {}),
    [monitor],
  );
  const opencode = useMemo(
    () => (monitor?.opencode && typeof monitor.opencode === "object" ? monitor.opencode as Record<string, unknown> : {}),
    [monitor],
  );
  const storage = useMemo(
    () => (monitor?.storage && typeof monitor.storage === "object" ? monitor.storage as Record<string, unknown> : {}),
    [monitor],
  );
  const environment = useMemo(
    () => (monitor?.environment && typeof monitor.environment === "object" ? monitor.environment as Record<string, unknown> : {}),
    [monitor],
  );

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Infrastructure</span>
          <h1 className="route-title">Forge monitor</h1>
          <p className="route-copy">
            This surfaces runtime readiness, persistence configuration, and local storage pressure. Full Azure and Supabase billing limits still require provider API integration.
          </p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Snapshot</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {loading ? "Refreshing monitor" : error ? "Monitor degraded" : "Monitor loaded"}
          </h2>
          <p className="route-empty">
            {loading
              ? "Checking persistence, runtime, and storage."
              : error
                ? error
                : `Last checked ${String(monitor?.checked_at ?? "just now")}`}
          </p>
        </article>
      </section>

      <section className="ops-kpi-grid">
        <article className="route-card route-stack">
          <span className="route-label">Persistence</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {statusLabel(Boolean(persistence.ready))}
          </h2>
          <p className="route-empty">
            Mode {String(persistence.mode ?? "unknown")} • Supabase host {String(persistence.supabase_host ?? "unset") || "unset"}
          </p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Forge Runtime</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {statusLabel(Boolean(opencode.healthy))}
          </h2>
          <p className="route-empty">
            {String(opencode.host ?? "127.0.0.1")}:{String(opencode.port ?? "4096")}
          </p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">User Storage</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {formatBytes(Number(storage.user_state_bytes ?? 0))}
          </h2>
          <p className="route-empty">
            Free disk {formatBytes(Number(storage.disk_free_bytes ?? 0))}
          </p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Marketplace Queues</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {Number(health?.submission_backlog ?? 0) + Number(health?.pending_refunds ?? 0) + Number(health?.open_disputes ?? 0)}
          </h2>
          <p className="route-empty">
            Submission, refund, and dispute backlog combined.
          </p>
        </article>
      </section>

      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Dependency Readiness</span>
          <div className="route-stack" style={{ gap: 10 }}>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span>Supabase URL configured</span>
              <span className="route-chip">{String(Boolean(persistence.supabase_url_configured))}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span>Service role configured</span>
              <span className="route-chip">{String(Boolean(persistence.service_role_configured))}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span>Anon key configured</span>
              <span className="route-chip">{String(Boolean(persistence.anon_key_configured))}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span>OpenCode autostart</span>
              <span className="route-chip">{String(Boolean(opencode.autostart_enabled))}</span>
            </div>
            {persistence.error ? <p className="route-error">{String(persistence.error)}</p> : null}
          </div>
        </article>

        <article className="route-card route-stack">
          <span className="route-label">Environment</span>
          <div className="route-stack" style={{ gap: 8 }}>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span className="route-empty">Mode</span>
              <span className="route-chip">{String(environment.julia_env ?? "unknown") || "unknown"}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span className="route-empty">Auth</span>
              <span className="route-chip">{String(environment.auth_mode ?? "unknown")}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span className="route-empty">Host</span>
              <span className="route-chip">{String(environment.hostname ?? "unknown")}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span className="route-empty">Domain</span>
              <span className="route-chip">{String(environment.forge_domain ?? "unset") || "unset"}</span>
            </div>
            <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
              <span className="route-empty">User state root</span>
              <span className="route-chip">{String(storage.user_state_root ?? "unknown")}</span>
            </div>
          </div>
        </article>
      </section>
    </section>
  );
}
