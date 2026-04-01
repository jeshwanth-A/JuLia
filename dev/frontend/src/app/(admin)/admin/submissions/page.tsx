"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { listPendingSubmissions, reviewSubmission, type SubmissionDecisionRequest } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

interface SubmissionRecord {
  id: string;
  plugin_name?: string;
  plugin_id?: string;
  version?: string;
  seller_id?: string;
  status?: string;
  summary?: string;
}

interface DecisionDraft {
  id: string;
  label: string;
  decision: SubmissionDecisionRequest["decision"];
}

function normalizeItems(payload: Record<string, unknown>): SubmissionRecord[] {
  const candidate = payload.items ?? payload.submissions;
  return Array.isArray(candidate) ? (candidate as SubmissionRecord[]) : [];
}

function getDecisionLabel(decision: SubmissionDecisionRequest["decision"]): string {
  if (decision === "approved") return "Approve submission";
  if (decision === "rejected") return "Reject submission";
  return "Request changes";
}

export default function AdminSubmissionsPage() {
  const [submissions, setSubmissions] = useState<SubmissionRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [decisionDraft, setDecisionDraft] = useState<DecisionDraft | null>(null);
  const [decisionReason, setDecisionReason] = useState("");

  const fetchSubmissions = useCallback(async (signal?: AbortSignal) => {
    const response = await listPendingSubmissions(1, 20, signal);
    setSubmissions(normalizeItems(response));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        await fetchSubmissions(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load submissions."));
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [fetchSubmissions]);

  const queueCount = submissions.length;
  const sellerCount = useMemo(
    () => new Set(submissions.map((item) => item.seller_id).filter(Boolean)).size,
    [submissions],
  );

  const handleReview = useCallback(async () => {
    if (!decisionDraft) {
      return;
    }
    setBusyId(decisionDraft.id);
    setError(null);
    try {
      await reviewSubmission(decisionDraft.id, {
        decision: decisionDraft.decision,
        reason: decisionReason.trim() || undefined,
      });
      toast.success("Submission decision saved.");
      await fetchSubmissions();
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to apply submission decision.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
      setDecisionDraft(null);
      setDecisionReason("");
    }
  }, [decisionDraft, decisionReason, fetchSubmissions]);

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-3">
        <article className="route-card route-stack">
          <span className="route-label">Queue size</span>
          <h1 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{queueCount}</h1>
          <p className="route-empty">Pending seller submissions waiting on a decision.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Sellers affected</span>
          <h2 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{sellerCount}</h2>
          <p className="route-empty">Distinct creators currently blocked on review throughput.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Review mode</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>
            {loading ? "Refreshing queue" : error ? "Needs intervention" : "Operational"}
          </h2>
          <p className="route-empty">{error || "Use structured reasons instead of ad hoc prompts for auditability."}</p>
        </article>
      </section>

      <section className="route-card route-stack">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
          <div className="route-stack" style={{ gap: 6 }}>
            <span className="route-label">Submission queue</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Seller release review</h2>
            <p className="route-copy" style={{ margin: 0 }}>
              Approve high-confidence releases, reject policy violations, or request changes with a clean operator note.
            </p>
          </div>
          <span className="route-chip">{queueCount} pending</span>
        </div>

        {loading ? (
          <div className="ops-empty-panel">Loading pending submissions...</div>
        ) : submissions.length === 0 ? (
          <div className="ops-empty-panel">No pending submissions.</div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Package</th>
                  <th>Seller</th>
                  <th>Status</th>
                  <th>Summary</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {submissions.map((submission) => {
                  const label = submission.plugin_name || submission.plugin_id || "Unknown package";
                  const rowBusy = busyId === submission.id;
                  return (
                    <tr key={submission.id}>
                      <td>
                        <div className="route-stack" style={{ gap: 4 }}>
                          <strong>{label}</strong>
                          <span className="route-empty">{submission.plugin_id || submission.id}</span>
                          <span className="route-chip">{submission.version || "v?"}</span>
                        </div>
                      </td>
                      <td>
                        <span>{submission.seller_id || "Unknown seller"}</span>
                      </td>
                      <td>
                        <span className="route-chip">{submission.status || "pending"}</span>
                      </td>
                      <td>
                        <span className="route-empty">{submission.summary || "No summary supplied."}</span>
                      </td>
                      <td>
                        <div className="route-inline">
                          {(["approved", "needs_changes", "rejected"] as const).map((decision) => (
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              disabled={rowBusy}
                              key={decision}
                              onClick={() => {
                                setDecisionDraft({ id: submission.id, label, decision });
                                setDecisionReason("");
                              }}
                              type="button"
                            >
                              {decision === "approved" ? "Approve" : decision === "rejected" ? "Reject" : "Changes"}
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmDialog
        cancelLabel="Cancel"
        confirmLabel={decisionDraft ? getDecisionLabel(decisionDraft.decision) : "Confirm"}
        description={`This note will be stored with the ${decisionDraft?.decision ?? "review"} decision for ${decisionDraft?.label ?? "the selected submission"}.`}
        isPending={busyId === decisionDraft?.id}
        onCancel={() => {
          setDecisionDraft(null);
          setDecisionReason("");
        }}
        onConfirm={() => void handleReview()}
        open={decisionDraft !== null}
        title={decisionDraft ? getDecisionLabel(decisionDraft.decision) : "Review submission"}
      >
        <label className="route-field">
          <span className="route-label">Operator note</span>
          <textarea
            className="route-input"
            onChange={(event) => setDecisionReason(event.target.value)}
            placeholder="Optional context for the seller and audit trail."
            rows={4}
            value={decisionReason}
          />
        </label>
      </ConfirmDialog>
    </section>
  );
}
