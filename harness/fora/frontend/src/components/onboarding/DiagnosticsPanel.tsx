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

    const runCheck = async (
      id: string,
      url: string,
      onResponse: (response: Response) => void,
      fallbackMessage: string,
    ) => {
      const probeController = new AbortController();
      let timedOut = false;
      const abortProbe = () => probeController.abort();
      if (controller.signal.aborted) {
        probeController.abort();
      } else {
        controller.signal.addEventListener("abort", abortProbe, { once: true });
      }
      const timeout = window.setTimeout(() => {
        timedOut = true;
        probeController.abort();
      }, 5000);

      try {
        const response = await fetchWithAbort(url, {
          cache: "no-store",
          credentials: "include",
          signal: probeController.signal,
        });
        if (!cancelled) {
          onResponse(response);
        }
      } catch (error) {
        if (!cancelled) {
          if (controller.signal.aborted) return;
          update(id, {
            status: "error",
            detail: timedOut
              ? "Diagnostic request timed out."
              : error instanceof Error
                ? error.message
                : fallbackMessage,
          });
        }
      } finally {
        window.clearTimeout(timeout);
        controller.signal.removeEventListener("abort", abortProbe);
      }
    };

    const run = async () => {
      await Promise.allSettled([
        runCheck(
          "api",
          `${API_BASE_URL}/api/health`,
          (health) => update("api", {
            status: health.ok ? "ok" : "error",
            detail: health.ok ? "API is reachable." : `API returned ${health.status}.`,
          }),
          "Unable to reach API.",
        ),
        runCheck("auth", `${API_BASE_URL}/api/auth/me`, (auth) => {
          if (auth.ok) {
            update("auth", { status: "ok", detail: "Authenticated session detected." });
          } else if (auth.status === 401) {
            update("auth", { status: "warning", detail: "No active session. Login required for workspace routes." });
          } else {
            update("auth", { status: "error", detail: `Auth endpoint returned ${auth.status}.` });
          }
        }, "Auth check failed."),
        runCheck("workspace", `${API_BASE_URL}/api/tools`, (workspace) => {
          if (workspace.ok) {
            update("workspace", { status: "ok", detail: "Workspace services are responsive." });
          } else if (workspace.status === 401) {
            update("workspace", { status: "warning", detail: "Workspace services are protected until login." });
          } else {
            update("workspace", { status: "error", detail: `Workspace tools endpoint returned ${workspace.status}.` });
          }
        }, "Workspace readiness check failed."),
      ]);
    };

    void run();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [fetchWithAbort]);

  const summary = useMemo(() => {
    if (checks.some((item) => item.status === "checking")) return "Running diagnostics...";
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
      <p className="diagnostics-summary" role="status" aria-live="polite">{summary}</p>
      <div className="diagnostics-list" aria-busy={checks.some((item) => item.status === "checking")}>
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

