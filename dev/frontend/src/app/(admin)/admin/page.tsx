"use client";

import { useEffect, useMemo, useState } from "react";

import { getPlatformHealth } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

interface HealthMetric {
  title: string;
  value: number;
  note: string;
}

function getMetricValue(payload: Record<string, unknown> | null, keys: string[]): number {
  for (const key of keys) {
    const value = Number(payload?.[key]);
    if (Number.isFinite(value)) {
      return value;
    }
  }
  return 0;
}

export default function AdminDashboardPage() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    void getPlatformHealth()
      .then((data) => {
        if (mounted) {
          setHealth(data);
          setError(null);
        }
      })
      .catch((cause) => {
        if (mounted) {
          setError(getErrorMessage(cause, "Failed to load platform health."));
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

  const metrics = useMemo<HealthMetric[]>(
    () => [
      {
        title: "Approval backlog",
        value: getMetricValue(health, ["pending_submissions_count", "submission_backlog"]),
        note: "Packages waiting on manual review.",
      },
      {
        title: "Fraud alerts",
        value: getMetricValue(health, ["fraud_alert_count", "abuse_cases"]),
        note: "Trust and abuse issues needing attention.",
      },
      {
        title: "Payout failures",
        value: getMetricValue(health, ["payout_failures_count", "payout_failures"]),
        note: "Seller money movement that failed or stalled.",
      },
      {
        title: "Pending refunds",
        value: getMetricValue(health, ["pending_refunds_count", "pending_refunds"]),
        note: "Refund cases still waiting on a decision.",
      },
      {
        title: "Open disputes",
        value: getMetricValue(health, ["open_disputes_count", "open_disputes"]),
        note: "Chargebacks or dispute workflows still active.",
      },
      {
        title: "Abuse reports",
        value: getMetricValue(health, ["review_abuse_reports_count", "open_review_reports"]),
        note: "Reported review abuse or moderation pressure.",
      },
    ],
    [health],
  );

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Operations</span>
          <h1 className="route-title">Platform health</h1>
          <p className="route-copy">
            Use this surface to spot queue pressure before it leaks into seller response times, payouts, or marketplace trust.
          </p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Refresh state</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {loading ? "Refreshing metrics" : error ? "Needs attention" : "Live snapshot loaded"}
          </h2>
          <p className="route-empty">
            {loading
              ? "The console is pulling the latest marketplace health values."
              : error
                ? error
                : "Counts shown below come directly from the release-gate health contract."}
          </p>
        </article>
      </section>

      <section className="ops-kpi-grid">
        {metrics.map((metric) => (
          <article className="route-card route-stack" key={metric.title}>
            <span className="route-label">{metric.title}</span>
            <h2 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{metric.value}</h2>
            <p className="route-empty">{metric.note}</p>
          </article>
        ))}
      </section>

      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Priority cues</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>What to handle next</h2>
          <div className="route-stack" style={{ gap: 10 }}>
            {metrics
              .filter((metric) => metric.value > 0)
              .sort((left, right) => right.value - left.value)
              .slice(0, 3)
              .map((metric) => (
                <div className="route-inline" key={metric.title} style={{ justifyContent: "space-between", gap: 12 }}>
                  <span>{metric.title}</span>
                  <span className="route-chip">{metric.value} active</span>
                </div>
              ))}
            {!metrics.some((metric) => metric.value > 0) ? (
              <p className="route-empty">All tracked queues are currently at zero.</p>
            ) : null}
          </div>
        </article>

        <article className="route-card route-stack">
          <span className="route-label">Payload coverage</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Registry feed</h2>
          <div className="route-stack" style={{ gap: 8 }}>
            {health ? (
              Object.entries(health).map(([key, value]) => (
                <div className="route-inline" key={key} style={{ justifyContent: "space-between", gap: 12 }}>
                  <span className="route-empty">{key}</span>
                  <span className="route-chip">value: {String(value)}</span>
                </div>
              ))
            ) : (
              <p className="route-empty">Health payload will appear here after the snapshot loads.</p>
            )}
          </div>
        </article>
      </section>
    </section>
  );
}
