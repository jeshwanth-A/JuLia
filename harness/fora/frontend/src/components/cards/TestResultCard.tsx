"use client";

type TestPayload = Record<string, unknown>;

interface TestResultCardProps {
  payload: TestPayload;
  onRerun: (testId: string) => void;
  pending?: boolean;
}

function normalizeStatus(value: unknown): string {
  const token = String(value ?? "unknown").trim().toLowerCase();
  if (!token) {
    return "unknown";
  }
  return token;
}

export function TestResultCard({ payload, onRerun, pending = false }: TestResultCardProps) {
  const testId = String(payload.test_id ?? "").trim();
  const testName = String(payload.test_name ?? testId ?? "").trim() || "Test";
  const status = normalizeStatus(payload.status);
  const metrics = payload.metrics;
  const metricEntries = typeof metrics === "object" && metrics !== null ? Object.entries(metrics) : [];
  const statusTone = status === "passed" ? "ui-status ui-status--ok" : status === "failed" || status === "error" ? "ui-status ui-status--error" : "ui-status ui-status--pending";

  return (
    <article className="ui-block-card">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h4 className="ui-block-title">Test Result: {testName}</h4>
          <p className="mt-1 text-xs app-muted">{String(payload.message ?? "").trim() || "No message provided."}</p>
        </div>
        <span className={statusTone}>{status}</span>
      </div>

      {metricEntries.length > 0 && (
        <dl className="mt-3 grid gap-2 rounded-xl border app-border app-surface-muted p-2 text-xs sm:grid-cols-2">
          {metricEntries.map(([key, value]) => (
            <div className="flex items-center justify-between gap-3" key={key}>
              <dt className="app-muted">{key}</dt>
              <dd>{String(value)}</dd>
            </div>
          ))}
        </dl>
      )}

      <div className="ui-actions">
        <button
          className="route-btn route-btn--small route-btn--secondary"
          disabled={pending || !testId}
          onClick={() => onRerun(testId)}
          type="button"
        >
          Re-run
        </button>
      </div>
    </article>
  );
}
