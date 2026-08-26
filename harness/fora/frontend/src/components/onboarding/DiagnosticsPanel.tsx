"use client";

import { useEffect, useMemo, useState } from "react";

import { useFetch } from "@/hooks/useFetch";

type CheckStatus = "checking" | "ok" | "warning" | "error";

interface DiagnosticCheck {
  id: string;
  label: string;
  status: CheckStatus;
  detail: string;
}

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/$/, "");

export function DiagnosticsPanel() {
  const fetchWithAbort = useFetch();
  const [checks, setChecks] = useState<DiagnosticCheck[]>([
    { id: "api", label: "API reachability", status: "checking", detail: "Probing /api/health..." },
    { id: "auth", label: "Auth status", status: "checking", detail: "Checking current session..." },
    { id: "workspace", label: "Workspace services", status: "checking", detail: "Requesting workspace tool registry..." },
  ]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    const update = (id: string, patch: Partial<DiagnosticCheck>) => {
      setChecks((current) =>
        current.map((item) => (item.id === id ? { ...item, ...patch } : item)),
      );
    };

    const run = async () => {
      try {
        const health = await fetchWithAbort(`${API_BASE_URL}/api/health`, {
          cache: "no-store",
          credentials: "include",
          signal: controller.signal,
        });
        if (!cancelled) {
          update("api", {
            status: health.ok ? "ok" : "error",
            detail: health.ok ? "API is reachable." : `API returned ${health.status}.`,
          });
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        if (!cancelled) {
          update("api", {
            status: "error",
            detail: error instanceof Error ? error.message : "Unable to reach API.",
          });
        }
      }

      try {
        const auth = await fetchWithAbort(`${API_BASE_URL}/api/auth/me`, {
          cache: "no-store",
          credentials: "include",
          signal: controller.signal,
        });
        if (!cancelled) {
          if (auth.ok) {
            update("auth", { status: "ok", detail: "Authenticated session detected." });
          } else if (auth.status === 401) {
            update("auth", { status: "warning", detail: "No active session. Login required for workspace routes." });
          } else {
            update("auth", { status: "error", detail: `Auth endpoint returned ${auth.status}.` });
          }
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        if (!cancelled) {
          update("auth", {
            status: "error",
            detail: error instanceof Error ? error.message : "Auth check failed.",
          });
        }
      }

      try {
        const workspace = await fetchWithAbort(`${API_BASE_URL}/api/tools`, {
          cache: "no-store",
          credentials: "include",
          signal: controller.signal,
        });
        if (!cancelled) {
          if (workspace.ok) {
            update("workspace", { status: "ok", detail: "Workspace services are responsive." });
          } else if (workspace.status === 401) {
            update("workspace", { status: "warning", detail: "Workspace services are protected until login." });
          } else {
            update("workspace", { status: "error", detail: `Workspace tools endpoint returned ${workspace.status}.` });
          }
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        if (!cancelled) {
          update("workspace", {
            status: "error",
            detail: error instanceof Error ? error.message : "Workspace readiness check failed.",
          });
        }
      }
    };

    void run();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [fetchWithAbort]);

  const summary = useMemo(() => {
    const hasError = checks.some((item) => item.status === "error");
    const hasWarning = checks.some((item) => item.status === "warning");
    if (hasError) return "Some diagnostics failed. Fix configuration before production use.";
    if (hasWarning) return "Workspace is reachable, but some checks need follow-up.";
    if (checks.every((item) => item.status === "ok")) return "All diagnostics passed.";
    return "Running diagnostics...";
  }, [checks]);

  return (
    <section className="diagnostics-panel">
      <h2 className="diagnostics-title">First-run diagnostics</h2>
      <p className="diagnostics-summary">{summary}</p>
      <div className="diagnostics-list">
        {checks.map((check) => (
          <article className="diagnostics-item" key={check.id}>
            <div className="diagnostics-item__header">
              <strong>{check.label}</strong>
              <span className={`diagnostics-status diagnostics-status--${check.status}`}>{check.status}</span>
            </div>
            <p className="diagnostics-item__detail">{check.detail}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

